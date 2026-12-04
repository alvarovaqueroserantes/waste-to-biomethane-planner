'use client';

import type { CognitiveBoard, VerdictType } from '@/types/dashboard';

interface AgentOrganigramProps {
  cognitive: CognitiveBoard;
}

type StatusKey = 'ok' | 'warning' | 'critical' | 'pending';

const S: Record<StatusKey, { fill: string; stroke: string; text: string }> = {
  ok:       { fill: '#d1fae5', stroke: '#10b981', text: '#065f46' },
  warning:  { fill: '#fef3c7', stroke: '#f59e0b', text: '#92400e' },
  critical: { fill: '#fee2e2', stroke: '#ef4444', text: '#991b1b' },
  pending:  { fill: '#f8fafc', stroke: '#cbd5e1', text: '#94a3b8' },
};

const VERDICT_COLOR: Record<VerdictType, string> = {
  PROCEED:     '#10b981',
  CONDITIONAL: '#f59e0b',
  HALT:        '#ef4444',
};

const LINE = '#e2e8f0';
const LINE_W = 0.75;

function toStatus(s: string | undefined): StatusKey {
  if (s === 'ok') return 'ok';
  if (s === 'warning') return 'warning';
  if (s === 'critical') return 'critical';
  return 'pending';
}

function Node({
  x, y, w, h,
  label, sub,
  status,
  verdict,
  fs = 7,
}: {
  x: number; y: number; w: number; h: number;
  label: string; sub?: string;
  status: StatusKey;
  verdict?: VerdictType;
  fs?: number;
}) {
  const { fill, stroke, text } = S[status];
  const cx = x + w / 2;
  const midY = y + h / 2;
  return (
    <>
      <rect x={x} y={y} width={w} height={h} rx={3}
        fill={fill} stroke={stroke} strokeWidth={1} />
      <text
        x={cx}
        y={sub ? midY - 3 : midY}
        textAnchor="middle"
        dominantBaseline="middle"
        fontSize={fs}
        fontWeight="600"
        fill={text}
      >
        {label}
      </text>
      {sub && (
        <text
          x={cx} y={midY + 5}
          textAnchor="middle"
          dominantBaseline="middle"
          fontSize={5.5}
          fill={text}
          opacity={0.75}
        >
          {sub}
        </text>
      )}
      {verdict && (
        <circle
          cx={x + w - 4} cy={y + 4} r={3}
          fill={VERDICT_COLOR[verdict]}
          stroke="#fff" strokeWidth={0.5}
        />
      )}
    </>
  );
}

