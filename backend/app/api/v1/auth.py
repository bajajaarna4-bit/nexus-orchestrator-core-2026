from __future__ import annotations

import datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.deps import (
    auth_service,
    get_current_user,
    get_uow,
    get_user_scopes,
)
from backend.app.core.config import settings
from backend.app.core.crypto import verify_password
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.models import ApiKey, User
from backend.app.domain.schemas import (
    ApiKeyCreate,
    ApiKeyCreatedResponse,
    ApiKeyOut,
    RefreshTokenRequest,
    TokenResponse,
    UserLogin,
    UserOut,
)
from backend.app.security.auth import RefreshTokenReuseDetected, TokenError

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin, uow: UnitOfWork = Depends(get_uow)) -> TokenResponse:
    user = await uow.users.get_by_email(payload.email)
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled")

    if user.totp_enabled and user.totp_secret:
        if not payload.totp_code or not auth_service.verify_totp(user.totp_secret, payload.totp_code):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing TOTP MFA code")

    scopes = sorted(get_user_scopes(user))
    roles = [r.name for r in user.roles]
    access_token = auth_service.create_access_token(subject=user.id, scopes=scopes, roles=roles)
    refresh_token = auth_service.create_refresh_token(subject=user.id)

    await uow.audit.record_event(
        actor_id=user.id,
        actor_type="user",
        action="auth:login",
        resource_type="user",
        resource_id=user.id,
        payload={"email": user.email},
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(payload: RefreshTokenRequest, uow: UnitOfWork = Depends(get_uow)) -> TokenResponse:
    try:
        user_id, new_refresh = auth_service.rotate_refresh_token(payload.refresh_token)
    except RefreshTokenReuseDetected as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except TokenError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))

    user = await uow.users.get_by_id_with_roles(user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")

    scopes = sorted(get_user_scopes(user))
    roles = [r.name for r in user.roles]
    access_token = auth_service.create_access_token(subject=user.id, scopes=scopes, roles=roles)

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.post("/api-keys", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: ApiKeyCreate,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> ApiKeyCreatedResponse:
    raw_key, prefix, key_hash = auth_service.generate_api_key()
    expires_at = None
    if payload.expires_in_days:
        expires_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=payload.expires_in_days)

    key_rec = ApiKey(
        user_id=current_user.id,
        name=payload.name,
        prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        expires_at=expires_at,
    )
    await uow.api_keys.create(key_rec)
    await uow.audit.record_event(
        actor_id=current_user.id,
        actor_type="user",
        action="auth:create_api_key",
        resource_type="api_key",
        resource_id=key_rec.id,
        payload={"name": payload.name, "prefix": prefix},
    )
    return ApiKeyCreatedResponse(
        id=key_rec.id,
        name=key_rec.name,
        prefix=key_rec.prefix,
        scopes=key_rec.scopes,
        is_active=key_rec.is_active,
        expires_at=key_rec.expires_at,
        last_used_at=key_rec.last_used_at,
        created_at=key_rec.created_at,
        raw_key=raw_key,
    )


@router.get("/api-keys", response_model=List[ApiKeyOut])
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[ApiKey]:
    return await uow.api_keys.list_for_user(current_user.id)
