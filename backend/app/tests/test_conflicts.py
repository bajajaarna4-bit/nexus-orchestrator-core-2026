from __future__ import annotations

import pytest
from hypothesis import given, strategies as st

from backend.app.conflicts.concurrency import (
    OptimisticConcurrencyError,
    WriteConflictResolver,
)
from backend.app.conflicts.locks import (
    DeadlockDetectedError,
    DistributedLockManager,
    FencingTokenError,
)
from backend.app.conflicts.saga import SagaCoordinator, SagaStep
from backend.app.conflicts.voting import ResultConflictResolver, ToolResultCandidate
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import ConflictStatus, TaskStatus
from backend.app.domain.models import TaskNode, Workflow, WorkflowRun


def test_fencing_tokens_and_deadlock_detection() -> None:
    mgr = DistributedLockManager()

    # Worker A locks res_1, Worker B locks res_2
    lease_a = mgr.acquire("res_1", "worker_A")
    lease_b = mgr.acquire("res_2", "worker_B")
    assert lease_b.fencing_token > lease_a.fencing_token

    # Fencing token validation
    mgr.validate_fencing_token("res_1", lease_a.fencing_token)
    with pytest.raises(FencingTokenError):
        mgr.validate_fencing_token("res_1", lease_a.fencing_token)  # stale/duplicate token rejected

    # Worker A tries to acquire res_2 (held by B) -> blocks, wait edge A -> B added
    with pytest.raises(BlockingIOError):
        mgr.acquire("res_2", "worker_A")

    # Worker B tries to acquire res_1 (held by A) -> cycle B -> A -> B detected!
    with pytest.raises(DeadlockDetectedError) as exc_info:
        mgr.acquire("res_1", "worker_B")
    assert exc_info.value.victim == "worker_B"
    assert len(exc_info.value.cycle) >= 3


@given(st.lists(st.text(min_size=1, max_size=8, alphabet="abcdef"), min_size=1, max_size=10))
def test_property_lock_manager_monotonic_fencing_tokens(owners: list[str]) -> None:
    """Property-based test: every sequential lock acquisition on a resource yields strictly increasing fencing tokens."""
    mgr = DistributedLockManager()
    last_token = 0
    for owner in owners:
        grant = mgr.acquire("shared_res", owner)
        assert grant.fencing_token > last_token
        last_token = grant.fencing_token
        mgr.release("shared_res", owner)


def test_optimistic_concurrency_and_three_way_merge() -> None:
    resolver = WriteConflictResolver()
    v1 = resolver.write_optimistic("doc_1", expected_version=0, new_data={"title": "Draft", "count": 1})
    assert v1 == 1

    # Stale write with expected_version=0 fails
    with pytest.raises(OptimisticConcurrencyError):
        resolver.write_optimistic("doc_1", expected_version=0, new_data={"title": "Stale"})

    # 3-way merge
    base = {"a": 1, "b": 2, "c": 3}
    branch_a = {"a": 10, "b": 2, "c": 3}
    branch_b = {"a": 1, "b": 20, "c": 3}
    clean_merge = resolver.three_way_merge(base, branch_a, branch_b)
    assert clean_merge.has_conflicts is False
    assert clean_merge.merged == {"a": 10, "b": 20, "c": 3}

    # Conflicting 3-way merge on key 'a'
    branch_b_conflict = {"a": 99, "b": 20, "c": 3}
    conflict_merge = resolver.three_way_merge(base, branch_a, branch_b_conflict)
    assert conflict_merge.has_conflicts is True
    assert "a" in conflict_merge.conflicting_keys


