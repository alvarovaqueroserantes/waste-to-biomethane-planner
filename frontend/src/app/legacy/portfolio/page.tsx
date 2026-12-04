'use client';

import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Info, PieChart, TrendingUp } from 'lucide-react';
import { AppNav } from '@/components/nav/AppNav';
import { AllocationChart } from '@/components/portfolio/AllocationChart';
import { EfficientFrontier } from '@/components/portfolio/EfficientFrontier';
import {
  PortfolioConfigPanel,
  type PortfolioConfigState,
} from '@/components/portfolio/PortfolioConfigPanel';
import { usePortfolioOptimization } from '@/hooks/usePortfolioOptimization';

const DEFAULT_CONFIG: PortfolioConfigState = {
  anchors: [
    { run_ref: 'cityk_01', label: 'CityK — palm cluster', expected_roi_pct: 14, roi_sigma_pct: 5, capex_eur: 25_000_000 },
    { run_ref: 'cityf_02', label: 'CityF — food waste hub', expected_roi_pct: 22, roi_sigma_pct: 10, capex_eur: 18_000_000 },
    { run_ref: 'citye_03', label: 'CityE — poultry corridor', expected_roi_pct: 8, roi_sigma_pct: 2, capex_eur: 12_000_000 },
  ],
  budgetEur: 40_000_000,
  riskAversion: 0.5,
  correlationRho: 0.25,
  solver: 'mean_variance',
  frontierSampleCount: 20,
  frontierMin: 0.05,
  frontierMax: 5.0,
};

