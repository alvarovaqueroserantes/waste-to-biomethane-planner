'use client';

import { useMemo } from 'react';
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  type Node,
  type Edge,
  MarkerType,
  useNodesState,
  useEdgesState,
  ReactFlowProvider,
} from 'reactflow';
import 'reactflow/dist/style.css';
import type { MarketGraph } from '@/types/dashboard';

// ── Edge colour per relationship type ────────────────────────────────────────

const EDGE_COLORS: Record<string, string> = {
  COMPETES_FOR_FEEDSTOCK_WITH:    '#ef4444', // red
  SHARES_LOGISTICS_CORRIDOR_WITH: '#3b82f6', // blue
  POTENTIAL_FEEDSTOCK_BUYER_OF:   '#10b981', // green
  DOWNSTREAM_OF:                  '#8b5cf6', // purple
};

function edgeColor(predicate: string): string {
  return EDGE_COLORS[predicate] ?? '#64748b';
}

// ── Layout: circular arrangement ─────────────────────────────────────────────

function circularLayout(names: string[]): Record<string, { x: number; y: number }> {
  const n = names.length;
  const R = Math.max(160, n * 45);
  return Object.fromEntries(
    names.map((name, i) => {
      const angle = (2 * Math.PI * i) / n - Math.PI / 2;
      return [name, { x: Math.cos(angle) * R + R + 60, y: Math.sin(angle) * R + R + 60 }];
    }),
  );
}

// ── Inner graph (must live inside ReactFlowProvider) ─────────────────────────

function GraphInner({ graph }: { graph: MarketGraph }) {
  const { triplets } = graph;

  const uniqueNames = useMemo(() => {
    const seen: Record<string, true> = {};
    triplets.forEach(t => { seen[t.subject] = true; seen[t.object] = true; });
    return Object.keys(seen);
  }, [triplets]);

  const positions = useMemo(() => circularLayout(uniqueNames), [uniqueNames]);

  const initialNodes: Node[] = useMemo(() =>
    uniqueNames.map(name => ({
      id: name,
      position: positions[name],
      data: { label: name },
      style: {
        background: '#1e293b',
        color: '#e2e8f0',
        border: '1px solid #334155',
        borderRadius: 10,
        fontSize: 10,
        fontWeight: 600,
        padding: '6px 10px',
        maxWidth: 140,
        textAlign: 'center' as const,
        wordBreak: 'break-word' as const,
      },
    })),
  [uniqueNames, positions]);

  const initialEdges: Edge[] = useMemo(() =>
    triplets.map((t, i) => ({
      id: `e-${i}`,
      source: t.subject,
      target: t.object,
      label: t.predicate.replace(/_/g, ' '),
      labelStyle: { fontSize: 8, fill: '#94a3b8', fontWeight: 600 },
      labelBgStyle: { fill: '#0f172a', fillOpacity: 0.85 },
      style: { stroke: edgeColor(t.predicate), strokeWidth: 1.5 },
      markerEnd: { type: MarkerType.ArrowClosed, color: edgeColor(t.predicate), width: 14, height: 14 },
      animated: t.predicate === 'COMPETES_FOR_FEEDSTOCK_WITH',
    })),
  [triplets]);

  const [nodes, , onNodesChange] = useNodesState(initialNodes);
  const [edges, , onEdgesChange] = useEdgesState(initialEdges);

  return (
    <div style={{ width: '100%', height: 340 }}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        fitView
        fitViewOptions={{ padding: 0.25 }}
        attributionPosition="bottom-right"
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#1e293b" gap={20} />
        <Controls showInteractive={false} className="[&>button]:!bg-slate-800 [&>button]:!border-slate-700 [&>button_svg]:!fill-slate-300" />
        <MiniMap
          nodeColor="#334155"
          maskColor="rgba(15,23,42,0.7)"
          style={{ background: '#0f172a', border: '1px solid #334155' }}
        />
      </ReactFlow>
    </div>
  );
}

// ── Legend ───────────────────────────────────────────────────────────────────

function Legend() {
  return (
    <div className="flex flex-wrap gap-3 px-4 pb-3 pt-1">
      {Object.entries(EDGE_COLORS).map(([rel, color]) => (
        <div key={rel} className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-5 rounded-sm" style={{ background: color }} />
          <span className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">
            {rel.replace(/_/g, ' ')}
          </span>
        </div>
      ))}
    </div>
  );
}

// ── Public component ─────────────────────────────────────────────────────────

export function CompetitorKnowledgeGraph({ graph }: { graph: MarketGraph }) {
  if (!graph.triplets.length) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900">
        <div className="border-b border-slate-100 dark:border-slate-800 px-4 py-3">
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Market Dynamics Graph</p>
        </div>
        <div className="px-4 py-10 text-center text-xs text-slate-400 dark:text-slate-500">
          No competitive relationships detected for this region.
        </div>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 dark:border-slate-700 bg-slate-950">
      <div className="border-b border-slate-800 px-4 py-3">
        <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">
          🕸️ Market Dynamics — Competitor Knowledge Graph
        </p>
        <p className="mt-0.5 text-[11px] text-slate-500">
          {graph.triplets.length} competitive relationship{graph.triplets.length !== 1 ? 's' : ''} detected
        </p>
      </div>
      <Legend />
      <ReactFlowProvider>
        <GraphInner graph={graph} />
      </ReactFlowProvider>
    </div>
  );
}
