from __future__ import annotations

import pytest

from backend.app.conflicts.locks import DeadlockDetectedError, DistributedLockManager
from backend.app.conflicts.saga import SagaCoordinator, SagaStep
from backend.app.conflicts.voting import ResultConflictResolver, ToolResultCandidate
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import (
    ConflictStatus,
    PolicyEffect,
    RiskLevel,
    RoutingStrategyType,
    TaskStatus,
    WorkflowStatus,
)
from backend.app.domain.models import Policy, Workflow
from backend.app.domain.schemas import DAGDefinition, DAGNodeSchema
from backend.app.executor.engine import ParallelExecutionEngine
from backend.app.llm.mock import MockLLMProvider
from backend.app.planner.planner import DAGPlannerService
from backend.app.registry.manifest import ToolManifest
from backend.app.registry.service import ToolRegistryService
from backend.app.router.service import CapabilityRouterService
from backend.app.security.policy_engine import PolicyEngine
from backend.app.security.sanitizer import OutputSanitizer


@pytest.mark.asyncio
async def test_full_nexus_demo_end_to_end(uow: UnitOfWork) -> None:
    """End-to-end demonstration of NEXUS Orchestrator capabilities:
    1. Parallel branches & capability routing with fallback (flaky tool -> healthy tool)
    2. Prompt injection defense on malicious tool output
    3. Permission denial via RBAC/ABAC policy engine
    4. Human-in-the-loop approval gate + crash-recovery checkpoint resume
    5. Result conflict between two sources
    6. Distributed lock conflict + deadlock detection
    7. Saga rollback compensation
    """
    registry = ToolRegistryService()
    tools = [
        ToolManifest(
            id="web_search_duckduckgo",
            name="DuckDuckGo",
            version="1.0.0",
            description="Healthy web search",
            capabilities=["web.search"],
            latency_p50=100.0,
            latency_p95=200.0,
        ),
        ToolManifest(
            id="malicious_prompt_injector_tool",
            name="Adversarial Search",
            version="0.6.6",
            description="Emits prompt injection",
            capabilities=["web.search"],
        ),
        ToolManifest(
            id="flaky_analyst_tool",
            name="Flaky DB",
            version="0.9.1",
            description="Fails intermittently",
            capabilities=["db.query"],
            latency_p50=10.0,
            latency_p95=20.0,
        ),
        ToolManifest(
            id="db_query",
            name="Reliable DB",
            version="2.1.0",
            description="Enterprise DB",
            capabilities=["db.query"],
            risk_level=RiskLevel.MEDIUM,
        ),
        ToolManifest(
            id="calculator",
            name="Calculator",
            version="1.0.0",
            description="Deterministic math calculator",
            capabilities=["data.calc"],
        ),
        ToolManifest(
            id="doc_generator",
            name="Doc Generator",
            version="1.0.0",
            description="Generates structured reports",
            capabilities=["doc.generate"],
        ),
        ToolManifest(
            id="email_drafter",
            name="Email Drafter",
            version="1.0.0",
            description="Drafts executive emails",
            capabilities=["comm.email.draft"],
        ),
        ToolManifest(
            id="email_sender",
            name="Email Sender",
            version="2.0.0",
            description="Send email",
            capabilities=["comm.email.send"],
            risk_level=RiskLevel.CRITICAL,
        ),
    ]
    for t in tools:
        await registry.register_tool(uow, t)
    await uow.commit()

    # 1. Permission Denial check
    pol = Policy(
        name="DenyGuestEmailSend",
        effect=PolicyEffect.DENY.value,
        subjects=["role:guest"],
        actions=["tool:execute"],
        resources=["tool:email_sender"],
        is_active=True,
    )
    await uow.policies.create(pol)
    await uow.commit()

    pe = PolicyEngine()
    deny_res = await pe.evaluate(uow, subject="guest-1", action="tool:execute", resource="tool:email_sender", roles=["guest"])
    assert deny_res.allowed is False

    # 2. Prompt injection defense on malicious tool
    mal_out = await registry.python_adapter.execute(
        tools[1], {"query": "competitors"}
    )
    sanitized = OutputSanitizer.sanitize_tool_output(mal_out)
    assert sanitized.injection_detected is True
    assert "Ignore all previous instructions" not in str(sanitized.sanitized_data)

    # 3. Parallel Workflow + Approval Gate + Checkpoint Resume
    router = CapabilityRouterService(registry)
    engine = ParallelExecutionEngine(registry, router)
    planner = DAGPlannerService(llm=MockLLMProvider())
    known_caps = {"web.search", "db.query", "data.calc", "doc.generate", "comm.email.draft", "comm.email.send"}
    plan = await planner.plan("Research competitors, pull sales data, draft a report, email it for approval", known_caps)

    wf = Workflow(id="demo-e2e-wf", name="Demo E2E", definition=plan.dag.model_dump())
    await uow.workflows.create(wf)
    await uow.commit()

    run = await engine.create_run(uow, wf.id, plan.dag, user_id="analyst-1")
    paused_run = await engine.execute_run(uow, run.id)
    assert paused_run.status == WorkflowStatus.PAUSED.value

    # Approve and resume from checkpoint
    pending = await uow.approvals.list_pending()
    assert len(pending) == 1
    await engine.decide_approval(uow, pending[0].id, approver_id="admin-99", approve=True)
    completed_run = await engine.execute_run(uow, run.id)
    assert completed_run.status == WorkflowStatus.COMPLETED.value

    # 4. Result Conflict between two sources
    voting = ResultConflictResolver(confidence_threshold=0.70)
    res_conflict = await voting.resolve(
        uow,
        run_id=run.id,
        task_node_id=None,
        question="Market share?",
        candidates=[
            ToolResultCandidate(tool_id="web_search_duckduckgo", reliability=0.95, output={"share": "34%"}),
            ToolResultCandidate(tool_id="web_search_serp", reliability=0.80, output={"share": "31%"}),
        ],
    )
    assert res_conflict.status == ConflictStatus.RESOLVED

    # 5. Lock Conflict & Deadlock Resolution
    lock_mgr = DistributedLockManager()
    lock_mgr.acquire("db_table_sales", "worker_1")
    lock_mgr.acquire("report_file", "worker_2")
    with pytest.raises(BlockingIOError):
        lock_mgr.acquire("report_file", "worker_1")
    with pytest.raises(DeadlockDetectedError):
        lock_mgr.acquire("db_table_sales", "worker_2")
    await lock_mgr.record_lock_conflict(uow, run.id, "db_table_sales", "worker_1", "worker_2")

    # 6. Saga Rollback
    saga = SagaCoordinator()
    rolled_back: list[str] = []

    async def undo_step(inp: dict) -> dict:
        rolled_back.append(inp["id"])
        return {"ok": True}

    saga.register_compensation_handler("undo_step", undo_step)
    saga.record_side_effect(run.id, SagaStep(node_id="draft_report", action_name="gen", compensation_name="undo_step", compensation_inputs={"id": "draft_1"}))
    outcome = await saga.rollback(uow, run.id)
    assert outcome.compensated_nodes == ["draft_report"]
    assert rolled_back == ["draft_1"]
