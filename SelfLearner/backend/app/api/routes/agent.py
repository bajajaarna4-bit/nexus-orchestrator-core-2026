from fastapi import APIRouter
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

from app.agent.core import SelfLearnerAgent
from app.agent.providers import MockLLMProvider, LLMResponse
from app.agent.tools import ToolRegistry
from app.api.routes.metrics import (
    get_memory_manager,
    get_reflection_module,
    get_skill_library,
)
from app.api.routes.safety import (
    get_approval_queue,
    get_audit_log,
    get_permission_policy,
)

router = APIRouter(prefix="/agent", tags=["Agent Scaffolding"])


class AgentOverviewResponse(BaseModel):
    name: str
    status: str
    message: str
    capabilities: Dict[str, Any]


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User prompt or goal for the agent")
    max_iterations: int = Field(default=5, ge=1, le=20)


class ChatResponse(BaseModel):
    session_id: str
    status: str
    goal: str
    final_answer: str
    total_iterations: int
    duration_seconds: float
    steps: List[Dict[str, Any]] = Field(default_factory=list)
    concrete_lesson: Optional[str] = None
    extracted_skill: Optional[str] = None


async def run_agent_chat(message: str, max_iterations: int = 5) -> Dict[str, Any]:
    """Execute a live chat/goal run through SelfLearnerAgent and return structured trace."""
    memory = get_memory_manager()
    reflection = get_reflection_module()
    skills_lib = get_skill_library()
    tools = ToolRegistry(
        permission_policy=get_permission_policy(),
        audit_log=get_audit_log(),
        approval_queue=get_approval_queue(),
    )

    # Grounded offline RAG synthesis over Semantic Memory, Lessons, and Learned Skills
    sem_hits = await memory.semantic.search(query=message, limit=3)
    lesson_hits = await reflection.lessons_store.retrieve_top_lessons(query=message, limit=2)
    skill_hits = await skills_lib.retrieve(query=message, k=2)

    answer_parts: List[str] = []
    if sem_hits:
        top_mem = sem_hits[0].record
        answer_parts.append(f"Retrieved Knowledge ({top_mem.source}):\n{top_mem.content}")
    if lesson_hits:
        answer_parts.append(f"Relevant Past Lesson [{lesson_hits[0].task_type}]: {lesson_hits[0].concrete_lesson}")
    if skill_hits:
        sk = skill_hits[0]
        answer_parts.append(
            f"Matching Learned Skill: `{sk['name']}` v{sk['active_version']} "
            f"(success rate: {round(sk['success_rate'] * 100)}%) — {sk['description']}"
        )
    if not answer_parts:
        answer_parts.append(
            f"Processed goal: '{message}'. Consulted {len(memory.semantic._local_records)} semantic memories "
            f"and {len(skills_lib.list_skills())} learned skills."
        )

    synthesized_answer = "\n\n".join(answer_parts)

    provider = MockLLMProvider(
        scripted_responses=[
            LLMResponse(
                thought=f"Retrieved {len(sem_hits)} semantic memories, {len(lesson_hits)} lessons, and {len(skill_hits)} skills for '{message}'.",
                content=synthesized_answer,
                tool_calls=[],
            )
        ]
    )

    agent = SelfLearnerAgent(
        provider=provider,
        memory=memory,
        tools=tools,
        reflection_module=reflection,
        skill_library=skills_lib,
        max_iterations=max_iterations,
    )
    state = await agent.run(goal=message)
    return {
        "session_id": state.session_id,
        "status": state.status,
        "goal": state.goal,
        "final_answer": state.final_answer or "Task completed.",
        "total_iterations": state.total_iterations,
        "duration_seconds": state.total_duration_seconds,
        "steps": [
            {
                "iteration": s.iteration,
                "thought": s.plan_thought,
                "tool": s.action_tool,
                "observation": s.observation,
                "success": s.success,
            }
            for s in state.steps
        ],
        "concrete_lesson": state.reflection.concrete_lesson if state.reflection else None,
        "extracted_skill": state.extracted_skill.name if state.extracted_skill else None,
    }


@router.get("/status", response_model=AgentOverviewResponse)
async def get_agent_status() -> AgentOverviewResponse:
    return AgentOverviewResponse(
        name="SelfLearner Core",
        status="scaffolded",
        message="Self-learning AI agent system initialized. Feature loops pending implementation.",
        capabilities={
            "isolated_sandbox": True,
            "episodic_memory": True,
            "skill_synthesis": True,
            "continuous_critique": True,
        },
    )


@router.post("/chat", response_model=ChatResponse, summary="Live Agent Chat")
async def chat_with_agent(req: ChatRequest) -> ChatResponse:
    res = await run_agent_chat(req.message, max_iterations=req.max_iterations)
    try:
        from app.api.routes.ws import build_dashboard_snapshot, ws_manager
        snap = await build_dashboard_snapshot()
        await ws_manager.broadcast("snapshot", snap)
    except Exception:
        pass
    return ChatResponse(**res)


@router.get("/brain", summary="Get Live Brain & Dashboard Snapshot")
async def get_brain_snapshot() -> Dict[str, Any]:
    from app.api.routes.ws import build_dashboard_snapshot
    return await build_dashboard_snapshot()
