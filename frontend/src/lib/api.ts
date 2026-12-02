import { useNexusStore } from '@/store/useNexusStore';
import {
  ApprovalInfo,
  AuditLogInfo,
  ConflictInfo,
  RoutingDecisionInfo,
  ToolHealthReport,
  ToolInfo,
  UserInfo,
  WorkflowInfo,
  WorkflowRunInfo,
} from '@/types/nexus';

const API_BASE = '/api/v1';

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = useNexusStore.getState().accessToken;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let errMsg = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      errMsg = errBody.detail || errMsg;
    } catch {
      // ignore
    }
    throw new Error(errMsg);
  }
  return res.json() as Promise<T>;
}

export const nexusApi = {
  login: async (email: string, password: string, totp_code?: string) => {
    const tokens = await apiFetch<{ access_token: string; refresh_token: string }>(
      '/auth/login',
      {
        method: 'POST',
        body: JSON.stringify({ email, password, totp_code: totp_code || undefined }),
      }
    );
    const me = await fetch(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${tokens.access_token}` },
    }).then((r) => r.json() as Promise<UserInfo>);
    return { ...tokens, user: me };
  },

  listTools: () => apiFetch<ToolInfo[]>('/tools'),
  getToolsHealth: () => apiFetch<ToolHealthReport[]>('/tools/health'),
  searchTools: (q: string) =>
    apiFetch<Array<{ tool_id: string; similarity: number }>>(
      `/tools/search?q=${encodeURIComponent(q)}`
    ),
  deprecateTool: (toolId: string) =>
    apiFetch<ToolInfo>(`/tools/${toolId}/deprecate`, { method: 'POST' }),

  listWorkflows: () => apiFetch<WorkflowInfo[]>('/workflows'),
  planWorkflow: (goal: string, name?: string) =>
    apiFetch<WorkflowInfo>('/workflows/plan', {
      method: 'POST',
      body: JSON.stringify({ goal, name }),
    }),

  listRuns: () => apiFetch<WorkflowRunInfo[]>('/runs'),
  getRun: (runId: string) => apiFetch<WorkflowRunInfo>(`/runs/${runId}`),
  startRun: (workflow_id: string, routing_strategy = 'best_score') =>
    apiFetch<WorkflowRunInfo>('/runs', {
      method: 'POST',
      body: JSON.stringify({ workflow_id, routing_strategy }),
    }),
  resumeRun: (runId: string) =>
    apiFetch<WorkflowRunInfo>(`/runs/${runId}/resume`, { method: 'POST' }),
  pauseRun: (runId: string) =>
    apiFetch<{ status: string }>(`/runs/${runId}/pause`, { method: 'POST' }),
  cancelRun: (runId: string) =>
    apiFetch<{ status: string }>(`/runs/${runId}/cancel`, { method: 'POST' }),
  getRunRouting: (runId: string) =>
    apiFetch<RoutingDecisionInfo[]>(`/runs/${runId}/routing`),

  listApprovals: () => apiFetch<ApprovalInfo[]>('/approvals'),
  decideApproval: (approvalId: string, action: 'approve' | 'reject', reason?: string) =>
    apiFetch<ApprovalInfo>(`/approvals/${approvalId}/decide`, {
      method: 'POST',
      body: JSON.stringify({ action, reason }),
    }),

  listConflicts: () => apiFetch<ConflictInfo[]>('/conflicts'),
  resolveConflict: (conflictId: string, chosen_candidate: 'a' | 'b') =>
    apiFetch<ConflictInfo>(`/conflicts/${conflictId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ resolution_strategy: 'manual_override', chosen_candidate }),
    }),

  listPolicies: () => apiFetch<Array<Record<string, unknown>>>('/policies'),
  listAuditLogs: () => apiFetch<AuditLogInfo[]>('/audit'),
  verifyAuditChain: () =>
    apiFetch<{ is_valid: boolean; total_records: number; broken_sequence_index: number | null; message: string }>(
      '/audit/verify'
    ),
  getMetrics: () => apiFetch<Record<string, unknown>>('/metrics'),
};
