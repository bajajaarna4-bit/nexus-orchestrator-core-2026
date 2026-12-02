import React, { useMemo } from 'react';
import ReactFlow, {
  Background,
  Controls,
  Edge,
  Handle,
  Node,
  NodeProps,
  Position,
} from 'reactflow';
import 'reactflow/dist/style.css';
import { motion } from 'framer-motion';
import { CheckCircle2, Clock, Loader2, ShieldAlert, XCircle } from 'lucide-react';
import { DAGNode, TaskNodeRun } from '@/types/nexus';

interface CustomNodeData {
  label: string;
  capability: string;
  status: string;
  riskLevel: string;
}

const NexusTaskNode: React.FC<NodeProps<CustomNodeData>> = ({ data }) => {
  const status = data.status;

  const borderClass =
    status === 'running'
      ? 'border-cyan-400 shadow-[0_0_24px_rgba(0,240,255,0.45)]'
      : status === 'completed'
      ? 'border-emerald-400/80 shadow-[0_0_18px_rgba(0,255,163,0.28)]'
      : status === 'failed'
      ? 'border-rose-500 shadow-[0_0_22px_rgba(255,42,109,0.5)]'
      : status === 'waiting_approval'
      ? 'border-amber-400 shadow-[0_0_22px_rgba(255,184,0,0.45)]'
      : 'border-slate-700/80';

  const riskBadge =
    data.riskLevel === 'critical'
      ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
      : data.riskLevel === 'high'
      ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
      : 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30';

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.92 }}
      animate={{
        opacity: 1,
        scale: status === 'running' ? [1, 1.03, 1] : 1,
        x: status === 'failed' ? [0, -4, 4, -3, 3, 0] : 0,
      }}
      transition={{
        duration: status === 'running' ? 1.6 : 0.35,
        repeat: status === 'running' ? Infinity : 0,
      }}
      className={`nexus-glass rounded-xl px-4 py-3 min-w-[205px] border-2 ${borderClass}`}
    >
      <Handle type="target" position={Position.Left} className="!bg-cyan-400 !w-2.5 !h-2.5" />
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <span className="text-xs font-mono font-bold text-slate-100 truncate">
          {data.label}
        </span>
        {status === 'running' && <Loader2 className="w-4 h-4 text-cyan-400 animate-spin shrink-0" />}
        {status === 'completed' && <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />}
        {status === 'failed' && <XCircle className="w-4 h-4 text-rose-400 shrink-0" />}
        {status === 'waiting_approval' && <ShieldAlert className="w-4 h-4 text-amber-400 animate-pulse shrink-0" />}
        {status === 'pending' && <Clock className="w-4 h-4 text-slate-500 shrink-0" />}
      </div>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-mono text-cyan-300/90 bg-cyan-950/60 px-2 py-0.5 rounded">
          {data.capability}
        </span>
        <span className={`text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded border ${riskBadge}`}>
          {data.riskLevel}
        </span>
      </div>
      <Handle type="source" position={Position.Right} className="!bg-violet-400 !w-2.5 !h-2.5" />
    </motion.div>
  );
};

const nodeTypes = { nexusTask: NexusTaskNode };

interface LivingWorkflowGraphProps {
  dagNodes: DAGNode[];
  taskRuns?: TaskNodeRun[];
}

export const LivingWorkflowGraph: React.FC<LivingWorkflowGraphProps> = ({
  dagNodes,
  taskRuns = [],
}) => {
  const { nodes, edges } = useMemo(() => {
    const statusByNodeId: Record<string, string> = {};
    for (const tr of taskRuns) {
      statusByNodeId[tr.node_id] = tr.status;
    }

    // Compute topological depth (x-level) for clean parallel fan-out layout
    const depth: Record<string, number> = {};
    const nodeMap = new Map(dagNodes.map((n) => [n.node_id, n]));
    const getDepth = (id: string, visited = new Set<string>()): number => {
      if (depth[id] !== undefined) return depth[id];
      if (visited.has(id)) return 0;
      visited.add(id);
      const n = nodeMap.get(id);
      if (!n || n.dependencies.length === 0) {
        depth[id] = 0;
        return 0;
      }
      const d = 1 + Math.max(...n.dependencies.map((dep) => getDepth(dep, visited)));
      depth[id] = d;
      return d;
    };
    dagNodes.forEach((n) => getDepth(n.node_id));

    const byLayer: Record<number, DAGNode[]> = {};
    dagNodes.forEach((n) => {
      const d = depth[n.node_id] || 0;
      if (!byLayer[d]) byLayer[d] = [];
      byLayer[d].push(n);
    });

    const rfNodes: Node<CustomNodeData>[] = [];
    Object.entries(byLayer).forEach(([layerStr, layerNodes]) => {
      const layerIdx = Number(layerStr);
      layerNodes.forEach((n, rowIdx) => {
        const yOffset = (rowIdx - (layerNodes.length - 1) / 2) * 125;
        rfNodes.push({
          id: n.node_id,
          type: 'nexusTask',
          position: { x: layerIdx * 280 + 40, y: 180 + yOffset },
          data: {
            label: n.node_id,
            capability: n.capability,
            status: statusByNodeId[n.node_id] || 'pending',
            riskLevel: n.risk_level || 'low',
          },
        });
      });
    });

    const rfEdges: Edge[] = [];
    dagNodes.forEach((n) => {
      n.dependencies.forEach((dep) => {
        const srcStatus = statusByNodeId[dep] || 'pending';
        const isFlowing = srcStatus === 'completed' || srcStatus === 'running';
        rfEdges.push({
          id: `${dep}->${n.node_id}`,
          source: dep,
          target: n.node_id,
          animated: isFlowing,
          style: {
            stroke:
              srcStatus === 'completed'
                ? '#00FFA3'
                : srcStatus === 'running'
                ? '#00F0FF'
                : '#475569',
            strokeWidth: isFlowing ? 2.5 : 1.5,
          },
        });
      });
    });

    return { nodes: rfNodes, edges: rfEdges };
  }, [dagNodes, taskRuns]);

  return (
    <div className="w-full h-[430px] rounded-2xl overflow-hidden nexus-glass border border-cyan-500/20">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        attributionPosition="bottom-right"
      >
        <Background color="rgba(0, 240, 255, 0.08)" gap={24} />
        <Controls className="!bg-slate-900/90 !border-cyan-500/30 !text-cyan-300" />
      </ReactFlow>
    </div>
  );
};
