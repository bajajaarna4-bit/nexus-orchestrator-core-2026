from __future__ import annotations

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.deps import (
    execution_engine,
    get_current_user,
    get_uow,
    require_scope,
    secrets_vault,
)
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import ConflictStatus
from backend.app.domain.models import Approval, AuditLog, Conflict, Secret, User
from backend.app.domain.schemas import (
    ApprovalActionRequest,
    ApprovalOut,
    AuditChainVerificationResponse,
    AuditLogOut,
    ConflictOut,
    ConflictResolveRequest,
    SecretCreate,
    SecretOut,
)

router = APIRouter(tags=["Governance, Approvals, Conflicts & Audit"])


# =====================================================================
# Approvals
# =====================================================================

@router.get("/approvals", response_model=List[ApprovalOut])
async def list_approvals(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Approval]:
    return await uow.approvals.list_all(limit=100)


@router.get("/approvals/pending", response_model=List[ApprovalOut])
async def list_pending_approvals(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Approval]:
    return await uow.approvals.list_pending()


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalOut)
async def decide_approval(
    approval_id: str,
    payload: ApprovalActionRequest,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> Approval:
    approve = payload.action.lower() == "approve"
    try:
        return await execution_engine.decide_approval(
            uow=uow,
            approval_id=approval_id,
            approver_id=current_user.id,
            approve=approve,
            reason=payload.reason,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# =====================================================================
# Conflicts
# =====================================================================

@router.get("/conflicts", response_model=List[ConflictOut])
async def list_conflicts(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Conflict]:
    return await uow.conflicts.list_all(limit=100)


@router.post("/conflicts/{conflict_id}/resolve", response_model=ConflictOut)
async def resolve_conflict(
    conflict_id: str,
    payload: ConflictResolveRequest,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> Conflict:
    conflict = await uow.conflicts.get_by_id(conflict_id)
    if not conflict:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found")

    conflict.resolution_strategy = payload.resolution_strategy
    if payload.chosen_candidate == "a":
        conflict.resolution_outcome = {"chosen": conflict.candidate_a}
    elif payload.chosen_candidate == "b":
        conflict.resolution_outcome = {"chosen": conflict.candidate_b}
    elif payload.custom_resolution is not None:
        conflict.resolution_outcome = payload.custom_resolution

    conflict.status = ConflictStatus.RESOLVED.value
    conflict.resolved_by = current_user.id
    await uow.conflicts.update(conflict)

    await uow.audit.record_event(
        actor_id=current_user.id,
        actor_type="user",
        action="conflict:manual_resolve",
        resource_type="conflict",
        resource_id=conflict.id,
        payload={"strategy": payload.resolution_strategy},
    )
    return conflict


# =====================================================================
# Audit Log & Chain Verification
# =====================================================================

@router.get("/audit", response_model=List[AuditLogOut])
async def list_audit_logs(
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[AuditLog]:
    return await uow.audit.list_all(limit=limit)


@router.get("/audit/verify", response_model=AuditChainVerificationResponse)
async def verify_audit_chain(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> AuditChainVerificationResponse:
    is_valid, total, broken_idx = await uow.audit.verify_chain()
    return AuditChainVerificationResponse(
        is_valid=is_valid,
        total_records=total,
        broken_sequence_index=broken_idx,
        message="Audit chain integrity verified." if is_valid else f"Tampering detected at sequence #{broken_idx}",
    )


# =====================================================================
# Secrets Vault (Metadata Only - never returns plaintext secrets)
# =====================================================================

@router.get("/secrets", response_model=List[SecretOut])
async def list_secrets_metadata(
    current_user: User = Depends(require_scope("admin:all")),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Secret]:
    return await uow.secrets.list_all_metadata()


@router.post("/secrets", response_model=SecretOut, status_code=status.HTTP_201_CREATED)
async def store_secret(
    payload: SecretCreate,
    current_user: User = Depends(require_scope("admin:all")),
    uow: UnitOfWork = Depends(get_uow),
) -> Secret:
    return await secrets_vault.store_secret(
        uow=uow,
        name=payload.name,
        plaintext_value=payload.value,
        owner_id=current_user.id,
        tags=payload.tags,
    )
