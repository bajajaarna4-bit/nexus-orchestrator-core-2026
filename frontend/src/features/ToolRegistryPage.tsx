import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { Search, Shield, Wrench } from 'lucide-react';
import { nexusApi } from '@/lib/api';
import { HealthRing } from '@/components/HealthRing';

export const ToolRegistryPage: React.FC = () => {
  const [searchQuery, setSearchQuery] = useState('');
  const { data: tools = [] } = useQuery({
    queryKey: ['tools'],
    queryFn: nexusApi.listTools,
  });
  const { data: healthReports = [] } = useQuery({
    queryKey: ['tools-health'],
    queryFn: nexusApi.getToolsHealth,
    refetchInterval: 4000,
  });

  const healthByTool = new Map(healthReports.map((h) => [h.tool_id, h]));

  const filteredTools = tools.filter(
    (t) =>
      t.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      t.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      t.description.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="nexus-glass rounded-2xl p-4 flex items-center gap-3">
        <Search className="w-4 h-4 text-cyan-400" />
        <input
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Filter tools by name, capability, or description..."
          className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
        />
        <span className="text-xs font-mono text-slate-400 shrink-0">
          {filteredTools.length} TOOLS
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filteredTools.map((tool, idx) => {
          const report = healthByTool.get(tool.id);
          const cbState = report?.circuit_breaker_state || 'closed';
          const rate = report?.success_rate_ema ?? tool.success_rate;
          const caps = tool.versions.flatMap((v) => v.capabilities.map((c) => c.name));
          const uniqueCaps = Array.from(new Set(caps));

          return (
            <motion.div
              key={tool.id}
              layout
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.03 }}
              className="nexus-glass nexus-glass-hover rounded-2xl p-5 flex flex-col justify-between gap-4"
            >
              <div>
                <div className="flex items-start justify-between gap-3 mb-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <Wrench className="w-4 h-4 text-cyan-400 shrink-0" />
                      <h3 className="text-sm font-bold text-white">{tool.name}</h3>
                    </div>
                    <p className="text-[11px] font-mono text-slate-400 mt-0.5">{tool.id}</p>
                  </div>
                  <HealthRing rate={rate} state={cbState} />
                </div>

                <p className="text-xs text-slate-300 leading-relaxed mb-3">{tool.description}</p>

                <div className="flex flex-wrap gap-1.5">
                  {uniqueCaps.map((cap) => (
                    <motion.span
                      layout
                      key={cap}
                      className="text-[10px] font-mono px-2 py-0.5 rounded-md bg-cyan-500/15 text-cyan-300 border border-cyan-500/25"
                    >
                      {cap}
                    </motion.span>
                  ))}
                </div>
              </div>

              <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between text-[11px] font-mono">
                <span className="flex items-center gap-1 text-slate-400">
                  <Shield className="w-3.5 h-3.5 text-violet-400" />
                  {tool.risk_level.toUpperCase()}
                </span>
                <span className="text-slate-400">p95: {tool.latency_p95}ms</span>
                <span
                  className={`px-2 py-0.5 rounded uppercase ${
                    cbState === 'closed'
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : cbState === 'open'
                      ? 'bg-rose-500/20 text-rose-300'
                      : 'bg-amber-500/20 text-amber-300'
                  }`}
                >
                  CB: {cbState}
                </span>
              </div>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
};
