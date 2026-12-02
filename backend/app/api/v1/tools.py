from __future__ import annotations

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.api.deps import (
    get_current_user,
    get_uow,
    require_scope,
    tool_registry,
)
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.models import Capability, Tool, User
from backend.app.domain.schemas import (
    CapabilityOut,
    ToolHealthReport,
    ToolOut,
    ToolVersionOut,
)
from backend.app.registry.manifest import ToolManifest

router = APIRouter(tags=["Tools & Capabilities"])


@router.get("/tools", response_model=List[ToolOut])
async def list_tools(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Tool]:
    return await uow.tools.list_active_tools()


@router.post("/tools", response_model=ToolVersionOut, status_code=status.HTTP_201_CREATED)
async def register_tool(
    manifest: ToolManifest,
    current_user: User = Depends(require_scope("tool:write")),
    uow: UnitOfWork = Depends(get_uow),
) -> Any:
    return await tool_registry.register_tool(uow, manifest, actor_id=current_user.id)


@router.get("/tools/health", response_model=List[ToolHealthReport])
async def get_tools_health(
    current_user: User = Depends(get_current_user),
) -> List[ToolHealthReport]:
    return tool_registry.health_monitor.get_all_reports()


@router.get("/tools/search")
async def semantic_search_tools(
    q: str = Query(..., min_length=1),
    top_k: int = Query(5, ge=1, le=20),
    current_user: User = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    matches = tool_registry.semantic_index.search(q, top_k=top_k)
    return [{"tool_id": tid, "similarity": score} for tid, score in matches]


@router.get("/tools/{tool_id}", response_model=ToolOut)
async def get_tool(
    tool_id: str,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> Tool:
    tool = await uow.tools.get_by_id_with_versions(tool_id)
    if not tool:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tool not found")
    return tool


@router.post("/tools/{tool_id}/deprecate", response_model=ToolOut)
async def deprecate_tool(
    tool_id: str,
    current_user: User = Depends(require_scope("tool:write")),
    uow: UnitOfWork = Depends(get_uow),
) -> Tool:
    try:
        return await tool_registry.deprecate_tool(uow, tool_id, actor_id=current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/tools/{tool_id}/rollback/{target_version}", response_model=ToolVersionOut)
async def rollback_tool_version(
    tool_id: str,
    target_version: str,
    current_user: User = Depends(require_scope("tool:write")),
    uow: UnitOfWork = Depends(get_uow),
) -> Any:
    try:
        return await tool_registry.rollback_version(uow, tool_id, target_version, actor_id=current_user.id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/capabilities", response_model=List[CapabilityOut])
async def list_capabilities(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Capability]:
    return await uow.capabilities.list_all()
