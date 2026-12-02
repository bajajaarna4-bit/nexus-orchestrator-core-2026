from __future__ import annotations

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.deps import (
    get_current_user,
    get_uow,
    policy_engine,
    require_scope,
)
from backend.app.core.crypto import hash_password
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.models import Policy, Role, User
from backend.app.domain.schemas import (
    PolicyCreate,
    PolicyEvaluationRequest,
    PolicyEvaluationResult,
    PolicyOut,
    RoleOut,
    UserCreate,
    UserOut,
)

router = APIRouter(tags=["Users, Roles & Policies"])


@router.get("/users", response_model=List[UserOut])
async def list_users(
    current_user: User = Depends(require_scope("admin:all")),
    uow: UnitOfWork = Depends(get_uow),
) -> List[User]:
    return await uow.users.list_active_users()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_scope("admin:all")),
    uow: UnitOfWork = Depends(get_uow),
) -> User:
    existing = await uow.users.get_by_email(payload.email)
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    roles: List[Role] = []
    for rid in payload.role_ids:
        r = await uow.roles.get_by_id(rid)
        if r:
            roles.append(r)

    user = User(
        email=payload.email.lower(),
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        is_superuser=payload.is_superuser,
        roles=roles,
    )
    await uow.users.create(user)
    await uow.audit.record_event(
        actor_id=current_user.id,
        actor_type="user",
        action="user:create",
        resource_type="user",
        resource_id=user.id,
        payload={"email": user.email},
    )
    return user


@router.get("/roles", response_model=List[RoleOut])
async def list_roles(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Role]:
    return await uow.roles.list_with_scopes()


@router.get("/policies", response_model=List[PolicyOut])
async def list_policies(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Policy]:
    return await uow.policies.list_active_policies()


@router.post("/policies", response_model=PolicyOut, status_code=status.HTTP_201_CREATED)
async def create_policy(
    payload: PolicyCreate,
    current_user: User = Depends(require_scope("policy:manage")),
    uow: UnitOfWork = Depends(get_uow),
) -> Policy:
    existing = await uow.policies.get_by_name(payload.name)
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Policy name already exists")

    pol = Policy(
        name=payload.name,
        description=payload.description,
        version=payload.version,
        effect=payload.effect.value,
        subjects=payload.subjects,
        actions=payload.actions,
        resources=payload.resources,
        conditions=payload.conditions,
        is_active=payload.is_active,
    )
    await uow.policies.create(pol)
    await uow.audit.record_event(
        actor_id=current_user.id,
        actor_type="user",
        action="policy:create",
        resource_type="policy",
        resource_id=pol.id,
        payload=payload.model_dump(),
    )
    return pol


@router.post("/policies/evaluate", response_model=PolicyEvaluationResult)
async def evaluate_policy(
    payload: PolicyEvaluationRequest,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> PolicyEvaluationResult:
    roles = [r.name for r in current_user.roles]
    return await policy_engine.evaluate(
        uow=uow,
        subject=payload.subject,
        action=payload.action,
        resource=payload.resource,
        roles=roles,
        context=payload.context,
    )
