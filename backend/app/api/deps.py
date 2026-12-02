from __future__ import annotations

import datetime
from typing import AsyncGenerator, Optional, Set
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.db.session import get_db_session
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.models import User
from backend.app.executor.engine import ParallelExecutionEngine
from backend.app.observability.metrics import (
    CostAccountingService,
    MetricsRegistry,
    StructuredLogger,
)
from backend.app.planner.planner import DAGPlannerService
from backend.app.registry.service import ToolRegistryService
from backend.app.router.service import CapabilityRouterService
from backend.app.security.auth import AuthTokenService, TokenError
from backend.app.security.policy_engine import PolicyEngine
from backend.app.security.rate_limit import RateLimitExceeded, TokenBucketRateLimiter
from backend.app.security.vault import SecretsVaultService

# Shared application singletons
auth_service = AuthTokenService()
policy_engine = PolicyEngine()
tool_registry = ToolRegistryService()
capability_router = CapabilityRouterService(tool_registry)
execution_engine = ParallelExecutionEngine(tool_registry, capability_router)
dag_planner = DAGPlannerService()
secrets_vault = SecretsVaultService()
rate_limiter = TokenBucketRateLimiter()
metrics_registry = MetricsRegistry()
cost_accounting = CostAccountingService()
structured_logger = StructuredLogger()

bearer_scheme = HTTPBearer(auto_error=False)


async def get_uow(session: AsyncSession = Depends(get_db_session)) -> AsyncGenerator[UnitOfWork, None]:
    yield UnitOfWork(session=session)


def get_user_scopes(user: User) -> Set[str]:
    if user.is_superuser:
        return {"*", "admin:all"}
    scopes: Set[str] = set()
    for role in user.roles:
        for scope in role.scopes:
            scopes.add(scope.name)
    return scopes


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    uow: UnitOfWork = Depends(get_uow),
) -> User:
    # Enforce per-IP rate limiting
    client_ip = request.client.host if request.client else "unknown"
    try:
        rate_limiter.enforce(
            key=f"ip:{client_ip}",
            capacity=settings.RATE_LIMIT_PER_MINUTE_IP,
            refill_rate_per_second=settings.RATE_LIMIT_PER_MINUTE_IP / 60.0,
        )
    except RateLimitExceeded as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e),
            headers={"Retry-After": str(int(e.retry_after_seconds) + 1)},
        )

    user: Optional[User] = None
    if credentials and credentials.credentials:
        try:
            payload = auth_service.verify_access_token(credentials.credentials)
            user_id = payload["sub"]
            user = await uow.users.get_by_id_with_roles(user_id)
        except TokenError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(e),
                headers={"WWW-Authenticate": "Bearer"},
            )
    elif x_api_key:
        key_hash = auth_service.hash_api_key(x_api_key)
        api_key_rec = await uow.api_keys.get_by_hash(key_hash)
        if not api_key_rec or not api_key_rec.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
        if api_key_rec.expires_at and api_key_rec.expires_at <= datetime.datetime.now(datetime.timezone.utc):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key expired")
        api_key_rec.last_used_at = datetime.datetime.now(datetime.timezone.utc)
        await uow.api_keys.update(api_key_rec)
        user = await uow.users.get_by_id_with_roles(api_key_rec.user_id)

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Per-user rate limit
    try:
        rate_limiter.enforce(
            key=f"user:{user.id}",
            capacity=settings.RATE_LIMIT_PER_MINUTE_USER,
            refill_rate_per_second=settings.RATE_LIMIT_PER_MINUTE_USER / 60.0,
        )
    except RateLimitExceeded as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e),
            headers={"Retry-After": str(int(e.retry_after_seconds) + 1)},
        )

    return user


def require_scope(required_scope: str):  # type: ignore[no-untyped-def]
    async def _checker(current_user: User = Depends(get_current_user)) -> User:
        scopes = get_user_scopes(current_user)
        if "*" in scopes or "admin:all" in scopes or required_scope in scopes:
            return current_user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing required scope: '{required_scope}'",
        )
    return _checker
