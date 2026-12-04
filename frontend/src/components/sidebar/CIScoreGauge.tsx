import type { MarketabilityBand } from '@/types/dashboard';

interface CIScoreGaugeProps {
  ciScore: number;
  band: MarketabilityBand;
}

const BAND_CONFIG: Record<string, { label: string; color: string; bg: string }> = {
  premium:    { label: 'Premium',    color: 'text-emerald-700', bg: 'bg-emerald-100 border-emerald-200' },
  low_carbon: { label: 'Low Carbon', color: 'text-teal-700',    bg: 'bg-teal-50 border-teal-200' },
  standard:   { label: 'Standard',   color: 'text-amber-700',   bg: 'bg-amber-50 border-amber-200' },
};

export function CIScoreGauge({ ciScore, band }: CIScoreGaugeProps) {
  const config = BAND_CONFIG[band] ?? BAND_CONFIG.standard;

  // Scale: -60 (best) to +60 (worst), center at 0
  const clampedScore = Math.max(-60, Math.min(60, ciScore));
  const pct = ((clampedScore + 60) / 120) * 100;

  const markerColor = ciScore < -20
    ? 'bg-emerald-500'
    : ciScore < 0
    ? 'bg-teal-400'
    : 'bg-amber-500';

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-2xl font-bold text-slate-800 tracking-tight">
          {ciScore.toFixed(2)}
          <span className="text-sm font-normal text-slate-400 ml-1">gCO₂e/MJ</span>
        </span>
        <span className={`text-xs font-semibold px-2.5 py-1 rounded-full border ${config.bg} ${config.color}`}>
          {config.label}
        </span>
      </div>

      {/* Gradient track: green → amber → red */}
      <div className="relative h-2.5 rounded-full overflow-hidden"
        style={{ background: 'linear-gradient(to right, #10b981, #6ee7b7, #fcd34d, #f87171)' }}>
        <div
          className={`absolute top-0 -translate-x-1/2 w-3 h-3 rounded-full border-2 border-white shadow-md ${markerColor}`}
          style={{ left: `${pct}%`, top: '-1px' }}
        />
      </div>
      <div className="flex justify-between text-xs text-slate-400">
        <span>-60 (premium)</span>
        <span>0</span>
        <span>+60 (high carbon)</span>
      </div>
    </div>
  );
}
