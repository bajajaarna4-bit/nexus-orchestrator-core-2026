import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { Award, Scale } from 'lucide-react';
import { nexusApi } from '@/lib/api';
import { useNexusStore } from '@/store/useNexusStore';

export const RoutingInspectorPage: React.FC = () => {
  const { selectedRunId, setSelectedRunId } = useNexusStore();
  const { data: runs = [] } = useQuery({ queryKey: ['runs'], queryFn: nexusApi.listRuns });

  const effectiveRunId = selectedRunId || runs[0]?.id || null;

  const { data: decisions = [] } = useQuery({
    queryKey: ['routing', effectiveRunId],
    queryFn: () => nexusApi.getRunRouting(effectiveRunId!),
    enabled: !!effectiveRunId,
  });

  return (
    <div className="space-y-6">
      <div className="nexus-glass rounded-2xl p-5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Scale className="w-5 h-5 text-amber-400" />
          <div>
            <h2 className="text-base font-semibold text-white">Capability Routing Inspector</h2>
            <p className="text-xs text-slate-400">Multi-objective scoring & fallback chains</p>
          </div>
        </div>

        <select
          value={effectiveRunId || ''}
          onChange={(e) => setSelectedRunId(e.target.value)}
          className="px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs font-mono text-cyan-300"
        >
          {runs.map((r) => (
            <option key={r.id} value={r.id}>
              Run {r.id.slice(0, 12)} ({r.status})
            </option>
          ))}
        </select>
      </div>

      {decisions.length === 0 ? (
        <div className="nexus-glass rounded-2xl p-10 text-center text-sm text-slate-400">
          No routing decisions recorded yet. Launch a workflow run in Workflow Studio.
        </div>
      ) : (
        <div className="space-y-4">
          {decisions.map((dec) => {
            const sortedCandidates = [...dec.candidate_scores].sort(
              (a, b) => b.total_score - a.total_score
            );
            return (
              <motion.div
                key={dec.id}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                className="nexus-glass rounded-2xl p-5 space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                      {dec.requested_capability}
                    </span>
                    <span className="text-xs font-mono text-slate-400">
                      strategy: {dec.strategy}
                    </span>
                  </div>
                  <span className="text-xs font-mono text-emerald-300 flex items-center gap-1.5">
                    <Award className="w-4 h-4" />
                    Winner: {dec.selected_tool_id} v{dec.selected_version}
                  </span>
                </div>

                <p className="text-xs text-slate-300 bg-slate-900/60 p-3 rounded-xl border border-slate-800">
                  {dec.explanation}
                </p>

                <div className="space-y-2.5">
                  {sortedCandidates.map((cand) => {
                    const isWinner =
                      cand.tool_id === dec.selected_tool_id &&
                      cand.version === dec.selected_version;
                    return (
                      <div
                        key={`${cand.tool_id}-${cand.version}`}
                        className={`p-3 rounded-xl border ${
                          isWinner
                            ? 'bg-emerald-500/10 border-emerald-400/40'
                            : 'bg-slate-900/50 border-slate-800'
                        }`}
                      >
                        <div className="flex items-center justify-between text-xs font-mono mb-1.5">
                          <span className="text-slate-100 font-semibold">
                            {cand.tool_id}@{cand.version}
                          </span>
                          <span className={isWinner ? 'text-emerald-300' : 'text-slate-400'}>
                            {cand.eligible
                              ? `Score: ${(cand.total_score * 100).toFixed(1)}%`
                              : `DISQUALIFIED: ${cand.disqualification_reason}`}
                          </span>
                        </div>
                        <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
                          <motion.div
                            initial={{ width: 0 }}
                            animate={{ width: `${Math.round(cand.total_score * 100)}%` }}
                            transition={{ duration: 0.6, ease: 'easeOut' }}
                            className={`h-full rounded-full ${
                              isWinner
                                ? 'bg-gradient-to-r from-cyan-400 to-emerald-400'
                                : 'bg-slate-600'
                            }`}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </motion.div>
            );
          })}
        </div>
      )}
    </div>
  );
};
