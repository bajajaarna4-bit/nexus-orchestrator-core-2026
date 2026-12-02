from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from backend.app.domain.enums import (
    AdapterType,
    ApprovalStatus,
    CircuitBreakerState,
    ConflictStatus,
    ConflictType,
    PartialFailurePolicy,
    PolicyEffect,
    RiskLevel,
    RoutingStrategyType,
    TaskStatus,
    ToolStatus,
    WorkflowStatus,
)


class OrmBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# =====================================================================
# Auth, User, Role, Scope
# =====================================================================

class ScopeBase(BaseModel):
    name: str = Field(..., max_length=100)
    description: str = Field(default="", max_length=500)
    risk_level: RiskLevel = RiskLevel.LOW


class ScopeCreate(ScopeBase):
    pass


class ScopeOut(ScopeBase, OrmBase):
    id: str
    created_at: datetime.datetime


class RoleBase(BaseModel):
    name: str = Field(..., max_length=100)
    description: str = Field(default="", max_length=500)


class RoleCreate(RoleBase):
    scope_ids: List[str] = Field(default_factory=list)


class RoleOut(RoleBase, OrmBase):
    id: str
    created_at: datetime.datetime
    scopes: List[ScopeOut] = Field(default_factory=list)


class UserCreate(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8)
    full_name: str = Field(default="")
    is_superuser: bool = False
    role_ids: List[str] = Field(default_factory=list)


class UserUpdate(BaseModel):
    email: Optional[str] = Field(default=None, min_length=3, max_length=255)
    password: Optional[str] = Field(default=None, min_length=8)
    full_name: Optional[str] = None
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None
    role_ids: Optional[List[str]] = None


class UserOut(OrmBase):
    id: str
    email: str
    full_name: str
    is_active: bool
    is_superuser: bool
    totp_enabled: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime
    roles: List[RoleOut] = Field(default_factory=list)


class UserLogin(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str
    totp_code: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class ApiKeyCreate(BaseModel):
    name: str = Field(..., max_length=100)
    scopes: List[str] = Field(default_factory=list)
    expires_in_days: Optional[int] = None


class ApiKeyOut(OrmBase):
    id: str
    name: str
    prefix: str
    scopes: List[str]
    is_active: bool
    expires_at: Optional[datetime.datetime]
    last_used_at: Optional[datetime.datetime]
    created_at: datetime.datetime


class ApiKeyCreatedResponse(ApiKeyOut):
    raw_key: str


# =====================================================================
# Policies (RBAC + ABAC)
# =====================================================================

class PolicyCreate(BaseModel):
    name: str = Field(..., max_length=100)
    description: str = Field(default="", max_length=500)
    version: int = 1
    effect: PolicyEffect = PolicyEffect.DENY
    subjects: List[str] = Field(default_factory=list)
    actions: List[str] = Field(default_factory=list)
    resources: List[str] = Field(default_factory=list)
    conditions: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class PolicyUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    version: Optional[int] = None
    effect: Optional[PolicyEffect] = None
    subjects: Optional[List[str]] = None
    actions: Optional[List[str]] = None
    resources: Optional[List[str]] = None
    conditions: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class PolicyOut(PolicyCreate, OrmBase):
    id: str
    created_at: datetime.datetime
    updated_at: datetime.datetime


class PolicyEvaluationRequest(BaseModel):
    subject: str
    action: str
    resource: str
    context: Dict[str, Any] = Field(default_factory=dict)


class PolicyEvaluationResult(BaseModel):
    allowed: bool
    matched_policy_id: Optional[str] = None
    effect: PolicyEffect
    reason: str


# =====================================================================
# Capabilities & Tools
# =====================================================================

class CapabilityCreate(BaseModel):
    name: str = Field(..., max_length=100)
    description: str = Field(default="", max_length=500)
    category: str = Field(default="general", max_length=100)


class CapabilityOut(CapabilityCreate, OrmBase):
    id: str
    created_at: datetime.datetime


class ToolManifest(BaseModel):
    id: str = Field(..., description="Unique tool slug, e.g. web_search_duckduckgo")
    name: str = Field(..., max_length=200)
    version: str = Field(..., description="SemVer string, e.g. 1.0.0")
    description: str
    capabilities: List[str] = Field(..., min_length=1)
    adapter_type: AdapterType = AdapterType.PYTHON
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)
    required_scopes: List[str] = Field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.LOW
    cost_estimate: float = 0.0
    latency_p50: float = 100.0
    latency_p95: float = 300.0
    rate_limit: int = 60
    timeout: float = 30.0
    idempotent: bool = True
    side_effects: List[str] = Field(default_factory=list)
    owner: str = "system"
    status: ToolStatus = ToolStatus.ACTIVE
    checksum: str = ""
    adapter_config: Dict[str, Any] = Field(default_factory=dict)


class ToolVersionOut(OrmBase):
    id: str
    tool_id: str
    version: str
    adapter_type: str
    manifest: Dict[str, Any]
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    required_scopes: List[str]
    checksum: str
    is_active: bool
    created_at: datetime.datetime
    capabilities: List[CapabilityOut] = Field(default_factory=list)


class ToolOut(OrmBase):
    id: str
    name: str
    description: str
    owner: str
    status: str
    risk_level: str
    cost_estimate: float
    latency_p50: float
    latency_p95: float
    success_rate: float
    rate_limit: int
    timeout: float
    idempotent: bool
    side_effects: List[str]
    created_at: datetime.datetime
    updated_at: datetime.datetime
    versions: List[ToolVersionOut] = Field(default_factory=list)


class ToolHealthReport(BaseModel):
    tool_id: str
    version: str
    circuit_breaker_state: CircuitBreakerState
    consecutive_failures: int
    success_rate_ema: float
    latency_p50_ema: float
    latency_p95_ema: float
    last_probe_time: Optional[datetime.datetime]
    is_healthy: bool


