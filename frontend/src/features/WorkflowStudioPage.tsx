import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { GitBranch, Play, RotateCcw, Sparkles, Square } from 'lucide-react';
import { nexusApi } from '@/lib/api';
import { useNexusStore } from '@/store/useNexusStore';
import { LivingWorkflowGraph } from '@/components/LivingWorkflowGraph';

export const WorkflowStudioPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedRunId, setSelectedRunId } = useNexusStore();
  const [goalInput, setGoalInput] = useState(
    'Research competitors, pull sales data, draft a report, email it for approval'
  );
  const [selectedWorkflowId, setSelectedWorkflowId] = useState<string>('');
  const [strategy, setStrategy] = useState<string>('best_score');

  const { data: workflows = [] } = useQuery({
    queryKey: ['workflows'],
    queryFn: nexusApi.listWorkflows,
  });

  useEffect(() => {
    if (!selectedWorkflowId && workflows.length > 0) {
      setSelectedWorkflowId(workflows[0].id);
    }
  }, [workflows, selectedWorkflowId]);

  const activeWorkflow = workflows.find((w) => w.id === selectedWorkflowId) || workflows[0];

  const { data: activeRun } = useQuery({
    queryKey: ['run', selectedRunId],
    queryFn: () => nexusApi.getRun(selectedRunId!),
    enabled: !!selectedRunId,
    refetchInterval: 2000,
  });

  const planMutation = useMutation({
    mutationFn: () => nexusApi.planWorkflow(goalInput),
    onSuccess: (wf) => {
      queryClient.invalidateQueries({ queryKey: ['workflows'] });
      setSelectedWorkflowId(wf.id);
    },
  });

  const runMutation = useMutation({
    mutationFn: () => nexusApi.startRun(activeWorkflow!.id, strategy),
    onSuccess: (run) => {
      setSelectedRunId(run.id);
      queryClient.invalidateQueries({ queryKey: ['runs'] });
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });

  const resumeMutation = useMutation({
    mutationFn: () => nexusApi.resumeRun(selectedRunId!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['run', selectedRunId] });
      queryClient.invalidateQueries({ queryKey: ['runs'] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => nexusApi.cancelRun(selectedRunId!),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['run', selectedRunId] }),
  });

  return (
    <div className="space-y-6">
      {/* Goal-to-DAG Planner Bar */}
      <div className="nexus-glass rounded-2xl p-5">
        <div className="flex flex-col md:flex-row gap-3">
          <div className="flex-1">
            <label className="block text-[11px] font-mono text-cyan-400 mb-1">
              AUTONOMOUS GOAL-TO-DAG PLANNER
            </label>
            <input
              value={goalInput}
              onChange={(e) => setGoalInput(e.target.value)}
              placeholder="Describe your multi-tool workflow goal..."
              className="w-full px-4 py-2.5 rounded-xl bg-slate-950/75 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-cyan-400"
            />
          </div>
          <div className="flex items-end">
            <motion.button
              whileHover={{ scale: 1.02 }}
              whileTap={{ scale: 0.98 }}
              onClick={() => planMutation.mutate()}
              disabled={planMutation.isPending}
              className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-violet-500 to-cyan-400 text-slate-950 font-bold text-sm flex items-center gap-2 shadow-[0_0_20px_rgba(157,0,255,0.35)]"
            >
              <Sparkles className="w-4 h-4" />
              {planMutation.isPending ? 'Planning DAG...' : 'Plan DAG'}
            </motion.button>
          </div>
        </div>
      </div>

      {/* Controls & Workflow Selector */}
      <div className="nexus-glass rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <GitBranch className="w-5 h-5 text-cyan-400" />
          <select
            value={activeWorkflow?.id || ''}
            onChange={(e) => setSelectedWorkflowId(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-cyan-400"
          >
            {workflows.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name} (v{w.version})
              </option>
            ))}
          </select>

          <select
            value={strategy}
            onChange={(e) => setStrategy(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-sm text-cyan-300 font-mono focus:outline-none focus:border-cyan-400"
          >
            <option value="best_score">Strategy: best_score</option>
            <option value="cheapest">Strategy: cheapest</option>
            <option value="fastest">Strategy: fastest</option>
            <option value="redundancy">Strategy: redundancy</option>
            <option value="canary">Strategy: canary</option>
          </select>
        </div>

        <div className="flex items-center gap-2">
          <motion.button
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            disabled={!activeWorkflow || runMutation.isPending}
            onClick={() => runMutation.mutate()}
            className="px-4 py-2 rounded-xl bg-emerald-400 text-slate-950 font-bold text-sm flex items-center gap-2 shadow-[0_0_16px_rgba(0,255,163,0.35)]"
          >
            <Play className="w-4 h-4" />
            {runMutation.isPending ? 'Executing...' : 'Launch Run'}
          </motion.button>

          {selectedRunId && (
            <>
              <button
                onClick={() => resumeMutation.mutate()}
                className="px-3 py-2 rounded-xl bg-cyan-500/20 border border-cyan-500/40 text-cyan-300 text-xs font-mono flex items-center gap-1.5 hover:bg-cyan-500/30"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Resume
              </button>
              <button
                onClick={() => cancelMutation.mutate()}
                className="px-3 py-2 rounded-xl bg-rose-500/20 border border-rose-500/40 text-rose-300 text-xs font-mono flex items-center gap-1.5 hover:bg-rose-500/30"
              >
                <Square className="w-3.5 h-3.5" />
                Cancel
              </button>
            </>
          )}
        </div>
      </div>

      {/* Living React Flow DAG */}
      {activeWorkflow && (
        <LivingWorkflowGraph
          dagNodes={activeWorkflow.definition.nodes || []}
          taskRuns={activeRun?.task_nodes || []}
        />
      )}

      {/* Run Details & Task Outputs (Sanitized Text Only) */}
      {activeRun && (
        <div className="nexus-glass rounded-2xl p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-mono font-bold text-white">
              RUN {activeRun.id} — STATUS:{' '}
              <span className="text-cyan-400 uppercase">{activeRun.status}</span>
            </h3>
            <span className="text-xs font-mono text-slate-400">
              Scope Ceiling: {activeRun.scope_ceiling.join(', ')}
            </span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {activeRun.task_nodes.map((tn) => (
              <div
                key={tn.id}
                className="p-3.5 rounded-xl bg-slate-900/70 border border-slate-800 space-y-1.5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono font-bold text-slate-100">{tn.node_id}</span>
                  <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-slate-800 text-cyan-300">
                    {tn.status}
                  </span>
                </div>
                <div className="text-[11px] font-mono text-slate-400">{tn.capability}</div>
                {tn.error && (
                  <div className="text-[11px] text-rose-300 bg-rose-500/10 p-2 rounded">
                    {tn.error}
                  </div>
                )}
                {Object.keys(tn.outputs || {}).length > 0 && (
                  <pre className="text-[10px] font-mono text-emerald-300/90 bg-slate-950/70 p-2 rounded overflow-x-auto max-h-24">
                    {JSON.stringify(tn.outputs, null, 2)}
                  </pre>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
