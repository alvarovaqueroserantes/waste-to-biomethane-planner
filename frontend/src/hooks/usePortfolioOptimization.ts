'use client';

import { useCallback, useState } from 'react';
import { toErrorMessage } from '@/lib/api/errors';
import {
  computeEfficientFrontier,
  optimizePortfolio,
  type AnchorProjection,
  type EfficientFrontierResponse,
  type PortfolioOptimizationResponse,
  type PortfolioSolver,
} from '@/lib/api/portfolio';

export interface UsePortfolioInput {
  anchors: AnchorProjection[];
  budgetEur: number;
  riskAversion: number;
  correlationRho: number;
  solver: PortfolioSolver;
  frontierSampleCount: number;
  frontierMin: number;
  frontierMax: number;
}

export interface UsePortfolioState {
  optimization: PortfolioOptimizationResponse | null;
  frontier: EfficientFrontierResponse | null;
  loading: boolean;
  error: string | null;
  lastInput: UsePortfolioInput | null;
}

const INITIAL: UsePortfolioState = {
  optimization: null,
  frontier: null,
  loading: false,
  error: null,
  lastInput: null,
};

/**
 * Hook that orchestrates a single portfolio analysis: it fires both the
 * `/optimize` and `/efficient-frontier` endpoints in parallel and surfaces
 * the combined state. Returns a `run(input)` callback the page invokes when
 * the user clicks "Run optimization".
 *
 * Errors propagate through `error` (string). When `optimization.status` is
 * "empty" the backend rejected the inputs at the anchor-extraction stage
 * (no projectable anchors) — the page renders an explanatory empty state.
 */
export function usePortfolioOptimization() {
  const [state, setState] = useState<UsePortfolioState>(INITIAL);

  const run = useCallback(async (input: UsePortfolioInput) => {
    setState((prev) => ({ ...prev, loading: true, error: null, lastInput: input }));
    try {
      const [optimization, frontier] = await Promise.all([
        optimizePortfolio({
          anchor_projections: input.anchors,
          budget_eur: input.budgetEur,
          risk_aversion: input.riskAversion,
          correlation_rho: input.correlationRho,
          solver: input.solver,
        }),
        computeEfficientFrontier({
          anchor_projections: input.anchors,
          budget_eur: input.budgetEur,
          correlation_rho: input.correlationRho,
          risk_aversion_min: input.frontierMin,
          risk_aversion_max: input.frontierMax,
          sample_count: input.frontierSampleCount,
        }),
      ]);
      setState({
        optimization,
        frontier,
        loading: false,
        error: null,
        lastInput: input,
      });
      return { optimization, frontier };
    } catch (err) {
      const message = toErrorMessage(err, 'Could not run portfolio optimization');
      setState((prev) => ({
        ...prev,
        loading: false,
        error: message,
      }));
      return null;
    }
  }, []);

  const reset = useCallback(() => setState(INITIAL), []);

  return { ...state, run, reset };
}
