import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  Command,
  GitBranch,
  Scale,
  Search,
  ShieldCheck,
  Wrench,
} from 'lucide-react';
import { NavTab, useNexusStore } from '@/store/useNexusStore';

const COMMANDS: Array<{ id: NavTab; label: string; hint: string; icon: React.ReactNode }> = [
  { id: 'mission', label: 'Mission Control', hint: 'Live telemetry & overview', icon: <Activity className="w-4 h-4 text-cyan-400" /> },
  { id: 'workflows', label: 'Workflow Studio & Live DAG', hint: 'Plan, launch, and replay runs', icon: <GitBranch className="w-4 h-4 text-violet-400" /> },
  { id: 'tools', label: 'Dynamic Tool Registry', hint: 'Health rings, circuit breakers & search', icon: <Wrench className="w-4 h-4 text-emerald-400" /> },
  { id: 'routing', label: 'Capability Routing Inspector', hint: 'Score breakdowns & fallbacks', icon: <Scale className="w-4 h-4 text-amber-400" /> },
  { id: 'governance', label: 'Approvals, Conflicts & Policies', hint: 'HITL inbox & lock resolution', icon: <ShieldCheck className="w-4 h-4 text-rose-400" /> },
  { id: 'audit', label: 'Audit Chain & Metrics', hint: 'SHA-256 verification & costs', icon: <Search className="w-4 h-4 text-cyan-300" /> },
];

export const CommandPalette: React.FC = () => {
  const { commandPaletteOpen, setCommandPaletteOpen, setActiveTab } = useNexusStore();
  const [query, setQuery] = useState('');

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
      } else if (e.key === 'Escape' && commandPaletteOpen) {
        setCommandPaletteOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [commandPaletteOpen, setCommandPaletteOpen]);

  const filtered = COMMANDS.filter(
    (c) =>
      c.label.toLowerCase().includes(query.toLowerCase()) ||
      c.hint.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <AnimatePresence>
      {commandPaletteOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-start justify-center pt-28 px-4"
          onClick={() => setCommandPaletteOpen(false)}
        >
          <motion.div
            initial={{ opacity: 0, y: -16, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -12, scale: 0.96 }}
            transition={{ duration: 0.2 }}
            className="w-full max-w-lg nexus-glass rounded-2xl border border-cyan-400/30 overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-800">
              <Command className="w-4 h-4 text-cyan-400" />
              <input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Jump to screen or action..."
                className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none"
              />
              <span className="text-[10px] font-mono text-slate-500 border border-slate-700 px-1.5 py-0.5 rounded">
                ESC
              </span>
            </div>
            <div className="p-2 max-h-80 overflow-y-auto space-y-1">
              {filtered.map((cmd) => (
                <button
                  key={cmd.id}
                  onClick={() => {
                    setActiveTab(cmd.id);
                    setCommandPaletteOpen(false);
                    setQuery('');
                  }}
                  className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl hover:bg-cyan-500/10 text-left transition-colors"
                >
                  <div className="flex items-center gap-3">
                    {cmd.icon}
                    <div>
                      <div className="text-sm font-medium text-slate-100">{cmd.label}</div>
                      <div className="text-xs text-slate-400">{cmd.hint}</div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono text-cyan-400">OPEN</span>
                </button>
              ))}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
