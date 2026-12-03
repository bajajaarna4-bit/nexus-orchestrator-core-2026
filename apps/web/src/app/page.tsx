"use client";

import React, { useState, useEffect, useRef } from "react";
import { motion, useScroll, useSpring, AnimatePresence } from "framer-motion";
import NeuralConstellation from "@/components/NeuralConstellation";
import {
  Terminal,
  ShieldCheck,
  Cpu,
  Play,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Layers,
  ShieldAlert,
  Activity,
  Lock,
  Server,
  Sparkles,
  ChevronDown,
  Compass,
  Radio,
  Shield,
  Workflow,
  ArrowUpRight,
} from "lucide-react";

interface TaskItem {
  id: string;
  title: string;
  status: "pending" | "running" | "waiting_approval" | "completed";
  risk_level: string;
  output?: string;
  role: string;
}

interface PendingApproval {
  id: string;
  task_id: string;
  command: string;
  risk_level: string;
  reason: string;
}

const NAV_ITEMS = [
  { id: "hero", label: "Overview" },
  { id: "control", label: "Command" },
  { id: "dag", label: "Pipeline" },
  { id: "agents", label: "Squad" },
  { id: "telemetry", label: "Telemetry" },
];

const SQUAD_AGENTS = [
  { name: "Lead Planner", role: "Planner", tag: "DAG Engine", icon: Compass, color: "text-nexusCyan" },
  { name: "Senior Coder", role: "Coder", tag: "TypeScript / Py", icon: Terminal, color: "text-blue-400" },
  { name: "DevOps Architect", role: "DevOps", tag: "Docker / CI", icon: Server, color: "text-nexusViolet" },
  { name: "Verifier", role: "QA", tag: "Zero-Trust", icon: ShieldCheck, color: "text-emerald-400" },
  { name: "Researcher", role: "Audit", tag: "Sandbox", icon: Shield, color: "text-pink-400" },
  { name: "Analyst", role: "Metrics", tag: "Telemetry", icon: Activity, color: "text-amber-400" },
];

const API_BASE = "http://localhost:8088";
const WS_BASE = "ws://localhost:8088";