# =====================================================================
# Workflows, DAG, Runs, Tasks
# =====================================================================

class DAGNodeSchema(BaseModel):
    node_id: str
    capability: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    dependencies: List[str] = Field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.LOW
    retry_policy: Dict[str, Any] = Field(default_factory=lambda: {"max_retries": 3, "backoff_ms": 500})
    compensation_node_id: Optional[str] = None
    pinned_tool_id: Optional[str] = None
    pinned_version: Optional[str] = None


class DAGEdgeSchema(BaseModel):
    source: str
    target: str


class DAGDefinition(BaseModel):
    nodes: List[DAGNodeSchema]
    edges: List[DAGEdgeSchema] = Field(default_factory=list)
    partial_failure_policy: PartialFailurePolicy = PartialFailurePolicy.FAIL_FAST


class WorkflowCreate(BaseModel):
    name: str = Field(..., max_length=200)
    description: str = Field(default="")
    definition: DAGDefinition
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)


class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    definition: Optional[DAGDefinition] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class WorkflowOut(OrmBase):
    id: str
    name: str
    description: str
    owner_id: Optional[str]
    version: int
    definition: Dict[str, Any]
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    is_active: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime


class WorkflowRunCreate(BaseModel):
    workflow_id: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    scope_ceiling: List[str] = Field(default_factory=list)
    routing_strategy: RoutingStrategyType = RoutingStrategyType.BEST_SCORE


class TaskAttemptOut(OrmBase):
    id: str
    attempt_number: int
    tool_version_id: Optional[str]
    status: str
    duration_ms: float
    started_at: datetime.datetime
    completed_at: Optional[datetime.datetime]
    error: Optional[str]
    raw_input: Dict[str, Any]
    raw_output: Dict[str, Any]


class TaskNodeOut(OrmBase):
    id: str
    run_id: str
    node_id: str
    capability: str
    tool_version_id: Optional[str]
    status: str
    inputs: Dict[str, Any]
    outputs: Dict[str, Any]
    error: Optional[str]
    risk_level: str
    dependencies: List[str]
    idempotency_key: Optional[str]
    compensation_node_id: Optional[str]
    created_at: datetime.datetime
    updated_at: datetime.datetime
    attempts: List[TaskAttemptOut] = Field(default_factory=list)


class CheckpointOut(OrmBase):
    id: str
    run_id: str
    node_id: str
    sequence_number: int
    state_snapshot: Dict[str, Any]
    created_at: datetime.datetime


class WorkflowRunOut(OrmBase):
    id: str
    workflow_id: str
    user_id: Optional[str]
    status: str
    inputs: Dict[str, Any]
    outputs: Dict[str, Any]
    error: Optional[str]
    scope_ceiling: List[str]
    started_at: Optional[datetime.datetime]
    finished_at: Optional[datetime.datetime]
    created_at: datetime.datetime
    updated_at: datetime.datetime
    task_nodes: List[TaskNodeOut] = Field(default_factory=list)


# =====================================================================
# Approvals, Conflicts, Locks, AuditLog, Secrets, Routing
# =====================================================================

class ApprovalOut(OrmBase):
    id: str
    run_id: str
    task_node_id: str
    requester_id: str
    approver_id: Optional[str]
    status: str
    reason: str
    risk_level: str
    expires_at: datetime.datetime
    created_at: datetime.datetime
    updated_at: datetime.datetime


class ApprovalActionRequest(BaseModel):
    action: str = Field(..., description="'approve' or 'reject'")
    reason: Optional[str] = None


class ConflictOut(OrmBase):
    id: str
    run_id: str
    task_node_id: Optional[str]
    conflict_type: str
    severity: str
    status: str
    candidate_a: Dict[str, Any]
    candidate_b: Dict[str, Any]
    resolution_strategy: str
    resolution_outcome: Dict[str, Any]
    resolved_by: Optional[str]
    created_at: datetime.datetime
    updated_at: datetime.datetime


class ConflictResolveRequest(BaseModel):
    resolution_strategy: str
    chosen_candidate: Optional[str] = None  # "a", "b", or custom
    custom_resolution: Optional[Dict[str, Any]] = None


class LockOut(OrmBase):
    id: str
    resource_id: str
    owner_id: str
    fencing_token: int
    lease_duration_ms: int
    expires_at: datetime.datetime
    created_at: datetime.datetime


class SecretCreate(BaseModel):
    name: str = Field(..., max_length=255)
    value: str
    tags: List[str] = Field(default_factory=list)


class SecretOut(OrmBase):
    id: str
    name: str
    owner_id: str
    tags: List[str]
    key_version: int
    created_at: datetime.datetime
    updated_at: datetime.datetime


class AuditLogOut(OrmBase):
    id: str
    sequence_number: int
    prev_hash: str
    current_hash: str
    actor_id: str
    actor_type: str
    action: str
    resource_type: str
    resource_id: str
    payload_hash: str
    metadata_json: Dict[str, Any]
    created_at: datetime.datetime


class AuditChainVerificationResponse(BaseModel):
    is_valid: bool
    total_records: int
    broken_sequence_index: Optional[int] = None
    message: str


class CandidateScoreOut(BaseModel):
    tool_id: str
    version: str
    total_score: float
    score_breakdown: Dict[str, float]


class RoutingDecisionOut(OrmBase):
    id: str
    run_id: str
    task_node_id: str
    requested_capability: str
    strategy: str
    selected_tool_id: str
    selected_version: str
    candidate_scores: List[Dict[str, Any]]
    fallback_chain: List[Dict[str, Any]]
    explanation: str
    created_at: datetime.datetime
