"""WebSocket live stream and connection manager for real-time SelfLearner dashboard updates."""

import asyncio
import json
import logging
from typing import Any, Dict, List, Set
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.routes.metrics import (
    get_benchmark_suite,
    get_curriculum_engine,
    get_memory_manager,
    get_reflection_module,
    get_skill_library,
)
from app.api.routes.safety import get_approval_queue, get_audit_log, get_permission_policy

logger = logging.getLogger("selflearner.api.ws")

router = APIRouter(tags=["WebSocket Live Stream"])


class ConnectionManager:
    """Manages active WebSocket dashboard connections and broadcasts live state events."""

    def __init__(self) -> None:
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"Dashboard WebSocket connected (total={len(self.active_connections)}).")

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)
        logger.info(f"Dashboard WebSocket disconnected (total={len(self.active_connections)}).")

    async def send_event(self, websocket: WebSocket, event_type: str, payload: Any) -> None:
        try:
            await websocket.send_text(json.dumps({"type": event_type, "payload": payload}, default=str))
        except Exception as exc:
            logger.debug(f"Failed sending WS event '{event_type}': {exc}")

    async def broadcast(self, event_type: str, payload: Any) -> None:
        if not self.active_connections:
            return
        message = json.dumps({"type": event_type, "payload": payload}, default=str)
        dead: List[WebSocket] = []
        for conn in list(self.active_connections):
            try:
                await conn.send_text(message)
            except Exception:
                dead.append(conn)
        for conn in dead:
            self.active_connections.discard(conn)


ws_manager = ConnectionManager()


async def build_dashboard_snapshot() -> Dict[str, Any]:
    """Assemble a complete live snapshot of Brain, Timeline, Benchmarks, Approvals, and Audit Log."""
    memory = get_memory_manager()
    reflection = get_reflection_module()
    skills_lib = get_skill_library()
    benchmarks = get_benchmark_suite()
    curriculum = get_curriculum_engine()
    approvals = get_approval_queue()
    audit_log = get_audit_log()
    permissions = get_permission_policy()

    # Memory counts
    short_term_count = len(memory.short_term._messages) if hasattr(memory.short_term, "_messages") else 0
    semantic_count = len(memory.semantic._local_records)
    episodic_count = memory.episodic.count()
    lessons_records = list(reflection.lessons_store.semantic_memory._local_records.values())

    recent_lessons = [
        {
            "id": rec.id,
            "task_type": rec.metadata.get("task_type", "general"),
            "concrete_lesson": rec.metadata.get("concrete_lesson", rec.content),
            "what_worked": rec.metadata.get("what_worked", ""),
            "what_failed": rec.metadata.get("what_failed", ""),
            "tags": rec.metadata.get("tags", []),
            "success": rec.metadata.get("success", True),
            "timestamp": rec.timestamp.isoformat(),
        }
        for rec in sorted(lessons_records, key=lambda r: r.timestamp, reverse=True)[:8]
    ]

    learned_skills = [
        {
            "id": sk.id,
            "name": sk.name,
            "description": sk.description,
            "active_version": sk.active_version,
            "success_rate": sk.current.success_rate,
            "invocations": sk.total_invocations,
            "tags": sk.tags,
            "rollbacks": len(sk.rollback_history),
        }
        for sk in skills_lib.list_skills()
    ]

    episodic_tasks = memory.episodic.list_tasks(limit=20)
    timeline = [
        {
            "task_id": t.task_id,
            "goal": t.goal,
            "outcome": t.outcome,
            "duration": t.duration,
            "timestamp": t.timestamp.isoformat(),
            "steps_taken": t.steps_taken,
            "error_messages": t.error_messages,
            "task_type": t.metadata.get("task_type", "general"),
        }
        for t in episodic_tasks
    ]

    trend = benchmarks.get_trend_report(limit=20)
    task_improvement = {
        k: v.model_dump() for k, v in reflection.tracker.get_all_metrics().items()
    }

    return {
        "brain": {
            "memory_counts": {
                "short_term": short_term_count,
                "semantic": semantic_count,
                "episodic": episodic_count,
                "lessons": len(lessons_records),
                "skills": len(learned_skills),
            },
            "recent_lessons": recent_lessons,
            "learned_skills": learned_skills,
        },
        "timeline": timeline,
        "learning_progress": {
            "benchmark_trend": trend.model_dump(),
            "task_improvement": task_improvement,
            "curriculum": curriculum.get_metrics().model_dump(),
        },
        "safety": {
            "approvals": [r.model_dump() for r in approvals.list_requests()[:20]],
            "permissions": permissions.list_rules(),
            "audit_log": [e.model_dump() for e in audit_log.query(limit=15)],
        },
    }


@router.websocket("/ws")
async def dashboard_websocket(websocket: WebSocket) -> None:
    """Bi-directional WebSocket channel pushing live state snapshots and handling chat triggers."""
    await ws_manager.connect(websocket)
    try:
        # Send immediate initial snapshot
        snapshot = await build_dashboard_snapshot()
        await ws_manager.send_event(websocket, "snapshot", snapshot)

        while True:
            raw_msg = await websocket.receive_text()
            try:
                data = json.loads(raw_msg)
            except json.JSONDecodeError:
                continue

            msg_type = data.get("type")
            if msg_type == "ping":
                await ws_manager.send_event(websocket, "pong", {"ok": True})
            elif msg_type == "request_snapshot":
                snap = await build_dashboard_snapshot()
                await ws_manager.send_event(websocket, "snapshot", snap)
            elif msg_type == "chat":
                user_prompt = str(data.get("message", "")).strip()
                if user_prompt:
                    await _handle_ws_chat(websocket, user_prompt)

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as exc:
        logger.warning(f"WebSocket connection error: {exc}")
        ws_manager.disconnect(websocket)


async def _handle_ws_chat(websocket: WebSocket, user_prompt: str) -> None:
    """Run AgentLoop for a WebSocket chat prompt using RAG-grounded reasoning and stream updates."""
    from app.api.routes.agent import run_agent_chat

    await ws_manager.send_event(websocket, "agent_status", {"status": "thinking", "goal": user_prompt})
    res = await run_agent_chat(user_prompt, max_iterations=5)

    await ws_manager.send_event(
        websocket,
        "chat_reply",
        {
            "session_id": res["session_id"],
            "goal": res["goal"],
            "status": res["status"],
            "final_answer": res["final_answer"],
            "total_iterations": res["total_iterations"],
            "duration_seconds": res["duration_seconds"],
            "lesson": res.get("concrete_lesson"),
            "extracted_skill": res.get("extracted_skill"),
        },
    )

    # Broadcast updated snapshot to all connected dashboard clients
    updated = await build_dashboard_snapshot()
    await ws_manager.broadcast("snapshot", updated)
