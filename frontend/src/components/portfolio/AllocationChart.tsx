'use client';

import type { PortfolioResult } from '@/lib/api/portfolio';

export interface AllocationChartProps {
  portfolio: PortfolioResult;
  /** When true, the rendered bars use the muted colour scheme reserved for
   *  binary-greedy fallback solutions (see roadmap 5.3 numerical edge case). */
  greedyFallback?: boolean;
}

const fmtEur = (n: number): string => {
  if (!Number.isFinite(n)) return '€—';
  const abs = Math.abs(n);
  if (abs >= 1_000_000_000) return `€${(n / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `€${(n / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `€${(n / 1_000).toFixed(1)}K`;
  return `€${n.toFixed(0)}`;
};

const fmtPct = (n: number): string => `${(n * 100).toFixed(1)}%`;

export function AllocationChart({ portfolio, greedyFallback = false }: AllocationChartProps) {
  const anchors = portfolio.diagnostics.per_anchor;
  if (!anchors || anchors.length === 0) {
    return (
      <div
        data-testid="allocation-empty"
        className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-center text-xs text-slate-500"
      >
        No allocations to display.
      </div>
    );
  }

  // Bar widths scale to the largest individual capex so a single dominant anchor
  // does not dwarf the rest. Allocation overlay uses the same scale so the
  // visible filled portion equals the weight by construction.
  const maxCapex = Math.max(...anchors.map((a) => a.capex_eur), 1);
  const barFillClass = greedyFallback ? 'fill-slate-400' : 'fill-slate-900';
  const ghostFillClass = 'fill-slate-200';

  return (
    <div data-testid="allocation-chart" className="space-y-3">
      {anchors.map((anchor) => {
        const capexW = (anchor.capex_eur / maxCapex) * 100;
        const allocPct = (anchor.allocation_eur / anchor.capex_eur || 0) * capexW;
        const selected = anchor.weight > 1e-6;
        return (
          <div key={anchor.run_ref} className="text-xs">
            <div className="mb-1 flex items-baseline justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate font-bold text-slate-900">{anchor.label || anchor.run_ref}</p>
                <p className="font-mono text-[10px] text-slate-500">{anchor.run_ref}</p>
              </div>
              <div className="shrink-0 text-right">
                <p className="font-black text-slate-900">{fmtEur(anchor.allocation_eur)}</p>
                <p className="text-[10px] text-slate-500">
                  {fmtPct(anchor.weight)} · μ {anchor.expected_roi_pct.toFixed(1)}% · σ {anchor.roi_sigma_pct.toFixed(1)}pp
                </p>
              </div>
            </div>
            <div className="relative h-3 overflow-hidden rounded-full bg-slate-100" aria-label={`Allocation bar for ${anchor.label || anchor.run_ref}`}>
              <svg className="absolute inset-0 h-full w-full" viewBox="0 0 100 12" preserveAspectRatio="none">
                {/* Full-capex bar (ghost) */}
                <rect x="0" y="0" width={capexW} height="12" className={ghostFillClass} />
                {/* Actual allocation overlay */}
                {selected && allocPct > 0 ? (
                  <rect x="0" y="0" width={allocPct} height="12" className={barFillClass} />
                ) : null}
              </svg>
            </div>
          </div>
        );
      })}
      <p className="pt-1 text-[10px] text-slate-500">
        <span className="inline-block h-2 w-2 rounded-full bg-slate-900 align-middle" /> Capital allocated
        <span className="ml-3 inline-block h-2 w-2 rounded-full bg-slate-200 align-middle" /> Unused capex envelope
      </p>
    </div>
  );
}

export const __testing__ = { fmtEur, fmtPct };
