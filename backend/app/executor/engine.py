from __future__ import annotations

import asyncio
import datetime
import random
import time
from typing import Any, Dict, List, Optional, Set

from backend.app.core.config import settings
from backend.app.core.events import EventBus, OrchestratorEvent, global_event_bus
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import (
    ApprovalStatus,
    PartialFailurePolicy,
    RiskLevel,
    RoutingStrategyType,
    TaskStatus,
    WorkflowStatus,
)
from backend.app.domain.models import (
    Approval,
    Checkpoint,
    TaskAttempt,
    TaskNode,
    WorkflowRun,
)
from backend.app.domain.schemas import DAGDefinition, DAGNodeSchema
from backend.app.executor.artifacts import ArtifactStore
from backend.app.planner.validator import DAGValidator
from backend.app.registry.manifest import ToolManifest
from backend.app.registry.service import ToolRegistryService
from backend.app.router.service import CapabilityRouterService
from backend.app.security.sanitizer import OutputSanitizer
from backend.app.security.scoping import ScopeCeilingManager


class ApprovalRequiredException(Exception):
    def __init__(self, approval_id: str, node_id: str) -> None:
        super().__init__(f"Approval '{approval_id}' required for node '{node_id}'")
        self.approval_id = approval_id
        self.node_id = node_id


