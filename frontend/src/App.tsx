import React, { useEffect } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  Command,
  Cpu,
  FileCheck2,
  GitBranch,
  LogOut,
  Scale,
  ShieldCheck,
  Wrench,
} from 'lucide-react';
import { NavTab, useNexusStore } from '@/store/useNexusStore';
import { StarfieldBackground } from '@/components/StarfieldBackground';
import { CommandPalette } from '@/components/CommandPalette';
import { LoginScreen } from '@/features/LoginScreen';
import { MissionControlPage } from '@/features/MissionControlPage';
import { WorkflowStudioPage } from '@/features/WorkflowStudioPage';
import { ToolRegistryPage } from '@/features/ToolRegistryPage';
import { RoutingInspectorPage } from '@/features/RoutingInspectorPage';
import { GovernancePage } from '@/features/GovernancePage';
import { AuditMetricsPage } from '@/features/AuditMetricsPage';

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ReactNode }> = [
  { id: 'mission', label: 'Mission Control', icon: <Activity className="w-4 h-4" /> },
  { id: 'workflows', label: 'Workflow Studio', icon: <GitBranch className="w-4 h-4" /> },
  { id: 'tools', label: 'Tool Registry', icon: <Wrench className="w-4 h-4" /> },
  { id: 'routing', label: 'Routing Inspector', icon: <Scale className="w-4 h-4" /> },
  { id: 'governance', label: 'Governance', icon: <ShieldCheck className="w-4 h-4" /> },
  { id: 'audit', label: 'Audit & Metrics', icon: <FileCheck2 className="w-4 h-4" /> },
];

export function App() {
  const {
    accessToken,
    user,
    activeTab,
    setActiveTab,
    setCommandPaletteOpen,
    pushLiveEvent,
    setWsConnected,
    logout,
  } = useNexusStore();

  useEffect(() => {
    if (!accessToken) return;
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/api/v1/ws`;
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = (msg) => {
        try {
          const parsed = JSON.parse(msg.data);
          pushLiveEvent(parsed);
        } catch {
          // ignore malformed event
        }
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      if (ws) ws.close();
    };
  }, [accessToken, pushLiveEvent, setWsConnected]);

  if (!accessToken) {
    return (
      <>
        <StarfieldBackground />
        <LoginScreen />
      </>
    );
  }

  return (
    <div className="min-h-screen flex flex-col nexus-grid-bg text-slate-100">
      <StarfieldBackground />
      <CommandPalette />

      {/* Top Glass Header */}
      <header className="sticky top-0 z-30 nexus-glass border-b border-cyan-500/20 px-6 py-3 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-400 to-violet-600 flex items-center justify-center shadow-[0_0_18px_rgba(0,240,255,0.4)]">
            <Cpu className="w-5 h-5 text-slate-950" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-white">NEXUS Orchestrator</div>
            <div className="text-[10px] font-mono text-cyan-400">MULTI-TOOL COMMAND COCKPIT</div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="hidden lg:flex items-center gap-1" aria-label="Main Navigation">
          {NAV_ITEMS.map((item) => {
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`relative px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-2 transition-colors focus:outline-none focus:ring-2 focus:ring-cyan-400/60 ${
                  isActive ? 'text-cyan-300' : 'text-slate-400 hover:text-slate-100'
                }`}
              >
                {isActive && (
                  <motion.div
                    layoutId="active-nav-pill"
                    className="absolute inset-0 rounded-xl bg-cyan-500/15 border border-cyan-400/35"
                    transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                  />
                )}
                <span className="relative z-10 flex items-center gap-2">
                  {item.icon}
                  {item.label}
                </span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-3">
          <button
            onClick={() => setCommandPaletteOpen(true)}
            className="px-3 py-1.5 rounded-xl bg-slate-900/80 border border-slate-700/80 text-xs font-mono text-slate-300 hover:border-cyan-400/50 flex items-center gap-2"
            aria-label="Open Command Palette"
          >
            <Command className="w-3.5 h-3.5 text-cyan-400" />
            <span>⌘K</span>
          </button>

          <div className="hidden sm:block text-right">
            <div className="text-xs font-medium text-white">{user?.full_name || user?.email}</div>
            <div className="text-[10px] font-mono text-cyan-400">
              {user?.roles.map((r) => r.name).join(', ') || 'operator'}
            </div>
          </div>

          <button
            onClick={logout}
            className="p-2 rounded-xl bg-slate-900/80 border border-slate-700/80 text-slate-400 hover:text-rose-300 hover:border-rose-500/40 transition-colors"
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Mobile Nav */}
      <div className="lg:hidden flex overflow-x-auto gap-1 px-4 py-2 border-b border-slate-800/70 bg-slate-950/60">
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            onClick={() => setActiveTab(item.id)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap flex items-center gap-1.5 ${
              activeTab === item.id
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                : 'text-slate-400'
            }`}
          >
            {item.icon}
            {item.label}
          </button>
        ))}
      </div>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-6">
        <AnimatePresence mode="wait">
          <motion.div
            key={activeTab}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.2 }}
          >
            {activeTab === 'mission' && <MissionControlPage />}
            {activeTab === 'workflows' && <WorkflowStudioPage />}
            {activeTab === 'tools' && <ToolRegistryPage />}
            {activeTab === 'routing' && <RoutingInspectorPage />}
            {activeTab === 'governance' && <GovernancePage />}
            {activeTab === 'audit' && <AuditMetricsPage />}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  );
}

export default App;
