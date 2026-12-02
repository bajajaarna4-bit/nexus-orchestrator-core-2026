import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, Check, ShieldAlert, ShieldCheck, X } from 'lucide-react';
import { nexusApi } from '@/lib/api';

export const GovernancePage: React.FC = () => {
  const queryClient = useQueryClient();

  const { data: approvals = [] } = useQuery({
    queryKey: ['approvals'],
    queryFn: nexusApi.listApprovals,
  });
  const { data: conflicts = [] } = useQuery({
    queryKey: ['conflicts'],
    queryFn: nexusApi.listConflicts,
  });
  const { data: policies = [] } = useQuery({
    queryKey: ['policies'],
    queryFn: nexusApi.listPolicies,
  });

  const decideMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'approve' | 'reject' }) =>
      nexusApi.decideApproval(id, action, `Operator ${action}d via Mission Control`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
      queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
  });

  const resolveConflictMutation = useMutation({
    mutationFn: ({ id, cand }: { id: string; cand: 'a' | 'b' }) =>
      nexusApi.resolveConflict(id, cand),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['conflicts'] });
    },
  });

  return (
    <div className="space-y-6">
      {/* Human-in-the-Loop Approval Inbox */}
      <div className="nexus-glass rounded-2xl p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-amber-400" />
            Human-in-the-Loop Approval Inbox
          </h2>
          <span className="text-xs font-mono text-amber-300">
            {approvals.filter((a) => a.status === 'pending').length} PENDING
          </span>
        </div>

        <div className="space-y-3">
          <AnimatePresence>
            {approvals.length === 0 ? (
              <div className="text-xs text-slate-400 py-6 text-center">
                No approval requests yet. High/Critical risk workflow nodes will pause here.
              </div>
            ) : (
              approvals.map((app) => (
                <motion.div
                  key={app.id}
                  layout
                  initial={{ opacity: 0, x: -12 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 12 }}
                  className="p-4 rounded-xl bg-slate-900/75 border border-slate-800 flex flex-col md:flex-row md:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono uppercase px-2 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">
                        {app.risk_level}
                      </span>
                      <span className="text-xs font-mono text-slate-400">
                        Run {app.run_id.slice(0, 8)}
                      </span>
                      <span
                        className={`text-[10px] font-mono uppercase px-2 py-0.5 rounded ${
                          app.status === 'pending'
                            ? 'bg-amber-500/20 text-amber-300'
                            : app.status === 'approved'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : 'bg-rose-500/20 text-rose-300'
                        }`}
                      >
                        {app.status}
                      </span>
                    </div>
                    <p className="text-sm text-slate-200">{app.reason}</p>
                    <p className="text-[11px] font-mono text-slate-500">
                      Expires: {new Date(app.expires_at).toLocaleString()}
                    </p>
                  </div>

                  {app.status === 'pending' && (
                    <div className="flex items-center gap-2 shrink-0">
                      <motion.button
                        whileHover={{ scale: 1.03 }}
                        whileTap={{ scale: 0.97 }}
                        onClick={() => decideMutation.mutate({ id: app.id, action: 'approve' })}
                        className="px-3.5 py-2 rounded-xl bg-emerald-400 text-slate-950 font-bold text-xs flex items-center gap-1.5"
                      >
                        <Check className="w-3.5 h-3.5" />
                        Approve
                      </motion.button>
                      <motion.button
                        whileHover={{ scale: 1.03 }}
                        whileTap={{ scale: 0.97 }}
                        onClick={() => decideMutation.mutate({ id: app.id, action: 'reject' })}
                        className="px-3.5 py-2 rounded-xl bg-rose-500/20 border border-rose-500/40 text-rose-300 font-bold text-xs flex items-center gap-1.5"
                      >
                        <X className="w-3.5 h-3.5" />
                        Reject
                      </motion.button>
                    </div>
                  )}
                </motion.div>
              ))
            )}
          </AnimatePresence>
        </div>
      </div>

      {/* Conflicts Timeline */}
      <div className="nexus-glass rounded-2xl p-6 space-y-4">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 text-rose-400" />
          Conflict Resolution Timeline
        </h2>
        {conflicts.length === 0 ? (
          <div className="text-xs text-slate-400 py-4 text-center">
            No conflicts recorded.
          </div>
        ) : (
          <div className="space-y-3">
            {conflicts.map((c) => {
              const isResolved = c.status === 'resolved';
              return (
                <motion.div
                  key={c.id}
                  layout
                  className={`p-4 rounded-xl border transition-colors ${
                    isResolved
                      ? 'bg-emerald-500/10 border-emerald-500/30'
                      : 'bg-rose-500/10 border-rose-500/30'
                  }`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-mono font-bold uppercase text-white">
                      {c.conflict_type} CONFLICT • {c.resolution_strategy}
                    </span>
                    <span
                      className={`text-[10px] font-mono uppercase px-2 py-0.5 rounded ${
                        isResolved ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'
                      }`}
                    >
                      {c.status}
                    </span>
                  </div>
                  {!isResolved && (
                    <div className="flex gap-2 mt-2">
                      <button
                        onClick={() => resolveConflictMutation.mutate({ id: c.id, cand: 'a' })}
                        className="px-3 py-1 rounded-lg bg-cyan-500/20 text-cyan-300 text-xs font-mono"
                      >
                        Accept Candidate A
                      </button>
                      <button
                        onClick={() => resolveConflictMutation.mutate({ id: c.id, cand: 'b' })}
                        className="px-3 py-1 rounded-lg bg-violet-500/20 text-violet-300 text-xs font-mono"
                      >
                        Accept Candidate B
                      </button>
                    </div>
                  )}
                </motion.div>
              );
            })}
          </div>
        )}
      </div>

      {/* Active RBAC / ABAC Policies */}
      <div className="nexus-glass rounded-2xl p-6 space-y-3">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-cyan-400" />
          Active RBAC & ABAC Policies (Deny-by-Default)
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {policies.map((p, idx) => (
            <div key={String(p.id || idx)} className="p-4 rounded-xl bg-slate-900/70 border border-slate-800">
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm font-semibold text-white">{String(p.name)}</span>
                <span
                  className={`text-[10px] font-mono uppercase px-2 py-0.5 rounded ${
                    p.effect === 'allow'
                      ? 'bg-emerald-500/20 text-emerald-300'
                      : 'bg-rose-500/20 text-rose-300'
                  }`}
                >
                  {String(p.effect)}
                </span>
              </div>
              <p className="text-xs text-slate-400">{String(p.description)}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
