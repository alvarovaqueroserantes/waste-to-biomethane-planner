'use client';

import { useMemo } from 'react';
import type { FrontierPoint } from '@/lib/api/portfolio';

export interface EfficientFrontierProps {
  points: FrontierPoint[];
  /** Optional canonical run from the /optimize call — rendered with a marker
   *  so the user sees where their chosen λ lands on the frontier. */
  selectedPoint?: { stddev_pp: number; expected_return_eur: number } | null;
}

const WIDTH = 560;
const HEIGHT = 320;
const MARGIN = { top: 20, right: 24, bottom: 44, left: 64 };

const fmtEur = (n: number): string => {
  const abs = Math.abs(n);
  if (abs >= 1_000_000_000) return `€${(n / 1_000_000_000).toFixed(1)}B`;
  if (abs >= 1_000_000) return `€${(n / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `€${(n / 1_000).toFixed(0)}K`;
  return `€${n.toFixed(0)}`;
};

export function EfficientFrontier({ points, selectedPoint }: EfficientFrontierProps) {
  const innerWidth = WIDTH - MARGIN.left - MARGIN.right;
  const innerHeight = HEIGHT - MARGIN.top - MARGIN.bottom;

  const { scaleX, scaleY, ticksX, ticksY, qpPoints, fallbackPoints } = useMemo(() => {
    if (points.length === 0) {
      return {
        scaleX: () => 0,
        scaleY: () => 0,
        ticksX: [] as number[],
        ticksY: [] as number[],
        qpPoints: [] as FrontierPoint[],
        fallbackPoints: [] as FrontierPoint[],
      };
    }

    const xs = points.map((p) => p.portfolio_stddev_pp);
    const ys = points.map((p) => p.expected_return_eur);
    const includeSelected = selectedPoint
      ? [...xs, selectedPoint.stddev_pp]
      : xs;
    const ySelected = selectedPoint
      ? [...ys, selectedPoint.expected_return_eur]
      : ys;

    const xMax = Math.max(...includeSelected, 1) * 1.05;
    const yMax = Math.max(...ySelected, 1) * 1.05;
    const xMin = 0;
    const yMin = 0;

    const sX = (v: number) => MARGIN.left + ((v - xMin) / (xMax - xMin || 1)) * innerWidth;
    const sY = (v: number) =>
      MARGIN.top + innerHeight - ((v - yMin) / (yMax - yMin || 1)) * innerHeight;

    const ticksX = niceTicks(xMin, xMax, 5);
    const ticksY = niceTicks(yMin, yMax, 5);

    // Separate clean QP points from greedy-fallback ones — fallback points are
    // not on the continuous frontier and should not be connected by the line.
    const qpPoints = points.filter((p) => p.solver_used === 'mean_variance');
    const fallbackPoints = points.filter((p) => p.solver_used !== 'mean_variance');

    return { scaleX: sX, scaleY: sY, ticksX, ticksY, qpPoints, fallbackPoints };
  }, [points, selectedPoint, innerWidth, innerHeight]);

  if (points.length === 0) {
    return (
      <div
        data-testid="frontier-empty"
        className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-12 text-center text-xs text-slate-500"
      >
        Run an optimization to view the efficient frontier.
      </div>
    );
  }

  // Build the smooth-curve line using only QP-converged points, sorted by σ.
  const sortedQp = [...qpPoints].sort((a, b) => a.portfolio_stddev_pp - b.portfolio_stddev_pp);
  const linePath = sortedQp
    .map((p, idx) =>
      `${idx === 0 ? 'M' : 'L'} ${scaleX(p.portfolio_stddev_pp).toFixed(1)} ${scaleY(p.expected_return_eur).toFixed(1)}`,
    )
    .join(' ');

  return (
    <div data-testid="frontier-chart" className="overflow-x-auto">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label="Efficient frontier: portfolio standard deviation versus expected Euro return"
        className="block w-full"
      >
        {/* Grid + axes */}
        {ticksY.map((tick) => (
          <line
            key={`gy-${tick}`}
            x1={MARGIN.left}
            x2={WIDTH - MARGIN.right}
            y1={scaleY(tick)}
            y2={scaleY(tick)}
            stroke="#e2e8f0"
            strokeWidth={1}
          />
        ))}
        {ticksX.map((tick) => (
          <line
            key={`gx-${tick}`}
            x1={scaleX(tick)}
            x2={scaleX(tick)}
            y1={MARGIN.top}
            y2={HEIGHT - MARGIN.bottom}
            stroke="#f1f5f9"
            strokeWidth={1}
          />
        ))}

        {/* X axis */}
        <line
          x1={MARGIN.left}
          x2={WIDTH - MARGIN.right}
          y1={HEIGHT - MARGIN.bottom}
          y2={HEIGHT - MARGIN.bottom}
          stroke="#cbd5e1"
          strokeWidth={1.5}
        />
        {ticksX.map((tick) => (
          <text
            key={`tx-${tick}`}
            x={scaleX(tick)}
            y={HEIGHT - MARGIN.bottom + 16}
            textAnchor="middle"
            className="fill-slate-500"
            fontSize="10"
            fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, monospace"
          >
            {tick.toFixed(1)}pp
          </text>
        ))}
        <text
          x={MARGIN.left + innerWidth / 2}
          y={HEIGHT - 6}
          textAnchor="middle"
          fontSize="10"
          className="fill-slate-700 font-black uppercase tracking-widest"
        >
          Portfolio σ (pp)
        </text>

        {/* Y axis */}
        <line
          x1={MARGIN.left}
          x2={MARGIN.left}
          y1={MARGIN.top}
          y2={HEIGHT - MARGIN.bottom}
          stroke="#cbd5e1"
          strokeWidth={1.5}
        />
        {ticksY.map((tick) => (
          <text
            key={`ty-${tick}`}
            x={MARGIN.left - 6}
            y={scaleY(tick) + 3}
            textAnchor="end"
            className="fill-slate-500"
            fontSize="10"
            fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, monospace"
          >
            {fmtEur(tick)}
          </text>
        ))}
        <text
          x={14}
          y={MARGIN.top + innerHeight / 2}
          textAnchor="middle"
          transform={`rotate(-90 14 ${MARGIN.top + innerHeight / 2})`}
          fontSize="10"
          className="fill-slate-700 font-black uppercase tracking-widest"
        >
          Expected return (€)
        </text>

        {/* Frontier line (QP points only) */}
        {linePath ? (
          <path
            d={linePath}
            fill="none"
            stroke="#0f172a"
            strokeWidth={2}
            strokeLinejoin="round"
          />
        ) : null}

        {/* QP points (small dots) */}
        {qpPoints.map((p, idx) => (
          <circle
            key={`qp-${idx}`}
            cx={scaleX(p.portfolio_stddev_pp)}
            cy={scaleY(p.expected_return_eur)}
            r={3.5}
            className="fill-slate-900"
          >
            <title>{`λ=${p.risk_aversion.toFixed(3)} · σ=${p.portfolio_stddev_pp.toFixed(2)}pp · μ=${fmtEur(p.expected_return_eur)} · utilisation=${(p.budget_utilization * 100).toFixed(0)}%`}</title>
          </circle>
        ))}

        {/* Fallback points (hollow rings, no line connection) */}
        {fallbackPoints.map((p, idx) => (
          <circle
            key={`fb-${idx}`}
            cx={scaleX(p.portfolio_stddev_pp)}
            cy={scaleY(p.expected_return_eur)}
            r={4}
            fill="none"
            stroke="#fb923c"
            strokeWidth={1.5}
            strokeDasharray="2 1"
          >
            <title>{`λ=${p.risk_aversion.toFixed(3)} · solver fallback (binary greedy) · not on continuous frontier`}</title>
          </circle>
        ))}

        {/* Selected point marker */}
        {selectedPoint ? (
          <g>
            <circle
              cx={scaleX(selectedPoint.stddev_pp)}
              cy={scaleY(selectedPoint.expected_return_eur)}
              r={7}
              fill="#facc15"
              stroke="#0f172a"
              strokeWidth={2}
            >
              <title>{`Selected portfolio · σ=${selectedPoint.stddev_pp.toFixed(2)}pp · μ=${fmtEur(selectedPoint.expected_return_eur)}`}</title>
            </circle>
          </g>
        ) : null}
      </svg>

      <div className="mt-2 flex flex-wrap items-center gap-4 text-[10px] text-slate-500">
        <span className="inline-flex items-center gap-1">
          <span className="inline-block h-2 w-2 rounded-full bg-slate-900" /> QP-solved frontier
        </span>
        {fallbackPoints.length > 0 ? (
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-full border border-orange-400" /> Solver fallback
          </span>
        ) : null}
        {selectedPoint ? (
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-full bg-yellow-300 ring-2 ring-slate-900" /> Selected λ
          </span>
        ) : null}
      </div>
    </div>
  );
}

/** Generate ~`count` cleanly-spaced ticks across `[min, max]`. */
function niceTicks(min: number, max: number, count: number): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return [min];
  const range = max - min;
  const roughStep = range / Math.max(1, count - 1);
  const magnitude = Math.pow(10, Math.floor(Math.log10(roughStep)));
  const niceStep = (() => {
    const normalized = roughStep / magnitude;
    if (normalized < 1.5) return 1 * magnitude;
    if (normalized < 3) return 2 * magnitude;
    if (normalized < 7) return 5 * magnitude;
    return 10 * magnitude;
  })();
  const ticks: number[] = [];
  const start = Math.ceil(min / niceStep) * niceStep;
  for (let v = start; v <= max + niceStep * 0.5; v += niceStep) {
    ticks.push(Math.round(v / niceStep) * niceStep);
  }
  return ticks;
}

export const __testing__ = { niceTicks };
