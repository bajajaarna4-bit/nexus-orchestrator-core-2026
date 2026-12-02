export interface UserInfo {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  totp_enabled: boolean;
  roles: Array<{ id: string; name: string; description: string }>;
}

export interface ToolVersionInfo {
  id: string;
  tool_id: string;
  version: string;
  adapter_type: string;
  is_active: boolean;
  capabilities: Array<{ id: string; name: string; category: string }>;
}

export interface ToolInfo {
  id: string;
  name: string;
  description: string;
  owner: string;
  status: string;
  risk_level: string;
  cost_estimate: number;
  latency_p50: number;
  latency_p95: number;
  success_rate: number;
  rate_limit: number;
  timeout: number;
  idempotent: boolean;
  side_effects: string[];
  versions: ToolVersionInfo[];
}

export interface ToolHealthReport {
  tool_id: string;
  version: string;
  circuit_breaker_state: 'closed' | 'open' | 'half_open';
  consecutive_failures: number;
  success_rate_ema: number;
  latency_p50_ema: number;
  latency_p95_ema: number;
  is_healthy: boolean;
}

export interface DAGNode {
  node_id: string;
  capability: string;
  inputs: Record<string, unknown>;
  dependencies: string[];
  risk_level: string;
}

export interface DAGEdge {
  source: string;
  target: string;
}

export interface WorkflowInfo {
  id: string;
  name: string;
  description: string;
  version: number;
  definition: {
    nodes: DAGNode[];
    edges: DAGEdge[];
    partial_failure_policy?: string;
  };
  is_active: boolean;
  created_at: string;
}

export interface TaskNodeRun {
  id: string;
  run_id: string;
  node_id: string;
  capability: string;
  status: string;
  inputs: Record<string, unknown>;
  outputs: Record<string, unknown>;
  error: string | null;
  risk_level: string;
  dependencies: string[];
}

export interface WorkflowRunInfo {
  id: string;
  workflow_id: string;
  status: string;
  inputs: Record<string, unknown>;
  outputs: Record<string, unknown>;
  error: string | null;
  scope_ceiling: string[];
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  task_nodes: TaskNodeRun[];
}

export interface RoutingDecisionInfo {
  id: string;
  run_id: string;
  task_node_id: string;
  requested_capability: string;
  strategy: string;
  selected_tool_id: string;
  selected_version: string;
  candidate_scores: Array<{
    tool_id: string;
    version: string;
    total_score: number;
    score_breakdown: Record<string, number>;
    cost_estimate: number;
    latency_p95: number;
    reliability: number;
    eligible: boolean;
    disqualification_reason?: string;
  }>;
  fallback_chain: Array<{ tool_id: string; version: string; total_score: number }>;
  explanation: string;
  created_at: string;
}

export interface ApprovalInfo {
  id: string;
  run_id: string;
  task_node_id: string;
  requester_id: string;
  approver_id: string | null;
  status: 'pending' | 'approved' | 'rejected' | 'expired';
  reason: string;
  risk_level: string;
  expires_at: string;
  created_at: string;
}

export interface ConflictInfo {
  id: string;
  run_id: string;
  task_node_id: string | null;
  conflict_type: string;
  severity: string;
  status: string;
  candidate_a: Record<string, unknown>;
  candidate_b: Record<string, unknown>;
  resolution_strategy: string;
  resolution_outcome: Record<string, unknown>;
  resolved_by: string | null;
  created_at: string;
}

export interface AuditLogInfo {
  id: string;
  sequence_number: number;
  prev_hash: string;
  current_hash: string;
  actor_id: string;
  actor_type: string;
  action: string;
  resource_type: string;
  resource_id: string;
  payload_hash: string;
  created_at: string;
}

export interface OrchestratorEvent {
  event_type: string;
  run_id: string;
  node_id?: string | null;
  payload: Record<string, unknown>;
  timestamp: string;
}
