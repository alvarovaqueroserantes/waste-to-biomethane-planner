'use client';

import { Flag } from 'lucide-react';

const FLAG_CONFIG: Record<string, { color: string; label: string }> = {
  CAPEX_UNCERTAINTY_HIGH: { color: 'bg-amber-50 text-amber-800 border-amber-300',  label: 'CAPEX Uncertainty' },
  P10_ROI_NEGATIVE:       { color: 'bg-red-50 text-red-800 border-red-300',         label: 'P10 ROI Negative' },
  ROI_SPREAD_EXCESSIVE:   { color: 'bg-orange-50 text-orange-800 border-orange-300', label: 'ROI Spread High' },
  P10_LOSS_POSSIBLE:      { color: 'bg-red-50 text-red-800 border-red-300',         label: 'P10 Loss Possible' },
  CAPEX_HIGH:             { color: 'bg-amber-50 text-amber-800 border-amber-300',   label: 'CAPEX High' },
  REVENUE_CONCENTRATION:  { color: 'bg-orange-50 text-orange-800 border-orange-300', label: 'Revenue Concentration' },
};

interface Props {
  flags: string[];
  conditions: string[];
}

export function RiskFlagChips({ flags, conditions }: Props) {
  if (flags.length === 0 && conditions.length === 0) {
    return (
      <div className="text-sm text-slate-400 py-6 text-center">No risk flags identified</div>
    );
  }

  return (
    <div className="space-y-5">
      {flags.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-widest mb-2.5">Risk Flags</p>
          <div className="flex flex-wrap gap-2">
            {flags.map((flag) => {
              const cfg = FLAG_CONFIG[flag] ?? { color: 'bg-slate-100 text-slate-700 border-slate-300', label: flag };
              return (
                <span key={flag} className={`inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full border ${cfg.color}`}>
                  <Flag className="w-3 h-3" />
                  {cfg.label}
                </span>
              );
            })}
          </div>
        </div>
      )}
      {conditions.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-widest mb-2.5">Investment Conditions</p>
          <ol className="space-y-2">
            {conditions.map((c, i) => (
              <li key={i} className="flex gap-3 text-sm text-slate-600">
                <span className="text-indigo-500 font-bold shrink-0 tabular-nums">{i + 1}.</span>
                <span className="leading-relaxed">{c}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
