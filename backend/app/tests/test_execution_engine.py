from __future__ import annotations

import pytest
from hypothesis import given, strategies as st

from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import (
    ApprovalStatus,
    PartialFailurePolicy,
    RiskLevel,
    RoutingStrategyType,
    TaskStatus,
    WorkflowStatus,
)
from backend.app.domain.models import Workflow
from backend.app.domain.schemas import DAGDefinition, DAGNodeSchema
from backend.app.executor.engine import ParallelExecutionEngine
from backend.app.llm.mock import MockLLMProvider
from backend.app.planner.planner import DAGPlannerService, ReplanLimitExceeded
from backend.app.planner.validator import DAGValidationError, DAGValidator
from backend.app.registry.manifest import ToolManifest
from backend.app.registry.service import ToolRegistryService
from backend.app.router.service import CapabilityRouterService


def test_dag_validator_rejects_cycles_and_unknown_capabilities() -> None:
    # Cycle: A -> B -> A
    cyclic_dag = DAGDefinition(
        nodes=[
            DAGNodeSchema(node_id="a", capability="web.search", dependencies=["b"]),
            DAGNodeSchema(node_id="b", capability="doc.summarize", dependencies=["a"]),
        ]
    )
    with pytest.raises(DAGValidationError, match="Cycle detected"):
        DAGValidator.validate(cyclic_dag)

    # Disallowed capability
    bad_cap_dag = DAGDefinition(
        nodes=[
            DAGNodeSchema(node_id="a", capability="system.shell_exec", dependencies=[]),
        ]
    )
    with pytest.raises(DAGValidationError, match="allow-list"):
        DAGValidator.validate(bad_cap_dag)


@given(st.integers(min_value=2, max_value=15))
def test_property_dag_topological_order_valid(num_nodes: int) -> None:
    """Property-based test: any forward-only DAG always yields a valid topological sort."""
    nodes = []
    for i in range(num_nodes):
        deps = [f"n_{j}" for j in range(i) if (i + j) % 3 == 0]
        nodes.append(DAGNodeSchema(node_id=f"n_{i}", capability="web.search", dependencies=deps))
    dag = DAGDefinition(nodes=nodes)
    order = DAGValidator.validate(dag)
    assert len(order) == num_nodes
    pos = {nid: idx for idx, nid in enumerate(order)}
    for n in nodes:
        for dep in n.dependencies:
            assert pos[dep] < pos[n.node_id]


async def _setup_demo_tools(registry: ToolRegistryService, uow: UnitOfWork) -> None:
    tools = [
        ToolManifest(
            id="web_search_duckduckgo",
            name="DuckDuckGo",
            version="1.0.0",
            description="Web search",
            capabilities=["web.search"],
        ),
        ToolManifest(
            id="db_query",
            name="DB Query",
            version="2.1.0",
            description="Sales DB",
            capabilities=["db.query"],
            risk_level=RiskLevel.MEDIUM,
        ),
        ToolManifest(
            id="calculator",
            name="Calc",
            version="1.0.0",
            description="Calculator",
            capabilities=["data.calc"],
        ),
        ToolManifest(
            id="doc_generator",
            name="Doc Gen",
            version="1.0.0",
            description="Report generator",
            capabilities=["doc.generate"],
        ),
        ToolManifest(
            id="email_drafter",
            name="Email Drafter",
            version="1.0.0",
            description="Draft email",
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


@pytest.mark.asyncio
async def test_parallel_execution_with_approval_gate_and_checkpoints(uow: UnitOfWork) -> None:
    registry = ToolRegistryService()
    await _setup_demo_tools(registry, uow)
    router = CapabilityRouterService(registry)
    engine = ParallelExecutionEngine(registry, router)
    planner = DAGPlannerService(llm=MockLLMProvider())

    known_caps = {"web.search", "db.query", "data.calc", "doc.generate", "comm.email.draft", "comm.email.send"}
    plan_res = await planner.plan("Research competitors, pull sales data, draft a report, email it for approval", known_caps)
    assert len(plan_res.dag.nodes) == 6

    wf = Workflow(id="wf-exec-1", name="Demo Intel", definition=plan_res.dag.model_dump())
    await uow.workflows.create(wf)
    await uow.commit()

    run = await engine.create_run(uow, wf.id, plan_res.dag, user_id="requester-1")

    # 1. Execute until approval gate pauses at 'email_send'
    paused_run = await engine.execute_run(uow, run.id)
    assert paused_run.status == WorkflowStatus.PAUSED.value

    by_id = {n.node_id: n for n in paused_run.task_nodes}
    assert by_id["search_competitors"].status == TaskStatus.COMPLETED.value
    assert by_id["pull_sales_data"].status == TaskStatus.COMPLETED.value
    assert by_id["calculate_growth"].status == TaskStatus.COMPLETED.value
    assert by_id["draft_report"].status == TaskStatus.COMPLETED.value
    assert by_id["email_draft"].status == TaskStatus.COMPLETED.value
    assert by_id["email_send"].status == TaskStatus.WAITING_APPROVAL.value

    # Checkpoints saved for the 5 completed nodes
    cps = await uow.checkpoints.list_for_run(run.id)
    assert len(cps) == 5

    # 2. Approver separation: requester cannot self-approve
    pending_approvals = await uow.approvals.list_pending()
    assert len(pending_approvals) == 1
    approval = pending_approvals[0]

    with pytest.raises(PermissionError, match="self-approve"):
        await engine.decide_approval(uow, approval.id, approver_id="requester-1", approve=True)

    # 3. Different approver approves -> resume run from checkpoint -> completes!
    await engine.decide_approval(uow, approval.id, approver_id="admin-2", approve=True, reason="LGTM")
    completed_run = await engine.execute_run(uow, run.id)
    assert completed_run.status == WorkflowStatus.COMPLETED.value
    assert "email_send" in completed_run.outputs


@pytest.mark.asyncio
async def test_replan_limit_enforced() -> None:
    planner = DAGPlannerService(llm=MockLLMProvider(), max_replans=1)
    caps = {"web.search", "doc.summarize"}
    res = await planner.replan("goal", "n1", "timeout", [], caps, current_replan_count=0)
    assert len(res.dag.nodes) == 1

    with pytest.raises(ReplanLimitExceeded):
        await planner.replan("goal", "n1", "timeout", [], caps, current_replan_count=1)