@pytest.mark.asyncio
async def test_result_conflict_voting_and_escalation(uow: UnitOfWork) -> None:
    wf = Workflow(id="wf-conf-1", name="Conflict WF", definition={"nodes": [], "edges": []})
    await uow.workflows.create(wf)
    run = WorkflowRun(id="run-conf-1", workflow_id="wf-conf-1", status="running")
    await uow.workflow_runs.create(run)
    await uow.commit()

    resolver = ResultConflictResolver(confidence_threshold=0.80)

    # 1. Quorum resolution (3 candidates, 2 agree with high reliability)
    quorum_res = await resolver.resolve(
        uow,
        run_id=run.id,
        task_node_id=None,
        question="Q4 revenue?",
        candidates=[
            ToolResultCandidate(tool_id="db_primary", reliability=0.95, output={"revenue": 14_200_000}),
            ToolResultCandidate(tool_id="db_replica", reliability=0.90, output={"revenue": 14_200_000}),
            ToolResultCandidate(tool_id="flaky_cache", reliability=0.40, output={"revenue": 12_000_000}),
        ],
    )
    assert quorum_res.status == ConflictStatus.RESOLVED
    assert quorum_res.chosen_output == {"revenue": 14_200_000}

    # 2. Low confidence -> escalates to human!
    strict_resolver = ResultConflictResolver(confidence_threshold=0.95)
    esc_res = await strict_resolver.resolve(
        uow,
        run_id=run.id,
        task_node_id=None,
        question="Uncertain metric?",
        candidates=[
            ToolResultCandidate(tool_id="src_a", reliability=0.60, output={"val": 100}),
            ToolResultCandidate(tool_id="src_b", reliability=0.55, output={"val": 200}),
        ],
    )
    assert esc_res.status == ConflictStatus.ESCALATED
    assert esc_res.chosen_output is None


@pytest.mark.asyncio
async def test_saga_reverse_compensation_rollback(uow: UnitOfWork) -> None:
    wf = Workflow(id="wf-saga-1", name="Saga WF", definition={"nodes": [], "edges": []})
    await uow.workflows.create(wf)
    run = WorkflowRun(id="run-saga-1", workflow_id="wf-saga-1", status="running")
    await uow.workflow_runs.create(run)
    n1 = TaskNode(run_id=run.id, node_id="step_1", capability="sys.file.write", status=TaskStatus.COMPLETED.value)
    n2 = TaskNode(run_id=run.id, node_id="step_2", capability="comm.email.draft", status=TaskStatus.COMPLETED.value)
    await uow.task_nodes.create(n1)
    await uow.task_nodes.create(n2)
    await uow.commit()

    saga = SagaCoordinator()
    execution_order: list[str] = []

    async def undo_file(inputs: dict) -> dict:
        execution_order.append("undo_file")
        return {"deleted": inputs["path"]}

    async def undo_draft(inputs: dict) -> dict:
        execution_order.append("undo_draft")
        return {"discarded": inputs["draft_id"]}

    saga.register_compensation_handler("delete_file", undo_file)
    saga.register_compensation_handler("discard_draft", undo_draft)

    saga.record_side_effect(run.id, SagaStep(node_id="step_1", action_name="write_file", compensation_name="delete_file", compensation_inputs={"path": "/tmp/a.txt"}))
    saga.record_side_effect(run.id, SagaStep(node_id="step_2", action_name="draft_email", compensation_name="discard_draft", compensation_inputs={"draft_id": "d1"}))

    outcome = await saga.rollback(uow, run.id)
    # Must compensate in reverse order: step_2 then step_1
    assert outcome.compensated_nodes == ["step_2", "step_1"]
    assert execution_order == ["undo_draft", "undo_file"]
    assert outcome.failed_compensations == []

    loaded_n1 = await uow.task_nodes.get_by_run_and_node_id(run.id, "step_1")
    loaded_n2 = await uow.task_nodes.get_by_run_and_node_id(run.id, "step_2")
    assert loaded_n1 is not None and loaded_n1.status == TaskStatus.COMPENSATED.value
    assert loaded_n2 is not None and loaded_n2.status == TaskStatus.COMPENSATED.value
