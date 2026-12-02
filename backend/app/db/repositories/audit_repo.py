from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import desc, func, select

from backend.app.db.repositories.base_repo import BaseRepository
from backend.app.domain.models import AuditLog


class AuditRepository(BaseRepository[AuditLog]):
    GENESIS_HASH = "0" * 64

    def __init__(self, session) -> None:  # type: ignore[no-untyped-def]
        super().__init__(AuditLog, session)

    async def get_latest_entry(self) -> Optional[AuditLog]:
        stmt = select(AuditLog).order_by(desc(AuditLog.sequence_number)).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    def compute_hash(
        prev_hash: str,
        sequence_number: int,
        timestamp_iso: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        payload_hash: str,
    ) -> str:
        data = f"{prev_hash}|{sequence_number}|{timestamp_iso}|{actor_id}|{action}|{resource_type}|{resource_id}|{payload_hash}"
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    async def record_event(
        self,
        actor_id: str,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: str,
        payload: Dict[str, Any],
        metadata_json: Optional[Dict[str, Any]] = None,
    ) -> AuditLog:
        latest = await self.get_latest_entry()
        next_seq = (latest.sequence_number + 1) if latest else 1
        prev_hash = latest.current_hash if latest else self.GENESIS_HASH

        payload_bytes = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        payload_hash = hashlib.sha256(payload_bytes).hexdigest()

        # Normalize to naive UTC ISO string for cross-DB (SQLite/Postgres) hash determinism
        from backend.app.domain.models import utc_now
        now = utc_now().replace(tzinfo=None)
        timestamp_iso = now.isoformat()

        current_hash = self.compute_hash(
            prev_hash=prev_hash,
            sequence_number=next_seq,
            timestamp_iso=timestamp_iso,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            payload_hash=payload_hash,
        )

        entry = AuditLog(
            sequence_number=next_seq,
            prev_hash=prev_hash,
            current_hash=current_hash,
            actor_id=actor_id,
            actor_type=actor_type,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            payload_hash=payload_hash,
            metadata_json=metadata_json or {},
            created_at=now,
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def verify_chain(self) -> Tuple[bool, int, Optional[int]]:
        """Verifies the SHA-256 hash chain from genesis to head."""
        stmt = select(AuditLog).order_by(AuditLog.sequence_number)
        result = await self.session.execute(stmt)
        records = list(result.scalars().all())

        expected_prev_hash = self.GENESIS_HASH
        for idx, rec in enumerate(records, start=1):
            if rec.sequence_number != idx:
                return False, len(records), idx
            if rec.prev_hash != expected_prev_hash:
                return False, len(records), idx

            computed = self.compute_hash(
                prev_hash=rec.prev_hash,
                sequence_number=rec.sequence_number,
                timestamp_iso=rec.created_at.replace(tzinfo=None).isoformat(),
                actor_id=rec.actor_id,
                action=rec.action,
                resource_type=rec.resource_type,
                resource_id=rec.resource_id,
                payload_hash=rec.payload_hash,
            )
            if computed != rec.current_hash:
                return False, len(records), idx

            expected_prev_hash = rec.current_hash

        return True, len(records), None