export default function MissionControl() {
  const [prompt, setPrompt] = useState("Set up a full-stack project with CI and deploy a landing page");
  const [isRunning, setIsRunning] = useState(false);
  const [currentStep, setCurrentStep] = useState("System Armed");
  const [tokensUsed, setTokensUsed] = useState(1420);
  const [costUsd, setCostUsd] = useState(0.00284);
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [killSwitchActive, setKillSwitchActive] = useState(false);
  const [activeNav, setActiveNav] = useState("hero");

  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 120, damping: 24, restDelta: 0.001 });

  const [tasks, setTasks] = useState<TaskItem[]>([
    { id: "1", title: "Inspect Environment & Sandbox", status: "completed", risk_level: "READ_ONLY", role: "Researcher", output: "Workspace Verified" },
    { id: "2", title: "Scaffold Core Architecture", status: "completed", risk_level: "REVERSIBLE", role: "Coder", output: "Modules Ready" },
    { id: "3", title: "Configure Docker & CI Pipeline", status: "completed", risk_level: "REVERSIBLE", role: "DevOps", output: "Pipeline Armed" },
    { id: "4", title: "Install Global Build Toolchain", status: "waiting_approval", risk_level: "DESTRUCTIVE", role: "DevOps" },
    { id: "5", title: "End-to-End Goal Verification", status: "pending", risk_level: "READ_ONLY", role: "Verifier" },
  ]);

  const [terminalLogs, setTerminalLogs] = useState<string[]>([
    "[SYSTEM] bezubanloll Orchestration Grid v1.0.0 online",
    "[SECURITY] Zero-Trust Policy Engine & Path Jail active",
    "[SQUAD] 6 Specialist Agents standing by",
    "[GATE] Task 04 flagged DESTRUCTIVE -> awaiting approval",
  ]);

  const wsRef = useRef<WebSocket | null>(null);

  const addLog = (msg: string) => {
    setTerminalLogs((prev) => [...prev.slice(-25), `[${new Date().toLocaleTimeString()}] ${msg}`]);
  };

  useEffect(() => {
    const handleScroll = () => {
      for (const item of [...NAV_ITEMS].reverse()) {
        const el = document.getElementById(item.id);
        if (el) {
          const rect = el.getBoundingClientRect();
          if (rect.top <= 220) {
            setActiveNav(item.id);
            break;
          }
        }
      }
    };
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    if (!activeRunId) return;
    const ws = new WebSocket(`${WS_BASE}/api/v1/ws/${activeRunId}`);
    wsRef.current = ws;

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "run_status") {
          setCurrentStep(msg.message || msg.status);
          addLog(`[ORCHESTRATOR] ${msg.message || msg.status}`);
          if (msg.total_tokens) setTokensUsed(msg.total_tokens);
          if (msg.total_cost) setCostUsd(msg.total_cost);
          if (msg.status === "completed") {
            setIsRunning(false);
            addLog("✓ Goal verified and completed");
          }
        } else if (msg.type === "dag_ready") {
          setTasks(
            msg.tasks.map((t: any) => ({
              id: t.id,
              title: t.title,
              status: t.status,
              risk_level: t.risk_level,
              role: "Specialist",
            }))
          );
          addLog(`[PLANNER] ${msg.tasks.length}-stage DAG generated`);
        } else if (msg.type === "task_updated") {
          setTasks((prev) =>
            prev.map((t) => (t.id === msg.task_id ? { ...t, status: msg.status, output: msg.output } : t))
          );
        } else if (msg.type === "approval_required") {
          setPendingApproval({
            id: msg.approval_id,
            task_id: msg.task_id,
            command: msg.command,
            risk_level: msg.risk_level,
            reason: msg.reason,
          });
          setCurrentStep("Approval Required");
          addLog(`[ALERT] ${msg.risk_level} action paused for human approval`);
        }
      } catch {
        // ignore
      }
    };

    return () => ws.close();
  }, [activeRunId]);

  const runSimulatedChoreography = () => {
    setTasks([
      { id: "t1", title: "Inspect Environment & Sandbox", status: "running", risk_level: "READ_ONLY", role: "Researcher" },
      { id: "t2", title: "Scaffold Core Architecture", status: "pending", risk_level: "REVERSIBLE", role: "Coder" },
      { id: "t3", title: "Configure Docker & CI Pipeline", status: "pending", risk_level: "REVERSIBLE", role: "DevOps" },
      { id: "t4", title: "Install Global Build Toolchain", status: "pending", risk_level: "DESTRUCTIVE", role: "DevOps" },
      { id: "t5", title: "End-to-End Goal Verification", status: "pending", risk_level: "READ_ONLY", role: "Verifier" },
    ]);

    setTimeout(() => {
      setTasks((prev) =>
        prev.map((t, i) => (i === 0 ? { ...t, status: "completed", output: "Safe" } : i === 1 ? { ...t, status: "running" } : t))
      );
      addLog("Coder Agent scaffolding modules...");
      setTokensUsed((p) => p + 360);
      setCostUsd((p) => p + 0.00072);
    }, 1100);

    setTimeout(() => {
      setTasks((prev) =>
        prev.map((t, i) => (i === 1 ? { ...t, status: "completed", output: "Built" } : i === 2 ? { ...t, status: "running" } : t))
      );
      addLog("DevOps Agent configuring containers...");
      setTokensUsed((p) => p + 410);
      setCostUsd((p) => p + 0.00082);
    }, 2300);

    setTimeout(() => {
      setTasks((prev) =>
        prev.map((t, i) => (i === 2 ? { ...t, status: "completed", output: "Ready" } : i === 3 ? { ...t, status: "waiting_approval" } : t))
      );
      setPendingApproval({
        id: "appr-01",
        task_id: "t4",
        command: "nexus-daemon --exec 'npm install -g @bezubanloll/toolchain'",
        risk_level: "DESTRUCTIVE",
        reason: "Global system modification requires explicit authorization.",
      });
      setCurrentStep("Approval Required");
      addLog("[ALERT] Task 04 paused at Zero-Trust Gate");
    }, 3600);
  };

  const handleStart = async () => {
    if (killSwitchActive) {
      addLog("[CRITICAL] Kill switch is engaged — unlock to run");
      return;
    }
    setIsRunning(true);
    setPendingApproval(null);
    setCurrentStep("Orchestrating...");
    addLog(`Goal dispatched: "${prompt}"`);

    try {
      const res = await fetch(`${API_BASE}/api/v1/runs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, mode: "autonomous" }),
      });
      if (!res.ok) throw new Error("API error");
      const data = await res.json();
      setActiveRunId(data.id);
    } catch {
      runSimulatedChoreography();
    }
  };

  const handleApprove = async () => {
    if (!pendingApproval) return;
    const approvedId = pendingApproval.id;
    addLog(`Authorized: ${pendingApproval.command}`);
    setPendingApproval(null);

    try {
      await fetch(`${API_BASE}/api/v1/approvals/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approval_id: approvedId, approved: true }),
      });
    } catch {
      // offline fallback
    }

    setTasks((prev) => prev.map((t) => (t.risk_level === "DESTRUCTIVE" ? { ...t, status: "running" } : t)));

    setTimeout(() => {
      setTasks((prev) =>
        prev.map((t, i) =>
          t.risk_level === "DESTRUCTIVE" ? { ...t, status: "completed", output: "Authorized" } : i === 4 ? { ...t, status: "running" } : t
        )
      );
      setCurrentStep("Verifying...");
      addLog("Verifier Agent validating outputs...");
      setTokensUsed((p) => p + 340);
      setCostUsd((p) => p + 0.00068);
    }, 1200);

    setTimeout(() => {
      setTasks((prev) => prev.map((t, i) => (i === 4 ? { ...t, status: "completed", output: "Passed" } : t)));
      setCurrentStep("Completed");
      setIsRunning(false);
      addLog("✓ All 5 checkpoints verified");
      setTokensUsed((p) => p + 220);
      setCostUsd((p) => p + 0.00044);
    }, 2500);
  };

  const toggleKillSwitch = () => {
    const next = !killSwitchActive;
    setKillSwitchActive(next);
    if (next) {
      setIsRunning(false);
      setCurrentStep("Halted (Kill Switch)");
      addLog("[CRITICAL] Global Kill Switch engaged");
    } else {
      setCurrentStep("System Armed");
      addLog("[SYSTEM] Kill Switch disengaged");
    }
  };

  return (
    <div className="min-h-screen bg-[#05070e] bg-grid-pattern text-slate-100 flex flex-col font-sans relative">
      {/* Scroll Progress Bar */}
      <motion.div
        className="fixed top-0 left-0 right-0 h-[2px] bg-gradient-to-r from-nexusCyan via-nexusElectric to-nexusViolet origin-left z-[60]"
        style={{ scaleX }}
      />

      {/* Continuous 3D WebGL Neural Constellation */}
      <div className="fixed inset-0 pointer-events-none z-0">
        <NeuralConstellation />
      </div>

      {/* Continuous Ambient Breathing Glow Orbs */}
      <motion.div
        animate={{ scale: [1, 1.15, 1], opacity: [0.16, 0.28, 0.16] }}
        transition={{ duration: 8, repeat: Infinity, ease: "easeInOut" }}
        className="fixed -top-40 -left-40 w-[520px] h-[520px] rounded-full bg-nexusCyan/20 blur-[140px] pointer-events-none z-0"
      />
      <motion.div
        animate={{ scale: [1, 1.2, 1], opacity: [0.14, 0.24, 0.14] }}
        transition={{ duration: 10, repeat: Infinity, ease: "easeInOut", delay: 1.5 }}
        className="fixed -bottom-40 -right-40 w-[560px] h-[560px] rounded-full bg-nexusViolet/20 blur-[150px] pointer-events-none z-0"
      />

      {/* Sticky Glass Navbar */}
      <header className="sticky top-0 z-50 backdrop-blur-xl bg-[#05070e]/75 border-b border-white/10">
        <div className="max-w-6xl mx-auto px-6 py-3.5 flex items-center justify-between">
          <a href="#hero" className="flex items-center gap-3 group">
            <motion.div
              whileHover={{ rotate: 180 }}
              transition={{ duration: 0.5 }}
              className="w-9 h-9 rounded-xl bg-gradient-to-tr from-nexusCyan via-nexusElectric to-nexusViolet flex items-center justify-center glow-cyan"
            >
              <Sparkles className="w-4 h-4 text-black" />
            </motion.div>
            <span className="text-lg font-extrabold tracking-wider bg-gradient-to-r from-white to-cyan-300 bg-clip-text text-transparent">
              bezubanloll
            </span>
          </a>

          {/* Smooth Scroll Nav Pills */}
          <nav className="hidden md:flex items-center gap-1 p-1 rounded-full bg-white/5 border border-white/10">
            {NAV_ITEMS.map((item) => (
              <a
                key={item.id}
                href={`#${item.id}`}
                onClick={() => setActiveNav(item.id)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-medium transition-all ${
                  activeNav === item.id
                    ? "bg-nexusCyan/20 text-nexusCyan shadow-sm"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {item.label}
              </a>
            ))}
          </nav>

          {/* Compact Telemetry + Kill Switch */}
          <div className="flex items-center gap-3 font-mono text-xs">
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-surface/90 border border-white/10">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              <span className="text-nexusCyan font-semibold">{tokensUsed.toLocaleString()}</span>
              <span className="text-slate-600">·</span>
              <span className="text-emerald-400">${costUsd.toFixed(4)}</span>
            </div>

            <button
              onClick={toggleKillSwitch}
              className={`px-3 py-1.5 rounded-full flex items-center gap-1.5 transition border ${
                killSwitchActive
                  ? "bg-red-500 text-white border-red-400 animate-pulse"
                  : "bg-white/5 text-slate-300 border-white/10 hover:border-red-500/50 hover:text-red-400"
              }`}
            >
              <Lock className="w-3 h-3" />
              <span>{killSwitchActive ? "HALTED" : "SAFE"}</span>
            </button>
          </div>
        </div>
      </header>

      {/* SECTION 0: Minimal Cinematic Hero */}
      <section id="hero" className="relative z-10 min-h-[82vh] flex flex-col items-center justify-center text-center px-6 max-w-4xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7 }}
          className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-nexusCyan text-xs font-mono mb-8"
        >
          <Radio className="w-3.5 h-3.5 animate-pulse" />
          AUTONOMOUS MULTI-AGENT ENGINE
        </motion.div>

        <motion.h1
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.1 }}
          className="text-5xl sm:text-7xl font-extrabold tracking-tight leading-[1.08] mb-6"
        >
          One Prompt.{" "}
          <span className="bg-gradient-to-r from-nexusCyan via-blue-400 to-nexusViolet bg-clip-text text-transparent">
            Autonomous Squad.
          </span>
        </motion.h1>

        <motion.p
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.2 }}
          className="text-base sm:text-lg text-slate-400 max-w-xl mb-10 font-light"
        >
          Plan, execute, and verify complex workflows with zero-trust human-in-the-loop safety.
        </motion.p>

        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.3 }}
          className="flex flex-wrap items-center justify-center gap-4"
        >
          <motion.a
            whileHover={{ scale: 1.04 }}
            whileTap={{ scale: 0.97 }}
            href="#control"
            className="px-7 py-3.5 rounded-full bg-gradient-to-r from-nexusCyan to-nexusElectric text-black font-bold text-sm glow-cyan flex items-center gap-2"
          >
            <Play className="w-4 h-4 fill-black" /> Launch Mission
          </motion.a>
          <motion.a
            whileHover={{ scale: 1.04 }}
            whileTap={{ scale: 0.97 }}
            href="#dag"
            className="px-7 py-3.5 rounded-full glass-panel text-slate-200 font-medium text-sm flex items-center gap-2 hover:border-nexusCyan/40 transition"
          >
            <Workflow className="w-4 h-4 text-nexusViolet" /> Live Pipeline
          </motion.a>
        </motion.div>

        <motion.a
          href="#control"
          animate={{ y: [0, 8, 0] }}
          transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
          className="mt-16 text-slate-500 hover:text-nexusCyan transition"
        >
          <ChevronDown className="w-6 h-6" />
        </motion.a>
      </section>

      {/* SECTION 1: Command Bar */}
      <section id="control" className="relative z-10 py-20 px-6 max-w-5xl mx-auto w-full scroll-mt-20">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.3 }}
          transition={{ duration: 0.6 }}
          className="glass-panel rounded-3xl p-6 sm:p-8 border border-cyan-500/25 glow-cyan"
        >
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2.5 text-xs font-mono text-slate-300 uppercase tracking-widest">
              <Cpu className="w-4 h-4 text-nexusCyan animate-pulse" />
              Command Bar
            </div>
            <span className="text-xs px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-nexusCyan font-mono">
              {currentStep}
            </span>
          </div>

          <div className="relative">
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              rows={2}
              disabled={isRunning}
              className="w-full bg-[#070a14]/90 rounded-2xl p-5 text-sm sm:text-base text-slate-100 placeholder-slate-500 border border-white/10 focus:border-nexusCyan focus:outline-none transition resize-none pr-36"
              placeholder="Describe your goal..."
            />
            <motion.button
              whileHover={{ scale: 1.03 }}
              whileTap={{ scale: 0.96 }}
              onClick={handleStart}
              disabled={isRunning}
              className="absolute right-3.5 bottom-3.5 px-5 py-2.5 rounded-xl bg-gradient-to-r from-nexusCyan to-nexusElectric text-black font-bold text-sm flex items-center gap-2 shadow-lg disabled:opacity-50"
            >
              {isRunning ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4 fill-black" />}
              Run
            </motion.button>
          </div>
        </motion.div>
      </section>

      {/* SECTION 2: Animated Task DAG Pipeline */}
      <section id="dag" className="relative z-10 py-20 px-6 max-w-5xl mx-auto w-full scroll-mt-20">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.2 }}
          transition={{ duration: 0.6 }}
          className="flex items-center justify-between mb-8"
        >
          <h2 className="text-2xl font-bold tracking-tight flex items-center gap-2.5">
            <Workflow className="w-6 h-6 text-nexusViolet" /> Execution Pipeline
          </h2>
          <span className="text-xs font-mono text-slate-400 px-3 py-1 rounded-full bg-white/5 border border-white/10">
            {tasks.filter((t) => t.status === "completed").length}/{tasks.length} Complete
          </span>
        </motion.div>

        <div className="flex flex-col gap-3">
          {tasks.map((task, idx) => (
            <motion.div
              key={task.id}
              initial={{ opacity: 0, x: -20 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.4, delay: idx * 0.08 }}
              whileHover={{ x: 4 }}
              className={`p-4 sm:p-5 rounded-2xl border transition-all flex items-center justify-between backdrop-blur-md ${
                task.status === "completed"
                  ? "bg-surface/60 border-emerald-500/30"
                  : task.status === "running"
                  ? "bg-cyan-500/10 border-nexusCyan/70 glow-cyan"
                  : task.status === "waiting_approval"
                  ? "bg-amber-500/10 border-amber-500/70"
                  : "bg-surface/35 border-white/10 opacity-75"
              }`}
            >
              <div className="flex items-center gap-4">
                <div className="w-8 h-8 rounded-full bg-white/5 border border-white/10 flex items-center justify-center font-mono text-xs text-slate-400">
                  0{idx + 1}
                </div>
                <div>
                  <div className="text-sm sm:text-base font-semibold text-white">{task.title}</div>
                  <div className="flex items-center gap-2.5 mt-1 text-xs font-mono">
                    <span className="text-nexusViolet">{task.role}</span>
                    <span className="text-slate-600">·</span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] ${
                        task.risk_level === "READ_ONLY"
                          ? "bg-white/10 text-slate-300"
                          : task.risk_level === "REVERSIBLE"
                          ? "bg-blue-500/20 text-blue-300"
                          : "bg-amber-500/20 text-amber-300"
                      }`}
                    >
                      {task.risk_level}
                    </span>
                    {task.output && <span className="text-emerald-400">· {task.output}</span>}
                  </div>
                </div>
              </div>

              <div>
                {task.status === "completed" && <CheckCircle2 className="w-5 h-5 text-emerald-400" />}
                {task.status === "running" && <RefreshCw className="w-5 h-5 text-nexusCyan animate-spin" />}
                {task.status === "waiting_approval" && (
                  <motion.div animate={{ scale: [1, 1.2, 1] }} transition={{ duration: 1.2, repeat: Infinity }}>
                    <AlertTriangle className="w-5 h-5 text-amber-400" />
                  </motion.div>
                )}
                {task.status === "pending" && <span className="text-[11px] font-mono text-slate-500">WAIT</span>}
              </div>
            </motion.div>
          ))}
        </div>

        {/* Approval Drawer */}
        <AnimatePresence>
          {pendingApproval && (
            <motion.div
              initial={{ opacity: 0, y: 20, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -10, scale: 0.98 }}
              className="mt-6 glass-panel rounded-2xl p-6 border-2 border-amber-500/60 bg-amber-500/10"
            >
              <div className="flex items-center gap-2 text-amber-400 text-xs font-mono font-bold mb-2">
                <ShieldAlert className="w-4 h-4 animate-bounce" /> HUMAN APPROVAL REQUIRED
              </div>
              <p className="text-xs text-slate-300 mb-3">{pendingApproval.reason}</p>
              <div className="p-3 bg-black/70 rounded-xl font-mono text-xs text-amber-300 mb-4 border border-amber-500/30 break-all">
                {pendingApproval.command}
              </div>
              <div className="flex gap-3">
                <motion.button
                  whileHover={{ scale: 1.02 }}
                  whileTap={{ scale: 0.97 }}
                  onClick={handleApprove}
                  className="py-2.5 px-5 rounded-xl bg-amber-500 text-black font-bold text-xs flex items-center gap-1.5"
                >
                  <CheckCircle2 className="w-4 h-4" /> Authorize
                </motion.button>
                <button
                  onClick={() => setPendingApproval(null)}
                  className="py-2.5 px-5 rounded-xl bg-white/10 text-slate-300 text-xs hover:bg-white/15 transition"
                >
                  Deny
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      {/* SECTION 3: Compact Floating Squad Grid */}
      <section id="agents" className="relative z-10 py-20 px-6 max-w-5xl mx-auto w-full scroll-mt-20">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.2 }}
          transition={{ duration: 0.6 }}
          className="mb-8"
        >
          <h2 className="text-2xl font-bold tracking-tight flex items-center gap-2.5">
            <Layers className="w-6 h-6 text-nexusCyan" /> Specialist Squad
          </h2>
        </motion.div>

        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          {SQUAD_AGENTS.map((agent, i) => {
            const Icon = agent.icon;
            return (
              <motion.div
                key={agent.name}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.4, delay: i * 0.06 }}
                animate={{ y: [0, i % 2 === 0 ? -4 : 4, 0] }}
                whileHover={{ scale: 1.03, borderColor: "rgba(0, 240, 255, 0.45)" }}
                className="glass-panel p-5 rounded-2xl border border-white/10 flex flex-col gap-3 transition-colors"
              >
                <div className="flex items-center justify-between">
                  <div className={`p-2 rounded-xl bg-white/5 ${agent.color}`}>
                    <Icon className="w-5 h-5" />
                  </div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-white/5 text-slate-400">
                    {agent.tag}
                  </span>
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white">{agent.name}</h3>
                  <span className="text-xs font-mono text-slate-400">{agent.role}</span>
                </div>
              </motion.div>
            );
          })}
        </div>
      </section>

      {/* SECTION 4: Live Telemetry Stream */}
      <section id="telemetry" className="relative z-10 py-20 px-6 max-w-5xl mx-auto w-full scroll-mt-20">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.2 }}
          transition={{ duration: 0.6 }}
        >
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-2xl font-bold tracking-tight flex items-center gap-2.5">
              <Terminal className="w-6 h-6 text-emerald-400" /> Live Telemetry
            </h2>
            <span className="flex items-center gap-2 font-mono text-xs text-emerald-400">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" /> STREAMING
            </span>
          </div>

          <div className="glass-panel rounded-2xl p-5 border border-white/10 bg-black/70">
            <div className="font-mono text-xs text-slate-300 max-h-60 overflow-y-auto flex flex-col gap-2">
              {terminalLogs.map((log, idx) => (
                <div key={idx} className="flex items-start gap-2">
                  <span className="text-slate-600">&gt;</span>
                  <span
                    className={
                      log.includes("ALERT") || log.includes("CRITICAL")
                        ? "text-amber-400"
                        : log.includes("✓")
                        ? "text-emerald-400"
                        : log.includes("SECURITY")
                        ? "text-nexusCyan"
                        : "text-slate-300"
                    }
                  >
                    {log}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </motion.div>
      </section>

      {/* Minimal Footer */}
      <footer className="relative z-10 py-8 px-6 border-t border-white/10 text-xs font-mono text-slate-500 max-w-5xl mx-auto w-full flex items-center justify-between">
        <span>bezubanloll · Zero-Trust Multi-Agent Platform</span>
        <a href="#hero" className="text-nexusCyan hover:underline flex items-center gap-1">
          Top <ArrowUpRight className="w-3.5 h-3.5" />
        </a>
      </footer>
    </div>
  );
}
