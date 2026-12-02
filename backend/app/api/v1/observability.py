from __future__ import annotations

from typing import Any, Dict
from fastapi import APIRouter, Depends, Response, WebSocket, WebSocketDisconnect

from backend.app.api.deps import (
    cost_accounting,
    get_current_user,
    metrics_registry,
)
from backend.app.core.config import settings
from backend.app.core.events import global_event_bus
from backend.app.domain.models import User

router = APIRouter(tags=["Observability, Health & Live Stream"])


@router.get("/health")
async def health_check() -> Dict[str, str]:
    return {"status": "healthy", "service": settings.PROJECT_NAME, "version": settings.VERSION}


@router.get("/ready")
async def readiness_check() -> Dict[str, str]:
    return {"status": "ready"}


@router.get("/metrics")
async def get_metrics_json(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "counters": dict(metrics_registry.counters),
        "gauges": dict(metrics_registry.gauges),
        "cost_accounting": cost_accounting.summary(),
        "recent_events_count": len(global_event_bus.history),
    }


@router.get("/metrics/prometheus")
async def get_prometheus_metrics() -> Response:
    content = metrics_registry.render_prometheus()
    return Response(content=content, media_type="text/plain; version=0.0.4")


@router.get("/settings")
async def get_settings_info(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "project_name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT,
        "llm_provider": settings.LLM_PROVIDER,
        "max_concurrent_tasks": settings.MAX_CONCURRENT_TASKS,
        "rate_limit_per_minute_user": settings.RATE_LIMIT_PER_MINUTE_USER,
    }


@router.websocket("/ws")
async def websocket_event_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    # Replay recent events first for instant UI hydration
    for past_event in global_event_bus.history[-20:]:
        await websocket.send_json(past_event.model_dump())
    try:
        async for event in global_event_bus.subscribe():
            await websocket.send_json(event.model_dump())
    except WebSocketDisconnect:
        pass