export function AgentOrganigram({ cognitive }: AgentOrganigramProps) {
  const { logisticsAgent, chemistryAgent, cfoAgent, riskAgent, investmentVerdict } = cognitive;

  // Infer pipeline node statuses from available data
  const anyRan    = true; // payload exists → supervisor + pre-processing ran
  const tribRan   = investmentVerdict.roundsCompleted > 0;
  const narrRan   = investmentVerdict.consensusReached;

  const preStatus: StatusKey = anyRan ? 'ok' : 'pending';

  // ── Layout constants ──────────────────────────────────────────────────────
  const W   = 288;
  const H   = 116;
  // Tier 0: Supervisor
  const SUP = { x: 94, y: 6, w: 100, h: 22 };        // cx=144, bottom=28
  // Tier 1: 7 nodes (nw=36, gap=4, start=6)
  const NW1 = 36; const GAP1 = 4; const T1Y = 42; const T1H = 20;
  const tier1: Array<{ label: string; sub: string; status: StatusKey; verdict: string | undefined }> = [
    { label: 'Data',  sub: 'RAG',       status: preStatus,                                                           verdict: undefined },
    { label: 'ALNS',  sub: 'Pipeline',  status: preStatus,                                                           verdict: undefined },
    { label: 'Logi',  sub: 'TDA',       status: toStatus(logisticsAgent.status),                                     verdict: logisticsAgent.recommendation },
    { label: 'Neuro', sub: 'CARM',      status: preStatus,                                                           verdict: undefined },
    { label: 'Chem',  sub: 'H₂S',       status: toStatus(chemistryAgent.status),                                     verdict: chemistryAgent.recommendation },
    { label: 'Jury',  sub: 'Tribunal',  status: (tribRan ? 'ok' : 'pending') as StatusKey,                          verdict: investmentVerdict.consensus },
    { label: 'Narr',  sub: 'Memo',      status: (narrRan ? 'ok' : tribRan ? 'warning' : 'pending') as StatusKey,    verdict: undefined },
  ];
  const tier1Positioned = tier1.map((n, i) => ({
    ...n,
    x: 6 + i * (NW1 + GAP1),
    y: T1Y,
    w: NW1,
    h: T1H,
    cx: 6 + i * (NW1 + GAP1) + NW1 / 2,
  }));

  // Tier 2: CFO + Risk under Tribunal (index 5, cx=224)
  const tribCx = tier1Positioned[5].cx; // 224
  const CFO_W = 36; const RISK_W = 36; const T2GAP = 6;
  const totalT2 = CFO_W + T2GAP + RISK_W;
  const t2StartX = tribCx - totalT2 / 2;
  const T2Y = 80;
  const T2H = 18;
  const cfoCx  = t2StartX + CFO_W / 2;
  const riskCx = t2StartX + CFO_W + T2GAP + RISK_W / 2;

  const supCx = SUP.x + SUP.w / 2;
  const supBottom = SUP.y + SUP.h;
  const busY = 36; // horizontal bus y between Supervisor and Tier-1

  return (
    <svg
      width={W}
      height={H}
      viewBox={`0 0 ${W} ${H}`}
      className="w-full overflow-visible"
      style={{ maxWidth: W }}
    >
      {/* ── Supervisor → Tier-1 connections ─────────────────────────────── */}
      {/* Vertical drop from supervisor */}
      <line x1={supCx} y1={supBottom} x2={supCx} y2={busY} stroke={LINE} strokeWidth={LINE_W} />
      {/* Horizontal bus */}
      <line x1={tier1Positioned[0].cx} y1={busY} x2={tier1Positioned[6].cx} y2={busY} stroke={LINE} strokeWidth={LINE_W} />
      {/* Drops to each tier-1 node */}
      {tier1Positioned.map((n) => (
        <line key={n.label} x1={n.cx} y1={busY} x2={n.cx} y2={T1Y} stroke={LINE} strokeWidth={LINE_W} />
      ))}

      {/* ── Tribunal → CFO/Risk connections ──────────────────────────────── */}
      {/* Vertical drop from Tribunal bottom */}
      <line x1={tribCx} y1={T1Y + T1H} x2={tribCx} y2={74} stroke={LINE} strokeWidth={LINE_W} />
      {/* Horizontal mini-bus */}
      <line x1={cfoCx} y1={74} x2={riskCx} y2={74} stroke={LINE} strokeWidth={LINE_W} />
      {/* Drops to CFO and Risk */}
      <line x1={cfoCx}  y1={74} x2={cfoCx}  y2={T2Y} stroke={LINE} strokeWidth={LINE_W} />
      <line x1={riskCx} y1={74} x2={riskCx} y2={T2Y} stroke={LINE} strokeWidth={LINE_W} />

      {/* ── Supervisor ──────────────────────────────────────────────────── */}
      <Node
        x={SUP.x} y={SUP.y} w={SUP.w} h={SUP.h}
        label="Supervisor" sub="MCTS"
        status="ok"
        fs={8}
      />

      {/* ── Tier-1 nodes ─────────────────────────────────────────────────── */}
      {tier1Positioned.map((n) => (
        <Node
          key={n.label}
          x={n.x} y={n.y} w={n.w} h={n.h}
          label={n.label} sub={n.sub}
          status={n.status}
          verdict={n.verdict as VerdictType | undefined}
        />
      ))}

      {/* ── CFO Agent ────────────────────────────────────────────────────── */}
      <Node
        x={t2StartX} y={T2Y} w={CFO_W} h={T2H}
        label="CFO"
        status={toStatus(cfoAgent.status)}
        verdict={cfoAgent.recommendation}
        fs={6.5}
      />

      {/* ↔ separator */}
      <text
        x={tribCx} y={T2Y + T2H / 2 + 1}
        textAnchor="middle" dominantBaseline="middle"
        fontSize={7} fill="#94a3b8"
      >
        ↔
      </text>

      {/* ── Risk Agent ───────────────────────────────────────────────────── */}
      <Node
        x={t2StartX + CFO_W + T2GAP} y={T2Y} w={RISK_W} h={T2H}
        label="Risk"
        status={toStatus(riskAgent.status)}
        verdict={riskAgent.recommendation}
        fs={6.5}
      />

      {/* ── END indicator ────────────────────────────────────────────────── */}
      <line
        x1={tier1Positioned[6].cx} y1={T1Y + T1H}
        x2={tier1Positioned[6].cx} y2={108}
        stroke={LINE} strokeWidth={LINE_W}
        strokeDasharray="2,2"
      />
      <text
        x={tier1Positioned[6].cx} y={112}
        textAnchor="middle" dominantBaseline="middle"
        fontSize={6} fill="#94a3b8"
      >
        END
      </text>

      {/* ── Legend ───────────────────────────────────────────────────────── */}
      {([['ok', 'Live'], ['pending', 'Inferred']] as [StatusKey, string][]).map(([sk, lbl], i) => (
        <g key={sk} transform={`translate(${6 + i * 58}, 104)`}>
          <rect width={8} height={8} rx={1.5} fill={S[sk].fill} stroke={S[sk].stroke} strokeWidth={0.75} />
          <text x={11} y={4} dominantBaseline="middle" fontSize={5.5} fill="#94a3b8">{lbl}</text>
        </g>
      ))}
    </svg>
  );
}
