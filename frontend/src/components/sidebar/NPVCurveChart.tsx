'use client';

import { DCFCashFlowYear } from '@/types/dashboard';

interface NPVCurveChartProps {
  cashFlowSeries: DCFCashFlowYear[];
  npv?: number;
  irr?: number;
  paybackYears?: number;
}

const fmt = (n: number, decimals = 1) =>
  new Intl.NumberFormat('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(n);

const fmtMillions = (eur: number) => {
  const m = eur / 1_000_000;
  return `€${fmt(Math.abs(m), 1)}M`;
};

export function NPVCurveChart({ cashFlowSeries, npv, irr, paybackYears }: NPVCurveChartProps) {
  if (!cashFlowSeries || cashFlowSeries.length === 0) return null;

  // ── Layout constants ──────────────────────────────────────────────────────
  const W = 296;
  const H = 130;
  const PAD_L = 44;
  const PAD_R = 8;
  const PAD_T = 12;
  const PAD_B = 20;
  const chartW = W - PAD_L - PAD_R;
  const chartH = H - PAD_T - PAD_B;

  // ── Data range ────────────────────────────────────────────────────────────
  const pvValues = cashFlowSeries.map(r => r.cumulativePv);
  const rawMin = Math.min(...pvValues);
  const rawMax = Math.max(...pvValues);
  const yMin = Math.min(rawMin * 1.15, rawMin - 1);
  const yMax = Math.max(rawMax * 1.15, rawMax + 1);
  const yRange = yMax - yMin;

  const n = cashFlowSeries.length;

  const toX = (i: number) => PAD_L + (i / Math.max(n - 1, 1)) * chartW;
  const toY = (v: number) => PAD_T + chartH - ((v - yMin) / yRange) * chartH;

  const zeroY = toY(0);

  // ── Build polyline path ────────────────────────────────────────────────────
  const points = cashFlowSeries.map((row, i) => `${toX(i).toFixed(1)},${toY(row.cumulativePv).toFixed(1)}`);
  const linePath = `M ${points.join(' L ')}`;

  // Fill area split at zero: below zero = red-tinted, above zero = green-tinted
  const fillAbove = [
    `M ${toX(0).toFixed(1)},${zeroY.toFixed(1)}`,
    ...cashFlowSeries.map((row, i) => `L ${toX(i).toFixed(1)},${Math.min(toY(row.cumulativePv), zeroY).toFixed(1)}`),
    `L ${toX(n - 1).toFixed(1)},${zeroY.toFixed(1)} Z`,
  ].join(' ');

  const fillBelow = [
    `M ${toX(0).toFixed(1)},${zeroY.toFixed(1)}`,
    ...cashFlowSeries.map((row, i) => `L ${toX(i).toFixed(1)},${Math.max(toY(row.cumulativePv), zeroY).toFixed(1)}`),
    `L ${toX(n - 1).toFixed(1)},${zeroY.toFixed(1)} Z`,
  ].join(' ');

  // ── Payback marker ────────────────────────────────────────────────────────
  let paybackX: number | null = null;
  if (paybackYears != null) {
    paybackX = PAD_L + (paybackYears / Math.max(n - 1, 1)) * chartW;
  }

  // ── Y-axis tick labels ────────────────────────────────────────────────────
  const yTicks = [yMin, 0, yMax];

  // ── X-axis labels (every 4 years) ─────────────────────────────────────────
  const xLabels = cashFlowSeries
    .filter((_, i) => i % 4 === 0 || i === n - 1)
    .map(row => ({ label: row.label, x: toX(cashFlowSeries.indexOf(row)) }));

  const finalPv = pvValues[pvValues.length - 1];
  const isPositive = finalPv >= 0;

  return (
    <div className="w-full">
      {/* KPI strip */}
      <div className="flex items-center gap-3 mb-2 flex-wrap">
        {irr != null && (
          <div className="flex items-baseline gap-1">
            <span className="text-[10px] text-slate-400 uppercase tracking-wider">IRR</span>
            <span className={`text-sm font-bold tabular-nums ${irr >= 10 ? 'text-emerald-500' : irr >= 0 ? 'text-amber-500' : 'text-rose-500'}`}>
              {fmt(irr, 1)}%
            </span>
          </div>
        )}
        {npv != null && (
          <div className="flex items-baseline gap-1">
            <span className="text-[10px] text-slate-400 uppercase tracking-wider">NPV@8%</span>
            <span className={`text-sm font-semibold tabular-nums ${npv >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
              {npv >= 0 ? '+' : '-'}{fmtMillions(npv)}
            </span>
          </div>
        )}
        {paybackYears != null && (
          <div className="flex items-baseline gap-1">
            <span className="text-[10px] text-slate-400 uppercase tracking-wider">Payback</span>
            <span className="text-xs font-medium text-slate-300">{fmt(paybackYears, 1)} yrs</span>
          </div>
        )}
      </div>

      {/* SVG chart */}
      <svg
        width={W}
        height={H}
        viewBox={`0 0 ${W} ${H}`}
        className="w-full overflow-visible"
        style={{ maxWidth: W }}
      >
        <defs>
          <linearGradient id="fillGreen" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#10b981" stopOpacity="0.25" />
            <stop offset="100%" stopColor="#10b981" stopOpacity="0.04" />
          </linearGradient>
          <linearGradient id="fillRed" x1="0" y1="1" x2="0" y2="0">
            <stop offset="0%" stopColor="#f43f5e" stopOpacity="0.25" />
            <stop offset="100%" stopColor="#f43f5e" stopOpacity="0.04" />
          </linearGradient>
        </defs>

        {/* Grid lines */}
        {yTicks.map((v, i) => {
          const y = toY(v);
          return (
            <line
              key={i}
              x1={PAD_L}
              y1={y}
              x2={W - PAD_R}
              y2={y}
              stroke={v === 0 ? '#64748b' : '#1e293b'}
              strokeWidth={v === 0 ? 1 : 0.5}
              strokeDasharray={v === 0 ? '3,3' : undefined}
            />
          );
        })}

        {/* Area fills */}
        <path d={fillAbove} fill="url(#fillRed)" />
        <path d={fillBelow} fill="url(#fillGreen)" />

        {/* Curve */}
        <path
          d={linePath}
          fill="none"
          stroke={isPositive ? '#10b981' : '#f43f5e'}
          strokeWidth={1.5}
          strokeLinejoin="round"
          strokeLinecap="round"
        />

        {/* Payback line */}
        {paybackX != null && (
          <line
            x1={paybackX}
            y1={PAD_T}
            x2={paybackX}
            y2={H - PAD_B}
            stroke="#fbbf24"
            strokeWidth={1}
            strokeDasharray="3,2"
          />
        )}

        {/* Y-axis labels */}
        {yTicks.map((v, i) => (
          <text
            key={i}
            x={PAD_L - 3}
            y={toY(v) + 3.5}
            textAnchor="end"
            fontSize="8"
            fill="#64748b"
          >
            {v === 0 ? '0' : `${v < 0 ? '-' : '+'}${fmtMillions(v)}`}
          </text>
        ))}

        {/* X-axis labels */}
        {xLabels.map((tick, i) => (
          <text
            key={i}
            x={tick.x}
            y={H - 4}
            textAnchor="middle"
            fontSize="7"
            fill="#475569"
          >
            {tick.label}
          </text>
        ))}

        {/* Break-even label */}
        {paybackX != null && (
          <text
            x={paybackX + 3}
            y={zeroY - 3}
            fontSize="7"
            fill="#fbbf24"
          >
            BE
          </text>
        )}
      </svg>
      <p className="text-[9px] text-slate-600 mt-1">Cumulative discounted cash flow · WACC 8% · 20-year horizon</p>
    </div>
  );
}