class ParallelExecutionEngine:
    """Topological concurrent DAG execution engine with checkpoints, bulkheads, retries, and approvals."""

    def __init__(
        self,
        registry: ToolRegistryService,
        router: CapabilityRouterService,
        event_bus: Optional[EventBus] = None,
        max_concurrent_tasks: Optional[int] = None,
    ) -> None:
        self.registry = registry
        self.router = router
        self.event_bus = event_bus or global_event_bus
        self.artifacts = ArtifactStore()
        self.scope_manager = ScopeCeilingManager()

        self._global_sem = asyncio.Semaphore(max_concurrent_tasks or settings.MAX_CONCURRENT_TASKS)
        self._tool_sems: Dict[str, asyncio.Semaphore] = {}
        self._cancel_flags: Dict[str, bool] = {}
        self._pause_flags: Dict[str, bool] = {}

        # Dead-letter queue & poison-task quarantine
        self.dead_letter_queue: List[Dict[str, Any]] = []
        self.quarantined_tasks: Set[str] = set()

    def _get_tool_semaphore(self, tool_id: str, limit: int = 5) -> asyncio.Semaphore:
        if tool_id not in self._tool_sems:
            self._tool_sems[tool_id] = asyncio.Semaphore(limit)
        return self._tool_sems[tool_id]

    async def _emit(
        self,
        event_type: str,
        run_id: str,
        node_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        await self.event_bus.publish(
            OrchestratorEvent(
                event_type=event_type,
                run_id=run_id,
                node_id=node_id,
                payload=payload or {},
            )
        )

    async def create_run(
        self,
        uow: UnitOfWork,
        workflow_id: str,
        dag: DAGDefinition,
        user_id: str,
        inputs: Optional[Dict[str, Any]] = None,
        scope_ceiling: Optional[List[str]] = None,
    ) -> WorkflowRun:
        DAGValidator.validate(dag)
        run = WorkflowRun(
            workflow_id=workflow_id,
            user_id=user_id,
            status=WorkflowStatus.PENDING.value,
            inputs=inputs or {},
            scope_ceiling=scope_ceiling or ["*"],
        )
        await uow.workflow_runs.create(run)

        for node_schema in dag.nodes:
            tn = TaskNode(
                run_id=run.id,
                node_id=node_schema.node_id,
                capability=node_schema.capability,
                status=TaskStatus.PENDING.value,
                inputs=node_schema.inputs,
                risk_level=node_schema.risk_level.value,
                dependencies=node_schema.dependencies,
                idempotency_key=f"{run.id}:{node_schema.node_id}",
                compensation_node_id=node_schema.compensation_node_id,
            )
            await uow.task_nodes.create(tn)

        await uow.audit.record_event(
            actor_id=user_id,
            actor_type="user",
            action="workflow_run:create",
            resource_type="workflow_run",
            resource_id=run.id,
            payload={"workflow_id": workflow_id, "node_count": len(dag.nodes)},
        )
        await uow.commit()
        return run

    async def execute_run(
        self,
        uow: UnitOfWork,
        run_id: str,
        strategy: RoutingStrategyType = RoutingStrategyType.BEST_SCORE,
        partial_failure_policy: PartialFailurePolicy = PartialFailurePolicy.FAIL_FAST,
        auto_approve_for_test: bool = False,
    ) -> WorkflowRun:
        run = await uow.workflow_runs.get_with_details(run_id)
        if not run:
            raise ValueError(f"WorkflowRun '{run_id}' not found")

        self._cancel_flags[run_id] = False
        self._pause_flags[run_id] = False

        run.status = WorkflowStatus.RUNNING.value
        if not run.started_at:
            run.started_at = datetime.datetime.now(datetime.timezone.utc)
        await uow.workflow_runs.update(run)
        await uow.commit()
        await self._emit("run.started", run_id, payload={"workflow_id": run.workflow_id})

        # Load completed outputs from checkpoints / completed nodes (for crash recovery!)
        node_outputs: Dict[str, Dict[str, Any]] = {}
        for tn in run.task_nodes:
            if tn.status == TaskStatus.COMPLETED.value:
                node_outputs[tn.node_id] = tn.outputs

        latest_cp = await uow.checkpoints.get_latest_for_run(run_id)
        checkpoint_seq = latest_cp.sequence_number if latest_cp else 0
        idempotency_cache: Dict[str, Dict[str, Any]] = {
            tn.idempotency_key: tn.outputs
            for tn in run.task_nodes
            if tn.status == TaskStatus.COMPLETED.value and tn.idempotency_key
        }

        while True:
            if self._cancel_flags.get(run_id):
                run.status = WorkflowStatus.CANCELLED.value
                await uow.workflow_runs.update(run)
                await uow.commit()
                await self._emit("run.cancelled", run_id)
                return run

            if self._pause_flags.get(run_id):
                run.status = WorkflowStatus.PAUSED.value
                await uow.workflow_runs.update(run)
                await uow.commit()
                await self._emit("run.paused", run_id)
                return run

            nodes = await uow.task_nodes.list_for_run(run_id)
            by_id = {n.node_id: n for n in nodes}

            # Check terminal conditions
            pending_or_running = [
                n for n in nodes
                if n.status in (TaskStatus.PENDING.value, TaskStatus.SCHEDULED.value, TaskStatus.RUNNING.value)
            ]
            waiting_approval = [n for n in nodes if n.status == TaskStatus.WAITING_APPROVAL.value]
            failed_nodes = [n for n in nodes if n.status == TaskStatus.FAILED.value]

            if failed_nodes and partial_failure_policy == PartialFailurePolicy.FAIL_FAST:
                run.status = WorkflowStatus.FAILED.value
                run.error = f"Node '{failed_nodes[0].node_id}' failed: {failed_nodes[0].error}"
                run.finished_at = datetime.datetime.now(datetime.timezone.utc)
                await uow.workflow_runs.update(run)
                await uow.commit()
                await self._emit("run.failed", run_id, payload={"error": run.error})
                return run

            if waiting_approval and not pending_or_running:
                run.status = WorkflowStatus.PAUSED.value
                await uow.workflow_runs.update(run)
                await uow.commit()
                await self._emit("run.waiting_approval", run_id, payload={"nodes": [n.node_id for n in waiting_approval]})
                return run

            if not pending_or_running and not waiting_approval:
                if failed_nodes and partial_failure_policy != PartialFailurePolicy.BEST_EFFORT:
                    run.status = WorkflowStatus.FAILED.value
                    run.error = f"{len(failed_nodes)} node(s) failed"
                else:
                    run.status = WorkflowStatus.COMPLETED.value
                    run.outputs = node_outputs
                run.finished_at = datetime.datetime.now(datetime.timezone.utc)
                await uow.workflow_runs.update(run)
                await uow.commit()
                await self._emit("run.completed", run_id, payload={"status": run.status})
                return run

            # Find ready nodes (all dependencies COMPLETED)
            ready: List[TaskNode] = []
            for n in nodes:
                if n.status != TaskStatus.PENDING.value:
                    continue
                deps_ok = all(
                    by_id[dep].status == TaskStatus.COMPLETED.value
                    for dep in n.dependencies
                    if dep in by_id
                )
                deps_failed = any(
                    by_id[dep].status in (TaskStatus.FAILED.value, TaskStatus.CANCELLED.value)
                    for dep in n.dependencies
                    if dep in by_id
                )
                if deps_failed and partial_failure_policy != PartialFailurePolicy.BEST_EFFORT:
                    n.status = TaskStatus.SKIPPED.value
                    await uow.task_nodes.update(n)
                    continue
                if deps_ok:
                    ready.append(n)

            if not ready:
                # No ready nodes and no waiting approvals -> deadlock or dependency skip
                await uow.commit()
                break

            # Execute ready nodes concurrently (tool execution is parallel; DB writes serialized via db_lock)
            db_lock = asyncio.Lock()
            tasks = [
                self._execute_single_node(
                    uow=uow,
                    run=run,
                    node=node,
                    node_outputs=node_outputs,
                    idempotency_cache=idempotency_cache,
                    strategy=strategy,
                    db_lock=db_lock,
                    auto_approve_for_test=auto_approve_for_test,
                )
                for node in ready
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Save checkpoint after batch of ready nodes completes
            for node, res in zip(ready, results):
                if node.status == TaskStatus.COMPLETED.value:
                    node_outputs[node.node_id] = node.outputs
                    checkpoint_seq += 1
                    cp = Checkpoint(
                        run_id=run.id,
                        node_id=node.node_id,
                        sequence_number=checkpoint_seq,
                        state_snapshot={"completed_nodes": list(node_outputs.keys()), "outputs": node_outputs},
                    )
                    await uow.checkpoints.create(cp)
                    await self._emit(
                        "checkpoint.saved",
                        run.id,
                        node_id=node.node_id,
                        payload={"sequence": checkpoint_seq},
                    )

            await uow.commit()

        return await uow.workflow_runs.get_with_details(run_id) or run

    async def _execute_single_node(
        self,
        uow: UnitOfWork,
        run: WorkflowRun,
        node: TaskNode,
        node_outputs: Dict[str, Dict[str, Any]],
        idempotency_cache: Dict[str, Dict[str, Any]],
        strategy: RoutingStrategyType,
        db_lock: asyncio.Lock,
        auto_approve_for_test: bool = False,
        max_retries: int = 3,
    ) -> None:
        # 1. Idempotency check
        if node.idempotency_key and node.idempotency_key in idempotency_cache:
            async with db_lock:
                node.outputs = idempotency_cache[node.idempotency_key]
                node.status = TaskStatus.COMPLETED.value
                await uow.task_nodes.update(node)
            await self._emit("task.completed", run.id, node.node_id, {"idempotent_hit": True})
            return

        # 2. Approval gate for HIGH / CRITICAL risk
        if node.risk_level in (RiskLevel.HIGH.value, RiskLevel.CRITICAL.value) and not auto_approve_for_test:
            async with db_lock:
                existing_approvals = await uow.approvals.list_for_run(run.id)
                node_approvals = [a for a in existing_approvals if a.task_node_id == node.id]
                approved = any(a.status == ApprovalStatus.APPROVED.value for a in node_approvals)
                rejected = any(a.status == ApprovalStatus.REJECTED.value for a in node_approvals)

                if rejected:
                    node.status = TaskStatus.FAILED.value
                    node.error = "Human approval rejected"
                    await uow.task_nodes.update(node)
                    await self._emit("task.failed", run.id, node.node_id, {"error": node.error})
                    return

                if not approved:
                    if not node_approvals:
                        approval = Approval(
                            run_id=run.id,
                            task_node_id=node.id,
                            requester_id=run.user_id or "system",
                            status=ApprovalStatus.PENDING.value,
                            reason=f"Execution of {node.risk_level.upper()} risk capability '{node.capability}' requires human sign-off.",
                            risk_level=node.risk_level,
                            expires_at=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=24),
                        )
                        await uow.approvals.create(approval)
                        await self._emit(
                            "approval.requested",
                            run.id,
                            node.node_id,
                            {"approval_id": approval.id, "risk_level": node.risk_level},
                        )
                    node.status = TaskStatus.WAITING_APPROVAL.value
                    await uow.task_nodes.update(node)
                    return

        # 3. Resolve inputs via ArtifactStore
        resolved_inputs = self.artifacts.resolve_inputs(node.inputs, node_outputs)

        # 4. Route capability to best tool + fallback chain
        async with db_lock:
            node.status = TaskStatus.RUNNING.value
            await uow.task_nodes.update(node)
            available_scopes = set(run.scope_ceiling) if run.scope_ceiling else None
            route_res = await self.router.route(
                uow=uow,
                requested_capability=node.capability,
                inputs=resolved_inputs,
                strategy=strategy,
                available_scopes=available_scopes,
                run_id=run.id,
                task_node_id=node.id,
            )
        await self._emit("task.started", run.id, node.node_id, {"capability": node.capability})

        candidates = [route_res.selected] + route_res.fallback_chain
        last_error: Optional[str] = None

        for cand in candidates:
            async with db_lock:
                tv = await uow.tool_versions.get_by_tool_and_version(cand.tool_id, cand.version)
                if not tv:
                    continue
                manifest = ToolManifest(**tv.manifest)
                node.tool_version_id = tv.id
                tv_id = tv.id

            # Retry loop with exponential backoff + jitter
            for attempt in range(1, max_retries + 1):
                if self._cancel_flags.get(run.id):
                    async with db_lock:
                        node.status = TaskStatus.CANCELLED.value
                        await uow.task_nodes.update(node)
                    return

                start_t = time.perf_counter()
                try:
                    # Mint single-use scoped credential
                    task_scopes = self.scope_manager.compute_task_minimal_scopes(
                        set(run.scope_ceiling or ["*"]),
                        manifest.required_scopes,
                    )
                    ephemeral_token = self.scope_manager.mint_single_use_tool_credential(
                        run.id, node.id, manifest.id, task_scopes
                    )
                    # Consume inside boundary before execution
                    self.scope_manager.consume_tool_credential(ephemeral_token, manifest.id)

                    async with self._global_sem:
                        async with self._get_tool_semaphore(manifest.id, limit=max(1, manifest.rate_limit // 10)):
                            raw_output = await self.registry.execute_tool(
                                manifest=manifest,
                                inputs=resolved_inputs,
                                context={"run_id": run.id, "task_id": node.id},
                            )

                    duration_ms = (time.perf_counter() - start_t) * 1000.0
                    # Prompt-injection & output sanitization
                    sanitized = OutputSanitizer.sanitize_tool_output(raw_output)
                    stored_output = self.artifacts.put(run.id, node.node_id, sanitized.sanitized_data)

                    async with db_lock:
                        attempt_rec = TaskAttempt(
                            task_node_id=node.id,
                            attempt_number=attempt,
                            tool_version_id=tv_id,
                            status=TaskStatus.COMPLETED.value,
                            duration_ms=round(duration_ms, 2),
                            completed_at=datetime.datetime.now(datetime.timezone.utc),
                            raw_input=OutputSanitizer.redact_sensitive_data(resolved_inputs),
                            raw_output=stored_output,
                        )
                        uow.session.add(attempt_rec)
                        await self.router.record_outcome(uow, manifest.id, manifest.version, True, duration_ms)

                        node.outputs = stored_output
                        node.status = TaskStatus.COMPLETED.value
                        if node.idempotency_key:
                            idempotency_cache[node.idempotency_key] = stored_output
                        await uow.task_nodes.update(node)

                    await self._emit(
                        "task.completed",
                        run.id,
                        node.node_id,
                        {
                            "tool_id": manifest.id,
                            "duration_ms": round(duration_ms, 2),
                            "injection_flagged": sanitized.injection_detected,
                        },
                    )
                    return

                except Exception as exc:
                    duration_ms = (time.perf_counter() - start_t) * 1000.0
                    last_error = str(exc)
                    async with db_lock:
                        attempt_rec = TaskAttempt(
                            task_node_id=node.id,
                            attempt_number=attempt,
                            tool_version_id=tv_id,
                            status=TaskStatus.FAILED.value,
                            duration_ms=round(duration_ms, 2),
                            completed_at=datetime.datetime.now(datetime.timezone.utc),
                            error=last_error,
                            raw_input=OutputSanitizer.redact_sensitive_data(resolved_inputs),
                        )
                        uow.session.add(attempt_rec)
                        await self.router.record_outcome(uow, manifest.id, manifest.version, False, duration_ms)

                    if attempt < max_retries:
                        backoff = min(2.0, (0.05 * (2 ** (attempt - 1))) + random.uniform(0, 0.05))
                        await asyncio.sleep(backoff)

        # All candidates and retries exhausted -> Dead-Letter Queue & Quarantine
        async with db_lock:
            node.status = TaskStatus.FAILED.value
            node.error = last_error or "All tool candidates exhausted"
            await uow.task_nodes.update(node)

        self.dead_letter_queue.append({
            "run_id": run.id,
            "node_id": node.node_id,
            "capability": node.capability,
            "error": node.error,
        })
        self.quarantined_tasks.add(f"{run.id}:{node.node_id}")
        await self._emit("task.failed", run.id, node.node_id, {"error": node.error, "dlq": True})

    async def pause_run(self, run_id: str) -> None:
        self._pause_flags[run_id] = True

    async def cancel_run(self, run_id: str) -> None:
        self._cancel_flags[run_id] = True

    async def decide_approval(
        self,
        uow: UnitOfWork,
        approval_id: str,
        approver_id: str,
        approve: bool,
        reason: Optional[str] = None,
    ) -> Approval:
        approval = await uow.approvals.get_by_id(approval_id)
        if not approval:
            raise ValueError(f"Approval '{approval_id}' not found")
        if approval.requester_id == approver_id:
            raise PermissionError("Approver separation violation: requester cannot self-approve")
        if approval.status != ApprovalStatus.PENDING.value:
            raise ValueError(f"Approval '{approval_id}' is already {approval.status}")

        approval.approver_id = approver_id
        approval.status = ApprovalStatus.APPROVED.value if approve else ApprovalStatus.REJECTED.value
        if reason:
            approval.reason = f"{approval.reason} | Decision: {reason}"
        await uow.approvals.update(approval)

        # Reset waiting node back to PENDING so execute_run picks it up (or fails it if rejected)
        node = await uow.task_nodes.get_by_id(approval.task_node_id)
        if node:
            node.status = TaskStatus.PENDING.value if approve else TaskStatus.FAILED.value
            if not approve:
                node.error = f"Approval rejected by {approver_id}"
            await uow.task_nodes.update(node)

        await uow.audit.record_event(
            actor_id=approver_id,
            actor_type="user",
            action="approval:decide",
            resource_type="approval",
            resource_id=approval.id,
            payload={"approved": approve, "run_id": approval.run_id},
        )
        await uow.commit()
        return approval
