'use client';

interface WaterfallBar {
  label: string;
  value: number;
  type: 'positive' | 'negative' | 'total';
  start: number;
}

function fmtEur(v: number): string {
  if (Math.abs(v) >= 1_000_000) return `€${(v / 1_000_000).toFixed(1)}M`;
  if (Math.abs(v) >= 1_000) return `€${(v / 1_000).toFixed(0)}K`;
  return `€${v.toFixed(0)}`;
}

interface Props {
  revenueEur?: number | null;
  opexEur?: number | null;
  capexEur?: number | null;
  profitEur?: number | null;
}

export function RevenueWaterfallChart({ revenueEur, opexEur, capexEur, profitEur }: Props) {
  if (!revenueEur && !opexEur && !capexEur && !profitEur) {
    return (
      <div className="flex h-32 items-center justify-center rounded-xl border border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs text-slate-400 dark:text-slate-500">
        Revenue breakdown appears after optimisation completes.
      </div>
    );
  }

  const rev = revenueEur ?? 0;
  const opex = Math.abs(opexEur ?? 0);
  const capex = Math.abs(capexEur ?? 0);
  const profit = profitEur ?? (rev - opex - capex * 0.1); // rough fallback

  const bars: WaterfallBar[] = [
    { label: 'Gross Revenue', value: rev,    type: 'positive', start: 0 },
    { label: 'OPEX',          value: -opex,  type: 'negative', start: rev },
    { label: 'CAPEX (amort)', value: -capex * 0.1, type: 'negative', start: rev - opex },
    { label: 'Net Profit',    value: profit, type: 'total',    start: 0 },
  ];

  const allValues = bars.map((b) => [b.start, b.start + b.value]).flat();
  const minVal = Math.min(0, ...allValues);
  const maxVal = Math.max(...allValues);
  const range = maxVal - minVal || 1;

  const svgH = 100;
  const svgW = 340;
  const barW = 56;
  const gap = 20;
  const leftPad = 8;
  const topPad = 10;
  const chartH = svgH - topPad - 20;

  const toY = (v: number) => topPad + ((maxVal - v) / range) * chartH;

  return (
    <div className="overflow-x-auto">
      <p className="mb-2 text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Revenue Waterfall</p>
      <svg viewBox={`0 0 ${svgW} ${svgH}`} width="100%" style={{ maxWidth: svgW }}>
        {/* Zero line */}
        <line
          x1={0} y1={toY(0)} x2={svgW} y2={toY(0)}
          stroke="#e2e8f0" strokeWidth={1} strokeDasharray="4 2"
        />

        {bars.map((bar, i) => {
          const x = leftPad + i * (barW + gap);
          const topY = toY(Math.max(bar.start + bar.value, bar.start));
          const botY = toY(Math.min(bar.start + bar.value, bar.start));
          const h = Math.max(botY - topY, 2);
          const fill = bar.type === 'positive' ? '#10b981' : bar.type === 'negative' ? '#f43f5e' : '#6366f1';
          const midY = (topY + botY) / 2;

          return (
            <g key={bar.label}>
              <rect x={x} y={topY} width={barW} height={h} rx={4} fill={fill} opacity={0.85} />
              <text
                x={x + barW / 2}
                y={midY + 4}
                textAnchor="middle"
                fontSize={8}
                fontWeight="700"
                fill="white"
              >
                {fmtEur(Math.abs(bar.value))}
              </text>
              <text
                x={x + barW / 2}
                y={svgH - 2}
                textAnchor="middle"
                fontSize={7}
                fill="#94a3b8"
              >
                {bar.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
