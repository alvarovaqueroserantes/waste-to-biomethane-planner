'use client';

interface Props {
  label: string;
  p10: number | null;
  p50: number | null;
  p90: number | null;
  unit?: string;
}

function fmt(v: number | null, unit: string): string {
  if (v == null) return 'n/a';
  if (unit === '%') return `${v.toFixed(1)}%`;
  if (Math.abs(v) >= 1_000_000) return `€${(v / 1_000_000).toFixed(1)}M`;
  return `${v.toFixed(0)}`;
}

export function MonteCarloHistogram({ label, p10, p50, p90, unit = '' }: Props) {
  if (p10 == null && p50 == null && p90 == null) {
    return (
      <div className="flex h-24 items-center justify-center rounded-xl border border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-[10px] text-slate-400 dark:text-slate-500">
        Monte Carlo data pending
      </div>
    );
  }

  // Build a Gaussian-like bell curve as a polyline from P10→P50→P90
  const W = 180;
  const H = 56;
  const pad = 16;
  const innerW = W - pad * 2;

  // Map values to x positions
  const all = [p10 ?? 0, p50 ?? 0, p90 ?? 0];
  const minV = all[0];
  const maxV = all[2];
  const range = maxV - minV || 1;

  const toX = (v: number) => pad + ((v - minV) / range) * innerW;
  const x10 = toX(p10 ?? minV);
  const x50 = toX(p50 ?? (minV + range / 2));
  const x90 = toX(p90 ?? maxV);

  // Bell curve: points approximate a Gaussian centered at P50
  const peakH = H - 20;
  const points: [number, number][] = [
    [pad, H - 14],
    [x10, H - 14],
    [x10 + (x50 - x10) * 0.4, H - peakH * 0.3],
    [x50, H - peakH],
    [x90 - (x90 - x50) * 0.4, H - peakH * 0.3],
    [x90, H - 14],
    [W - pad, H - 14],
  ];

  const polyline = points.map(([x, y]) => `${x},${y}`).join(' ');
  // Close fill area
  const fillPath = `M ${pad},${H - 14} ` + points.map(([x, y]) => `L ${x},${y}`).join(' ') + ` L ${W - pad},${H - 14} Z`;

  return (
    <div>
      <p className="mb-1 text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</p>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ maxWidth: W }}>
        {/* Fill */}
        <path d={fillPath} fill="#6366f1" opacity={0.12} />
        {/* Curve */}
        <polyline points={polyline} fill="none" stroke="#6366f1" strokeWidth={1.5} strokeLinejoin="round" />

        {/* P10 marker */}
        <line x1={x10} y1={4} x2={x10} y2={H - 14} stroke="#f43f5e" strokeWidth={1} strokeDasharray="3 2" />
        <text x={x10} y={10} textAnchor="middle" fontSize={7} fill="#f43f5e" fontWeight="700">P10</text>
        <text x={x10} y={H - 5} textAnchor="middle" fontSize={7} fill="#f43f5e">{fmt(p10, unit)}</text>

        {/* P50 marker */}
        <line x1={x50} y1={4} x2={x50} y2={H - 14} stroke="#475569" strokeWidth={1.5} strokeDasharray="3 2" />
        <text x={x50} y={10} textAnchor="middle" fontSize={7} fill="#475569" fontWeight="700">P50</text>
        <text x={x50} y={H - 5} textAnchor="middle" fontSize={7} fill="#475569">{fmt(p50, unit)}</text>

        {/* P90 marker */}
        <line x1={x90} y1={4} x2={x90} y2={H - 14} stroke="#10b981" strokeWidth={1} strokeDasharray="3 2" />
        <text x={x90} y={10} textAnchor="middle" fontSize={7} fill="#10b981" fontWeight="700">P90</text>
        <text x={x90} y={H - 5} textAnchor="middle" fontSize={7} fill="#10b981">{fmt(p90, unit)}</text>

        {/* Base axis */}
        <line x1={pad} y1={H - 14} x2={W - pad} y2={H - 14} stroke="#e2e8f0" strokeWidth={1} />
      </svg>
    </div>
  );
}
