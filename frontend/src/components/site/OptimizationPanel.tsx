'use client';

import { Calculator, Factory, TrendingUp } from 'lucide-react';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { RevenueWaterfallChart } from './charts/RevenueWaterfallChart';
import { MonteCarloHistogram } from './charts/MonteCarloHistogram';
import { WasteFlowSankey } from './charts/WasteFlowSankey';

function asNumber(value: unknown): number | null {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function fmtMoney(value: unknown): string {
  if (typeof value === 'string' && value.trim()) return value;
  const numeric = asNumber(value);
  if (numeric == null) return 'Pending';
  return Math.abs(numeric) >= 1_000_000 ? `EUR ${(numeric / 1_000_000).toFixed(1)}M` : `EUR ${numeric.toFixed(0)}`;
}

function fmtPct(value: unknown): string {
  if (typeof value === 'string' && value.trim()) return value;
  const numeric = asNumber(value);
  return numeric == null ? 'Pending' : `${numeric.toFixed(1)}%`;
}

export function OptimizationPanel({ dashboard, whatIfResult, hideKPIs = false }: { dashboard: SiteDashboardResponse | null; whatIfResult?: Record<string, unknown> | null; hideKPIs?: boolean }) {
  const summary = dashboard?.businessCase.summary ?? {};
  const facilities = dashboard?.explainability?.whyThisNetwork?.facilityCards ?? [];
  const sensitivity = dashboard?.explainability?.sensitivityNarratives ?? [];

  // Financial data for charts
  const fp = dashboard?.optimizer?.financialProjection as Record<string, unknown> | null ?? null;
  const pareto = dashboard?.businessCase?.sensitivityPareto as Record<string, unknown> | null ?? null;

  const revenueEur   = asNumber(fp?.projected_revenue_eur);
  const opexEur      = asNumber(fp?.projected_opex_eur);
  const capexEur     = asNumber(fp?.projected_capex_eur);
  const profitEur    = asNumber(fp?.post_tax_profit_eur);

  // Monte Carlo P10/P50/P90
  const roiPareto    = pareto?.post_tax_roi_pct as Record<string, number> | null ?? null;
  const npvPareto    = pareto?.post_tax_profit_eur as Record<string, number> | null ?? null;
  const irrP10  = asNumber(roiPareto?.P10_pessimistic);
  const irrP50  = asNumber(roiPareto?.P50_expected);
  const irrP90  = asNumber(roiPareto?.P90_optimistic);
  const npvP10  = asNumber(npvPareto?.P10_pessimistic);
  const npvP50  = asNumber(npvPareto?.P50_expected);
  const npvP90  = asNumber(npvPareto?.P90_optimistic);

  // Sankey data
  const sources = (dashboard?.map?.sources ?? []).map((s) => ({
    category: s.category,
    capacityTons: s.capacityTons,
    name: s.name,
  }));
  const facilityNodes = (dashboard?.map?.facilities ?? []).map((f) => ({
    name: f.name,
    role: f.role,
  }));
  const biomassTons  = asNumber((fp as Record<string, unknown> | null)?.total_biomass_tons);
  const biomethaneNm3y = asNumber((fp as Record<string, unknown> | null)?.predicted_biomethane_nm3y);

  const hasChartData = revenueEur != null || irrP50 != null || sources.length > 0;

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-sm">
      <div className="border-b border-slate-100 dark:border-slate-700 px-5 py-4">
        <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Optimisation Board</p>
        <p className="mt-1 text-xs font-semibold text-slate-700 dark:text-slate-300">{dashboard ? dashboard.optimizer.status || 'Math state pending' : 'Select a run to inspect optimisation'}</p>
      </div>
      <div className="space-y-5 p-5">
        {/* KPI metrics — hidden when page renders its own KPI heroes */}
        {!hideKPIs && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Metric icon={<TrendingUp className="h-4 w-4" />} label="NPV" value={fmtMoney(summary.npv_eur_fmt ?? summary.npv_eur)} />
            <Metric icon={<Calculator className="h-4 w-4" />} label="IRR / ROI" value={fmtPct(summary.post_tax_roi_pct_fmt ?? summary.post_tax_roi_pct)} />
            <Metric icon={<Factory className="h-4 w-4" />} label="Payback" value={typeof summary.payback_years_fmt === 'string' ? summary.payback_years_fmt : asNumber(summary.payback_years) != null ? `${asNumber(summary.payback_years)?.toFixed(1)}y` : 'Pending'} />
          </div>
        )}

        {/* Visualisation charts */}
        {hasChartData && (
          <div className="grid gap-4 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4">
              <RevenueWaterfallChart
                revenueEur={revenueEur}
                opexEur={opexEur}
                capexEur={capexEur}
                profitEur={profitEur}
              />
            </div>
            <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4 space-y-4">
              <MonteCarloHistogram label="IRR Distribution (%)" p10={irrP10} p50={irrP50} p90={irrP90} unit="%" />
              <MonteCarloHistogram label="Net Profit Distribution" p10={npvP10} p50={npvP50} p90={npvP90} unit="€" />
            </div>
            <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4">
              <WasteFlowSankey
                sources={sources}
                facilities={facilityNodes}
                biomassTons={biomassTons}
                biomethaneNm3y={biomethaneNm3y}
              />
            </div>
          </div>
        )}

        {/* Facility strategy */}
        <div>
          <div className="mb-3 flex items-center justify-between">
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Facility Strategy</p>
            <span className="text-[10px] font-bold text-slate-400 dark:text-slate-500">{facilities.length} cards</span>
          </div>
          {facilities.length > 0 ? (
            <div className="grid gap-3 lg:grid-cols-2">
              {facilities.map((facility, index) => (
                <div key={`${facility.facilityName}-${index}`} className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-sm font-black text-slate-900 dark:text-slate-100">{facility.facilityName}</p>
                      <p className="mt-0.5 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{facility.phase}</p>
                    </div>
                    <span className="rounded-full bg-slate-900 dark:bg-slate-700 px-2 py-1 text-[9px] font-black uppercase tracking-widest text-white">
                      {facility.captures}
                    </span>
                  </div>
                  <p className="mt-3 text-xs leading-5 text-slate-600 dark:text-slate-400">{facility.whyItMatters}</p>
                  <p className="mt-2 text-[11px] font-semibold leading-5 text-slate-500 dark:text-slate-400">{facility.businessImpact}</p>
                </div>
              ))}
            </div>
          ) : (
            <EmptyLine text="Facility strategy appears after the math pipeline produces optimiser output." />
          )}
        </div>

        {/* Sensitivity & What-If */}
        {(sensitivity.length > 0 || whatIfResult) && (
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4">
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Sensitivity Narrative</p>
              {sensitivity.length > 0 ? (
                <ul className="mt-3 space-y-2">
                  {sensitivity.slice(0, 4).map((item, index) => (
                    <li key={index} className="text-xs leading-5 text-slate-600 dark:text-slate-400">{item}</li>
                  ))}
                </ul>
              ) : <EmptyLine text="Sensitivity narrative pending." />}
            </div>
            <div className="rounded-2xl border border-slate-100 bg-slate-950 p-4 text-white">
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Latest What-If</p>
              {whatIfResult ? (
                <pre className="mt-3 max-h-48 overflow-auto whitespace-pre-wrap text-[11px] leading-5 text-emerald-300">
                  {JSON.stringify(whatIfResult, null, 2)}
                </pre>
              ) : (
                <p className="mt-3 text-xs text-slate-400">Run a what-if simulation to compare deltas against the selected run.</p>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function Metric({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-3">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-slate-400 dark:text-slate-500">{icon}</span>
        <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</span>
      </div>
      <p className="text-lg font-black tracking-tight text-slate-950 dark:text-slate-100">{value}</p>
    </div>
  );
}

function EmptyLine({ text }: { text: string }) {
  return <p className="rounded-2xl border border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-5 text-xs text-slate-400 dark:text-slate-500">{text}</p>;
}
