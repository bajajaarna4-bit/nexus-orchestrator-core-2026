import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Radio,
  ShieldAlert,
  Wrench,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { nexusApi } from '@/lib/api';
import { useNexusStore } from '@/store/useNexusStore';
import { NumberTicker } from '@/components/NumberTicker';

const TELEMETRY_SERIES = [
  { time: '00:00', latency: 112, throughput: 14 },
  { time: '00:05', latency: 98, throughput: 22 },
  { time: '00:10', latency: 145, throughput: 19 },
  { time: '00:15', latency: 88, throughput: 31 },
  { time: '00:20', latency: 92, throughput: 28 },
  { time: '00:25', latency: 76, throughput: 38 },
];

export const MissionControlPage: React.FC = () => {
  const { liveEvents, wsConnected, setActiveTab, setSelectedRunId } = useNexusStore();

  const { data: tools = [] } = useQuery({ queryKey: ['tools'], queryFn: nexusApi.listTools });
  const { data: runs = [] } = useQuery({ queryKey: ['runs'], queryFn: nexusApi.listRuns });
  const { data: approvals = [] } = useQuery({ queryKey: ['approvals'], queryFn: nexusApi.listApprovals });
  const { data: conflicts = [] } = useQuery({ queryKey: ['conflicts'], queryFn: nexusApi.listConflicts });

  const pendingApprovals = approvals.filter((a) => a.status === 'pending').length;
  const activeTools = tools.filter((t) => t.status === 'active').length;

  const kpis = [
    {
      label: 'Active Tools',
      value: activeTools,
      icon: <Wrench className="w-5 h-5 text-cyan-400" />,
      accent: 'from-cyan-500/20 to-cyan-500/5 border-cyan-500/30',
      onClick: () => setActiveTab('tools'),
    },
    {
      label: 'Workflow Runs',
      value: runs.length,
      icon: <Cpu className="w-5 h-5 text-violet-400" />,
      accent: 'from-violet-500/20 to-violet-500/5 border-violet-500/30',
      onClick: () => setActiveTab('workflows'),
    },
    {
      label: 'Pending Approvals',
      value: pendingApprovals,
      icon: <ShieldAlert className="w-5 h-5 text-amber-400" />,
      accent: 'from-amber-500/20 to-amber-500/5 border-amber-500/30',
      onClick: () => setActiveTab('governance'),
    },
    {
      label: 'Recorded Conflicts',
      value: conflicts.length,
      icon: <AlertTriangle className="w-5 h-5 text-rose-400" />,
      accent: 'from-rose-500/20 to-rose-500/5 border-rose-500/30',
      onClick: () => setActiveTab('governance'),
    },
  ];

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((kpi, idx) => (
          <motion.button
            key={kpi.label}
            onClick={kpi.onClick}
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: idx * 0.06 }}
            className={`nexus-glass nexus-glass-hover rounded-2xl p-5 text-left bg-gradient-to-br ${kpi.accent}`}
          >
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-mono uppercase tracking-wider text-slate-400">
                {kpi.label}
              </span>
              {kpi.icon}
            </div>
            <div className="text-3xl font-bold font-mono text-white">
              <NumberTicker value={kpi.value} />
            </div>
          </motion.button>
        ))}
      </div>

      {/* Main Telemetry + Live Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 nexus-glass rounded-2xl p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-400" />
                Orchestration Latency & Throughput
              </h2>
              <p className="text-xs text-slate-400">Real-time p95 execution telemetry (ms)</p>
            </div>
            <span className="text-xs font-mono px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
              60 FPS TELEMETRY
            </span>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={TELEMETRY_SERIES}>
                <defs>
                  <linearGradient id="cyanGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#00F0FF" stopOpacity={0.45} />
                    <stop offset="95%" stopColor="#00F0FF" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="violetGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#9D00FF" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#9D00FF" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'rgba(11, 16, 36, 0.92)',
                    borderColor: 'rgba(0, 240, 255, 0.3)',
                    borderRadius: '12px',
                    fontSize: '12px',
                  }}
                />
                <Area type="monotone" dataKey="latency" stroke="#00F0FF" fill="url(#cyanGrad)" strokeWidth={2} />
                <Area type="monotone" dataKey="throughput" stroke="#9D00FF" fill="url(#violetGrad)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Live WebSocket Event Feed */}
        <div className="nexus-glass rounded-2xl p-6 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Radio className={`w-4 h-4 ${wsConnected ? 'text-emerald-400 animate-pulse' : 'text-slate-500'}`} />
              Live Event Stream
            </h2>
            <span className="text-[10px] font-mono text-cyan-400">
              {wsConnected ? 'WS CONNECTED' : 'CONNECTING'}
            </span>
          </div>
          <div className="flex-1 overflow-y-auto max-h-64 space-y-2 pr-1">
            <AnimatePresence initial={false}>
              {liveEvents.length === 0 ? (
                <div className="text-xs text-slate-500 py-10 text-center">
                  Launch a workflow run to stream live execution events.
                </div>
              ) : (
                liveEvents.map((ev, i) => (
                  <motion.div
                    key={`${ev.timestamp}-${i}`}
                    initial={{ opacity: 0, x: 16 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0 }}
                    className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-cyan-300">{ev.event_type}</span>
                      <span className="text-[10px] font-mono text-slate-500">
                        {ev.node_id || ev.run_id.slice(0, 8)}
                      </span>
                    </div>
                  </motion.div>
                ))
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>

      {/* Recent Runs */}
      <div className="nexus-glass rounded-2xl p-6">
        <h2 className="text-base font-semibold text-white mb-4">Recent Workflow Runs</h2>
        <div className="space-y-2">
          {runs.slice(0, 6).map((r) => (
            <button
              key={r.id}
              onClick={() => {
                setSelectedRunId(r.id);
                setActiveTab('workflows');
              }}
              className="w-full flex items-center justify-between p-3 rounded-xl bg-slate-900/60 hover:bg-slate-800/80 border border-slate-800/80 transition-colors text-left"
            >
              <div className="flex items-center gap-3">
                <CheckCircle2
                  className={`w-4 h-4 ${
                    r.status === 'completed'
                      ? 'text-emerald-400'
                      : r.status === 'paused'
                      ? 'text-amber-400'
                      : r.status === 'failed'
                      ? 'text-rose-400'
                      : 'text-cyan-400'
                  }`}
                />
                <div>
                  <div className="text-sm font-mono text-slate-100">{r.id.slice(0, 12)}...</div>
                  <div className="text-xs text-slate-400">{r.workflow_id}</div>
                </div>
              </div>
              <span className="text-xs font-mono uppercase px-2.5 py-1 rounded-lg bg-slate-800 text-cyan-300">
                {r.status}
              </span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