const fmtEur = (n: number): string => {
  if (!Number.isFinite(n)) return '€—';
  const abs = Math.abs(n);
  if (abs >= 1_000_000_000) return `€${(n / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `€${(n / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `€${(n / 1_000).toFixed(1)}K`;
  return `€${n.toFixed(0)}`;
};

export default function PortfolioPage() {
  const [config, setConfig] = useState<PortfolioConfigState>(DEFAULT_CONFIG);
  const { optimization, frontier, loading, error, run, lastInput } = usePortfolioOptimization();

  const onRun = () => {
    run({
      anchors: config.anchors,
      budgetEur: config.budgetEur,
      riskAversion: config.riskAversion,
      correlationRho: config.correlationRho,
      solver: config.solver,
      frontierSampleCount: config.frontierSampleCount,
      frontierMin: config.frontierMin,
      frontierMax: config.frontierMax,
    });
  };

  const portfolio = optimization?.portfolio ?? null;
  const frontierPoints = frontier?.frontier ?? [];
  const greedyFallback = portfolio?.solver_used === 'binary_greedy';

  const selectedFrontierPoint = portfolio
    ? { stddev_pp: portfolio.portfolio_stddev_pp, expected_return_eur: portfolio.expected_return_eur }
    : null;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-950">
      <AppNav activePage="portfolio" />
      <main className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-8 sm:px-6">
        <header className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-900 text-white">
              <PieChart className="h-5 w-5" />
            </div>
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Roadmap 5.3 · Capital Allocation</p>
              <h1 className="text-2xl font-black tracking-tight text-slate-950">Portfolio Cockpit</h1>
            </div>
          </div>
          <p className="mt-4 max-w-3xl text-sm leading-7 text-slate-600">
            Solve a multi-anchor mean-variance allocation across candidate biomethane sites.
            Each anchor brings an expected ROI, an ROI variance, and a CAPEX envelope; the optimiser
            returns the capital-weighted allocation that maximises risk-adjusted expected return
            subject to a budget constraint, and the efficient frontier exposes the trade-off curve.
          </p>
        </header>

        <section className="grid gap-6 lg:grid-cols-[420px_1fr]">
          <div>
            <PortfolioConfigPanel
              value={config}
              onChange={setConfig}
              onRun={onRun}
              loading={loading}
            />
            {error ? (
              <div role="alert" className="mt-3 flex items-start gap-2 rounded-2xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            ) : null}
          </div>

          <div className="space-y-6">
            {!portfolio && !loading ? (
              <div className="rounded-3xl border border-dashed border-slate-200 bg-white p-10 text-center shadow-sm">
                <PieChart className="mx-auto h-8 w-8 text-slate-300" />
                <p className="mt-3 text-sm font-bold text-slate-900">No portfolio yet</p>
                <p className="mt-1 text-xs text-slate-500">
                  Configure anchors on the left and run the optimiser to see the allocation and frontier.
                </p>
              </div>
            ) : null}

            {portfolio && optimization?.status === 'empty' ? (
              <div className="rounded-3xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900">
                The optimiser could not extract projectable anchors from the inputs.{' '}
                {optimization.reason ? <span className="font-mono text-xs">({optimization.reason})</span> : null}
              </div>
            ) : null}

            {portfolio ? (
              <>
                <SummaryCard portfolio={portfolio} budgetEur={lastInput?.budgetEur ?? config.budgetEur} fallback={greedyFallback} />

                <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
                  <div className="mb-4 flex items-center justify-between">
                    <div>
                      <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Capital allocation</p>
                      <h2 className="mt-1 text-lg font-black tracking-tight text-slate-950">Per-anchor weights</h2>
                    </div>
                    <div className="text-right text-[10px] text-slate-500">
                      Solver: <span className="font-mono font-bold text-slate-900">{portfolio.solver_used}</span>
                    </div>
                  </div>
                  <AllocationChart portfolio={portfolio} greedyFallback={greedyFallback} />
                </div>

                <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
                  <div className="mb-4 flex items-center justify-between">
                    <div>
                      <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Risk-return curve</p>
                      <h2 className="mt-1 text-lg font-black tracking-tight text-slate-950">Efficient Frontier</h2>
                    </div>
                    {frontier && frontier.status === 'ok' ? (
                      <div className="text-right text-[10px] text-slate-500">
                        {frontierPoints.length} grid points · ρ = {(lastInput?.correlationRho ?? config.correlationRho).toFixed(2)}
                      </div>
                    ) : null}
                  </div>
                  <EfficientFrontier points={frontierPoints} selectedPoint={selectedFrontierPoint} />
                  <p className="mt-3 flex items-start gap-2 text-[11px] text-slate-500">
                    <Info className="mt-0.5 h-3 w-3 shrink-0" />
                    The line traces the continuous mean-variance frontier; hollow orange markers
                    indicate λ values where the QP solver did not converge and the library fell
                    back to a binary greedy heuristic (not on the continuous curve).
                  </p>
                </div>
              </>
            ) : null}
          </div>
        </section>
      </main>
    </div>
  );
}

function SummaryCard({ portfolio, budgetEur, fallback }: { portfolio: NonNullable<ReturnType<typeof usePortfolioOptimization>['optimization']>['portfolio']; budgetEur: number; fallback: boolean }) {
  if (!portfolio) return null;
  const ciLow = portfolio.return_ci_eur[0];
  const ciHigh = portfolio.return_ci_eur[1];
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <StatCard
        label="Expected return"
        value={fmtEur(portfolio.expected_return_eur)}
        detail={`μ = ${portfolio.expected_portfolio_roi_pct.toFixed(2)}%`}
        icon={<TrendingUp className="h-4 w-4" />}
        accent
      />
      <StatCard
        label="Portfolio σ"
        value={`${portfolio.portfolio_stddev_pp.toFixed(2)} pp`}
        detail="Std dev of ROI"
      />
      <StatCard
        label="95% return CI"
        value={fmtEur(ciHigh - ciLow)}
        detail={`[${fmtEur(ciLow)} … ${fmtEur(ciHigh)}]`}
      />
      <StatCard
        label="Budget utilisation"
        value={`${(portfolio.budget_utilization * 100).toFixed(1)}%`}
        detail={`${fmtEur(portfolio.expected_return_eur ? budgetEur * portfolio.budget_utilization : 0)} of ${fmtEur(budgetEur)}`}
        icon={fallback ? <AlertTriangle className="h-4 w-4 text-amber-500" /> : <CheckCircle2 className="h-4 w-4 text-emerald-500" />}
      />
    </div>
  );
}

function StatCard({
  label,
  value,
  detail,
  icon,
  accent,
}: {
  label: string;
  value: string;
  detail: string;
  icon?: React.ReactNode;
  accent?: boolean;
}) {
  return (
    <div
      className={`rounded-3xl border p-5 shadow-sm ${
        accent ? 'border-slate-900 bg-slate-950 text-white' : 'border-slate-200 bg-white text-slate-950'
      }`}
    >
      <div className="mb-3 flex items-center justify-between">
        <span className={`text-[10px] font-black uppercase tracking-widest ${accent ? 'text-slate-400' : 'text-slate-400'}`}>
          {label}
        </span>
        {icon ? <span className={accent ? 'text-slate-300' : 'text-slate-400'}>{icon}</span> : null}
      </div>
      <p className="text-xl font-black tracking-tight">{value}</p>
      <p className={`mt-1 text-[11px] ${accent ? 'text-slate-400' : 'text-slate-500'}`}>{detail}</p>
    </div>
  );
}
