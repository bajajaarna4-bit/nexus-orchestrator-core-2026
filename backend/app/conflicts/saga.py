from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List
from pydantic import BaseModel

from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import TaskStatus


class SagaStep(BaseModel):
    node_id: str
    action_name: str
    compensation_name: str
    compensation_inputs: Dict[str, Any]


class SagaCompensationOutcome(BaseModel):
    compensated_nodes: List[str]
    failed_compensations: List[str]


class SagaCoordinator:
    """Executes compensating actions in reverse execution order when a workflow fails."""

    def __init__(self) -> None:
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]] = {}
        self._executed_steps: Dict[str, List[SagaStep]] = {}

    def register_compensation_handler(
        self,
        compensation_name: str,
        handler: Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]],
    ) -> None:
        self._handlers[compensation_name] = handler

    def record_side_effect(self, run_id: str, step: SagaStep) -> None:
        self._executed_steps.setdefault(run_id, []).append(step)

    async def rollback(self, uow: UnitOfWork, run_id: str, actor_id: str = "saga_coordinator") -> SagaCompensationOutcome:
        steps = list(reversed(self._executed_steps.get(run_id, [])))
        compensated: List[str] = []
        failed: List[str] = []

        for step in steps:
            handler = self._handlers.get(step.compensation_name)
            try:
                if handler:
                    await handler(step.compensation_inputs)
                # Update TaskNode status to COMPENSATED if present in DB
                node = await uow.task_nodes.get_by_run_and_node_id(run_id, step.node_id)
                if node:
                    node.status = TaskStatus.COMPENSATED.value
                    await uow.task_nodes.update(node)

                await uow.audit.record_event(
                    actor_id=actor_id,
                    actor_type="system",
                    action="saga:compensate",
                    resource_type="task_node",
                    resource_id=f"{run_id}:{step.node_id}",
                    payload={"compensation": step.compensation_name, "status": "success"},
                )
                compensated.append(step.node_id)
            except Exception as exc:
                failed.append(f"{step.node_id}: {str(exc)}")
                await uow.audit.record_event(
                    actor_id=actor_id,
                    actor_type="system",
                    action="saga:compensate_failed",
                    resource_type="task_node",
                    resource_id=f"{run_id}:{step.node_id}",
                    payload={"compensation": step.compensation_name, "error": str(exc)},
                )

        await uow.commit()
        return SagaCompensationOutcome(compensated_nodes=compensated, failed_compensations=failed)
