import type { StochasticBand } from '@/types/dashboard';

interface ROIWaterfallChartProps {
  stochastic: StochasticBand;
}

export function ROIWaterfallChart({ stochastic }: ROIWaterfallChartProps) {
  const max = Math.max(stochastic.P90 * 1.15, 60);

  const pct = (v: number) => `${Math.max(0, (v / max) * 100).toFixed(1)}%`;

  const bars = [
    { label: 'P10', value: stochastic.P10, color: 'bg-slate-300' },
    { label: 'P50', value: stochastic.P50, color: 'bg-indigo-400' },
    { label: 'P90', value: stochastic.P90, color: 'bg-emerald-400' },
  ];

  return (
    <div className="space-y-1.5">
      <p className="text-xs text-slate-400 mb-2">Post-Tax ROI — Stochastic Range</p>
      {bars.map(({ label, value, color }) => (
        <div key={label} className="flex items-center gap-2">
          <span className="text-xs text-slate-400 w-6 shrink-0">{label}</span>
          <div className="flex-1 h-4 bg-slate-100 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full ${color} transition-all duration-500`}
              style={{ width: pct(value) }}
            />
          </div>
          <span className="text-xs font-semibold text-slate-700 w-12 text-right shrink-0">
            {value.toFixed(1)}%
          </span>
        </div>
      ))}
    </div>
  );
}
