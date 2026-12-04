'use client';

import { useDashboardStore } from '@/store/useDashboardStore';
import type { FinancialProjection } from '@/types/dashboard';

interface ScenarioDelta {
  original: FinancialProjection;
  revised: FinancialProjection;
  params: Record<string, number>;
}

function pct(val: number, ref: number): string {
  const p = ((val - ref) / Math.abs(ref)) * 100;
  return (p >= 0 ? '+' : '') + p.toFixed(1) + '%';
}

function Delta({ value, positive }: { value: string; positive: boolean }) {
  return (
    <span className={`font-semibold tabular-nums ${positive ? 'text-emerald-600' : 'text-rose-600'}`}>
      {positive ? '↑' : '↓'} {value}
    </span>
  );
}

export function ScenarioDeltaCard({ delta }: { delta: ScenarioDelta }) {
  const setVariant   = useDashboardStore((s) => s.setVariant);
  const clearVariant = useDashboardStore((s) => s.clearVariant);
  const variantActive = useDashboardStore((s) => s.variantActive);
  const { original: o, revised: r, params } = delta;

  const roiDelta  = r.postTaxRoiPct - o.postTaxRoiPct;
  const revDeltaS = pct(r.projectedRevenueEur, o.projectedRevenueEur);
  const opexDeltaS = pct(r.projectedOpexEur, o.projectedOpexEur);

  return (
    <div className="mx-auto max-w-2xl my-2 bg-white rounded-xl border border-indigo-100 shadow-sm overflow-hidden">
      <div className="px-4 py-2.5 bg-indigo-50 border-b border-indigo-100 flex items-center justify-between">
        <div>
          <p className="text-[10px] font-semibold text-indigo-700 uppercase tracking-wider">Scenario Analysis</p>
          <p className="text-[10px] text-indigo-500 mt-0.5">
            {Object.entries(params).map(([k, v]) => `${k}: ${v}`).join(' · ')}
          </p>
        </div>
        <span className="text-indigo-400 text-lg">∆</span>
      </div>

      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-slate-100">
            <th className="text-left px-4 py-2 text-slate-400 font-normal">Metric</th>
            <th className="text-right px-4 py-2 text-slate-400 font-normal">Baseline</th>
            <th className="text-right px-4 py-2 text-slate-400 font-normal">Revised</th>
            <th className="text-right px-4 py-2 text-slate-400 font-normal">Change</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-50">
          <tr>
            <td className="px-4 py-2 text-slate-600">Post-Tax ROI</td>
            <td className="px-4 py-2 text-right text-slate-600">{o.postTaxRoiPct.toFixed(1)}%</td>
            <td className="px-4 py-2 text-right font-semibold text-slate-800">{r.postTaxRoiPct.toFixed(1)}%</td>
            <td className="px-4 py-2 text-right">
              <Delta value={`${Math.abs(roiDelta).toFixed(1)} pp`} positive={roiDelta >= 0} />
            </td>
          </tr>
          <tr>
            <td className="px-4 py-2 text-slate-600">Revenue</td>
            <td className="px-4 py-2 text-right text-slate-600">€{(o.projectedRevenueEur / 1e6).toFixed(1)}M</td>
            <td className="px-4 py-2 text-right font-semibold text-slate-800">€{(r.projectedRevenueEur / 1e6).toFixed(1)}M</td>
            <td className="px-4 py-2 text-right">
              <Delta value={revDeltaS.replace(/^[+-]/, '')} positive={r.projectedRevenueEur >= o.projectedRevenueEur} />
            </td>
          </tr>
          <tr>
            <td className="px-4 py-2 text-slate-600">OPEX</td>
            <td className="px-4 py-2 text-right text-slate-600">€{(o.projectedOpexEur / 1e6).toFixed(1)}M</td>
            <td className="px-4 py-2 text-right font-semibold text-slate-800">€{(r.projectedOpexEur / 1e6).toFixed(1)}M</td>
            <td className="px-4 py-2 text-right">
              <Delta value={opexDeltaS.replace(/^[+-]/, '')} positive={r.projectedOpexEur <= o.projectedOpexEur} />
            </td>
          </tr>
        </tbody>
      </table>

      <div className="px-4 py-2.5 border-t border-slate-100 flex gap-2">
        <button
          onClick={() => setVariant(r, params)}
          className="flex-1 py-1.5 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-700 text-white transition-colors"
        >
          Apply to Dashboard
        </button>
        {variantActive && (
          <button
            onClick={clearVariant}
            className="py-1.5 px-3 rounded-lg text-xs font-semibold bg-slate-100 hover:bg-slate-200 text-slate-600 transition-colors"
          >
            Reset
          </button>
        )}
      </div>
    </div>
  );
}
