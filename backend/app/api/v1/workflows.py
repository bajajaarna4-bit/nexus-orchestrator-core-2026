from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel

from backend.app.api.deps import (
    dag_planner,
    execution_engine,
    get_current_user,
    get_uow,
    get_user_scopes,
    require_scope,
)
from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import PartialFailurePolicy, RoutingStrategyType
from backend.app.domain.models import RoutingDecision, User, Workflow, WorkflowRun
from backend.app.domain.schemas import (
    CheckpointOut,
    DAGDefinition,
    RoutingDecisionOut,
    WorkflowCreate,
    WorkflowOut,
    WorkflowRunCreate,
    WorkflowRunOut,
)
from backend.app.planner.validator import DAGValidationError, DAGValidator

router = APIRouter(tags=["Workflows & Runs"])


class PlanGoalRequest(BaseModel):
    goal: str
    name: Optional[str] = None


@router.get("/workflows", response_model=List[WorkflowOut])
async def list_workflows(
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[Workflow]:
    return await uow.workflows.list_active()


@router.post("/workflows", response_model=WorkflowOut, status_code=status.HTTP_201_CREATED)
async def create_workflow(
    payload: WorkflowCreate,
    current_user: User = Depends(require_scope("workflow:write")),
    uow: UnitOfWork = Depends(get_uow),
) -> Workflow:
    try:
        DAGValidator.validate(payload.definition)
    except DAGValidationError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

    wf = Workflow(
        name=payload.name,
        description=payload.description,
        owner_id=current_user.id,
        definition=payload.definition.model_dump(),
        input_schema=payload.input_schema,
        output_schema=payload.output_schema,
    )
    await uow.workflows.create(wf)
    await uow.audit.record_event(
        actor_id=current_user.id,
        actor_type="user",
        action="workflow:create",
        resource_type="workflow",
        resource_id=wf.id,
        payload={"name": wf.name},
    )
    return wf


@router.post("/workflows/plan", response_model=WorkflowOut, status_code=status.HTTP_201_CREATED)
async def plan_workflow_from_goal(
    payload: PlanGoalRequest,
    current_user: User = Depends(require_scope("workflow:write")),
    uow: UnitOfWork = Depends(get_uow),
) -> Workflow:
    caps = await uow.capabilities.list_all()
    cap_names = {c.name for c in caps} or {"web.search", "db.query", "data.calc", "doc.generate", "doc.summarize", "comm.email.draft", "comm.email.send"}
    plan_res = await dag_planner.plan(goal=payload.goal, known_capabilities=cap_names)

    wf = Workflow(
        name=payload.name or f"Planned: {payload.goal[:60]}",
        description=plan_res.rationale,
        owner_id=current_user.id,
        definition=plan_res.dag.model_dump(),
    )
    await uow.workflows.create(wf)
    return wf


@router.get("/runs", response_model=List[WorkflowRunOut])
async def list_runs(
    workflow_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[WorkflowRun]:
    if workflow_id:
        return await uow.workflow_runs.list_by_workflow(workflow_id)
    return await uow.workflow_runs.list_all(limit=50)


@router.post("/runs", response_model=WorkflowRunOut, status_code=status.HTTP_201_CREATED)
async def start_run(
    payload: WorkflowRunCreate,
    current_user: User = Depends(require_scope("workflow:execute")),
    uow: UnitOfWork = Depends(get_uow),
) -> WorkflowRun:
    wf = await uow.workflows.get_by_id_with_runs(payload.workflow_id)
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")

    dag = DAGDefinition(**wf.definition)
    user_scopes = sorted(get_user_scopes(current_user))
    ceiling = payload.scope_ceiling or user_scopes

    run = await execution_engine.create_run(
        uow=uow,
        workflow_id=wf.id,
        dag=dag,
        user_id=current_user.id,
        inputs=payload.inputs,
        scope_ceiling=ceiling,
    )
    return await execution_engine.execute_run(
        uow=uow,
        run_id=run.id,
        strategy=payload.routing_strategy,
        partial_failure_policy=dag.partial_failure_policy,
    )


@router.get("/runs/{run_id}", response_model=WorkflowRunOut)
async def get_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> WorkflowRun:
    run = await uow.workflow_runs.get_with_details(run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="WorkflowRun not found")
    return run


@router.post("/runs/{run_id}/pause")
async def pause_run(
    run_id: str,
    current_user: User = Depends(require_scope("workflow:execute")),
) -> Dict[str, str]:
    await execution_engine.pause_run(run_id)
    return {"status": "pause_requested", "run_id": run_id}


@router.post("/runs/{run_id}/resume", response_model=WorkflowRunOut)
async def resume_run(
    run_id: str,
    current_user: User = Depends(require_scope("workflow:execute")),
    uow: UnitOfWork = Depends(get_uow),
) -> WorkflowRun:
    return await execution_engine.execute_run(uow=uow, run_id=run_id)


@router.post("/runs/{run_id}/cancel")
async def cancel_run(
    run_id: str,
    current_user: User = Depends(require_scope("workflow:execute")),
) -> Dict[str, str]:
    await execution_engine.cancel_run(run_id)
    return {"status": "cancel_requested", "run_id": run_id}


@router.get("/runs/{run_id}/checkpoints", response_model=List[CheckpointOut])
async def get_run_checkpoints(
    run_id: str,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> Any:
    return await uow.checkpoints.list_for_run(run_id)


@router.get("/runs/{run_id}/routing", response_model=List[RoutingDecisionOut])
async def get_run_routing_decisions(
    run_id: str,
    current_user: User = Depends(get_current_user),
    uow: UnitOfWork = Depends(get_uow),
) -> List[RoutingDecision]:
    return await uow.routing_decisions.list_for_run(run_id)
