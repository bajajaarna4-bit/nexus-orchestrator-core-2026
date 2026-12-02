from __future__ import annotations

import collections
import datetime
from typing import Dict, List, Optional, Set, Tuple
from pydantic import BaseModel

from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import ConflictStatus, ConflictType, RiskLevel
from backend.app.domain.models import Conflict


class FencingTokenError(Exception):
    pass


class DeadlockDetectedError(Exception):
    def __init__(self, cycle: List[str], victim: str) -> None:
        super().__init__(f"Deadlock cycle detected: {' -> '.join(cycle)}. Victim aborted: '{victim}'")
        self.cycle = cycle
        self.victim = victim


class LeaseGrant(BaseModel):
    resource_id: str
    owner_id: str
    fencing_token: int
    expires_at: datetime.datetime


class WaitForGraph:
    """Wait-for dependency graph for detecting and resolving resource deadlocks."""

    def __init__(self) -> None:
        # waiter_owner_id -> set of holder_owner_ids
        self._edges: Dict[str, Set[str]] = collections.defaultdict(set)

    def add_wait(self, waiter: str, holder: str) -> None:
        if waiter != holder:
            self._edges[waiter].add(holder)

    def remove_waiter(self, waiter: str) -> None:
        self._edges.pop(waiter, None)
        for holders in self._edges.values():
            holders.discard(waiter)

    def find_cycle(self) -> Optional[List[str]]:
        visited: Set[str] = set()
        stack: Set[str] = set()
        path: List[str] = []

        def dfs(node: str) -> Optional[List[str]]:
            visited.add(node)
            stack.add(node)
            path.append(node)
            for nxt in self._edges.get(node, set()):
                if nxt not in visited:
                    res = dfs(nxt)
                    if res:
                        return res
                elif nxt in stack:
                    idx = path.index(nxt)
                    return path[idx:] + [nxt]
            stack.remove(node)
            path.pop()
            return None

        for n in list(self._edges.keys()):
            if n not in visited:
                cycle = dfs(n)
                if cycle:
                    return cycle
        return None


class DistributedLockManager:
    """Distributed lease manager with monotonic fencing tokens, lock ordering, and deadlock detection."""

    def __init__(self) -> None:
        self._leases: Dict[str, LeaseGrant] = {}
        self._fencing_counter: int = 0
        self._last_observed_token: Dict[str, int] = {}
        self.wait_graph = WaitForGraph()

    def _cleanup_expired(self) -> None:
        now = datetime.datetime.now(datetime.timezone.utc)
        expired = [res for res, lease in self._leases.items() if lease.expires_at <= now]
        for res in expired:
            del self._leases[res]

    def acquire(
        self,
        resource_id: str,
        owner_id: str,
        lease_ms: int = 30_000,
    ) -> LeaseGrant:
        self._cleanup_expired()
        existing = self._leases.get(resource_id)
        now = datetime.datetime.now(datetime.timezone.utc)

        if existing and existing.owner_id != owner_id:
            # Record wait-for edge and check for deadlock cycle
            self.wait_graph.add_wait(owner_id, existing.owner_id)
            cycle = self.wait_graph.find_cycle()
            if cycle:
                # Automatic resolution: abort the current requester as victim
                self.wait_graph.remove_waiter(owner_id)
                raise DeadlockDetectedError(cycle=cycle, victim=owner_id)
            raise BlockingIOError(
                f"Resource '{resource_id}' is currently locked by '{existing.owner_id}' until {existing.expires_at.isoformat()}"
            )

        self.wait_graph.remove_waiter(owner_id)
        self._fencing_counter += 1
        grant = LeaseGrant(
            resource_id=resource_id,
            owner_id=owner_id,
            fencing_token=self._fencing_counter,
            expires_at=now + datetime.timedelta(milliseconds=lease_ms),
        )
        self._leases[resource_id] = grant
        return grant

    def acquire_ordered(
        self,
        resource_ids: List[str],
        owner_id: str,
        lease_ms: int = 30_000,
    ) -> List[LeaseGrant]:
        """Acquires multiple locks in canonical sorted order to prevent circular wait deadlocks."""
        sorted_resources = sorted(set(resource_ids))
        acquired: List[LeaseGrant] = []
        try:
            for res_id in sorted_resources:
                acquired.append(self.acquire(res_id, owner_id, lease_ms))
            return acquired
        except Exception:
            for grant in acquired:
                self.release(grant.resource_id, owner_id)
            raise

    def release(self, resource_id: str, owner_id: str) -> bool:
        existing = self._leases.get(resource_id)
        if existing and existing.owner_id == owner_id:
            del self._leases[resource_id]
            self.wait_graph.remove_waiter(owner_id)
            return True
        return False

    def validate_fencing_token(self, resource_id: str, token: int) -> None:
        """Ensures writes carry a monotonically increasing fencing token (rejects stale split-brain writes)."""
        last = self._last_observed_token.get(resource_id, 0)
        if token <= last:
            raise FencingTokenError(
                f"Stale fencing token {token} for resource '{resource_id}' (last observed: {last})"
            )
        self._last_observed_token[resource_id] = token

    async def record_lock_conflict(
        self,
        uow: UnitOfWork,
        run_id: str,
        resource_id: str,
        holder_id: str,
        requester_id: str,
        resolution_strategy: str = "deadlock_victim_abort",
    ) -> Conflict:
        conflict = Conflict(
            run_id=run_id,
            conflict_type=ConflictType.RESOURCE.value,
            severity=RiskLevel.HIGH.value,
            status=ConflictStatus.RESOLVED.value,
            candidate_a={"holder": holder_id, "resource": resource_id},
            candidate_b={"requester": requester_id, "resource": resource_id},
            resolution_strategy=resolution_strategy,
            resolution_outcome={"winner": holder_id, "aborted_victim": requester_id},
            resolved_by="lock_manager",
        )
        await uow.conflicts.create(conflict)
        await uow.commit()
        return conflict
