from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel

from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import ConflictStatus, ConflictType, RiskLevel
from backend.app.domain.models import Conflict


class OptimisticConcurrencyError(Exception):
    def __init__(self, resource_id: str, expected_version: int, actual_version: int) -> None:
        super().__init__(
            f"Optimistic concurrency conflict on '{resource_id}': expected v{expected_version}, found v{actual_version}"
        )
        self.resource_id = resource_id
        self.expected_version = expected_version
        self.actual_version = actual_version


class MergeResult(BaseModel):
    merged: Dict[str, Any]
    has_conflicts: bool
    conflicting_keys: List[str] = []


class WriteConflictResolver:
    """Handles write conflicts via optimistic concurrency (version/ETag), 3-way merge, or LWW."""

    def __init__(self) -> None:
        self._versions: Dict[str, int] = {}
        self._states: Dict[str, Dict[str, Any]] = {}

    def get_version(self, resource_id: str) -> int:
        return self._versions.get(resource_id, 0)

    def write_optimistic(
        self,
        resource_id: str,
        expected_version: int,
        new_data: Dict[str, Any],
    ) -> int:
        current_ver = self._versions.get(resource_id, 0)
        if expected_version != current_ver:
            raise OptimisticConcurrencyError(resource_id, expected_version, current_ver)
        next_ver = current_ver + 1
        self._versions[resource_id] = next_ver
        self._states[resource_id] = dict(new_data)
        return next_ver

    @staticmethod
    def three_way_merge(
        base: Dict[str, Any],
        branch_a: Dict[str, Any],
        branch_b: Dict[str, Any],
    ) -> MergeResult:
        """Performs field-level 3-way merge; flags keys modified differently by both branches."""
        all_keys = set(base.keys()) | set(branch_a.keys()) | set(branch_b.keys())
        merged: Dict[str, Any] = {}
        conflicts: List[str] = []

        for k in sorted(all_keys):
            v_base = base.get(k)
            v_a = branch_a.get(k)
            v_b = branch_b.get(k)

            if v_a == v_b:
                if v_a is not None:
                    merged[k] = v_a
            elif v_a == v_base:
                # Only B changed
                if v_b is not None:
                    merged[k] = v_b
            elif v_b == v_base:
                # Only A changed
                if v_a is not None:
                    merged[k] = v_a
            else:
                # Both A and B modified the same key to different values -> conflict!
                conflicts.append(k)
                merged[k] = v_b  # Default LWW fallback in merged view, flagged in conflicts

        return MergeResult(
            merged=merged,
            has_conflicts=len(conflicts) > 0,
            conflicting_keys=conflicts,
        )

    async def write_lww_with_audit(
        self,
        uow: UnitOfWork,
        run_id: str,
        resource_id: str,
        previous_data: Dict[str, Any],
        new_data: Dict[str, Any],
        actor_id: str,
    ) -> Conflict:
        """Last-writer-wins resolution with full Conflict & AuditLog trail."""
        self._versions[resource_id] = self._versions.get(resource_id, 0) + 1
        self._states[resource_id] = dict(new_data)

        conflict = Conflict(
            run_id=run_id,
            conflict_type=ConflictType.WRITE.value,
            severity=RiskLevel.LOW.value,
            status=ConflictStatus.RESOLVED.value,
            candidate_a=previous_data,
            candidate_b=new_data,
            resolution_strategy="last_writer_wins",
            resolution_outcome={"accepted": new_data, "version": self._versions[resource_id]},
            resolved_by=actor_id,
        )
        await uow.conflicts.create(conflict)
        await uow.audit.record_event(
            actor_id=actor_id,
            actor_type="system",
            action="conflict:write_lww",
            resource_type="resource",
            resource_id=resource_id,
            payload={"version": self._versions[resource_id]},
        )
        await uow.commit()
        return conflict
