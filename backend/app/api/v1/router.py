from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.v1 import auth, governance, observability, tools, users, workflows

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(tools.router)
api_router.include_router(workflows.router)
api_router.include_router(governance.router)
api_router.include_router(observability.router)
