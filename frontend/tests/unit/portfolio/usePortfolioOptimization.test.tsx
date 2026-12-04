/**
 * Step 6 — usePortfolioOptimization hook smoke tests.
 *
 * Verifies the hook fires both endpoints, surfaces combined state, and
 * propagates errors. Uses a stubbed `fetch` so we don't hit the BFF.
 */
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { usePortfolioOptimization } from '@/hooks/usePortfolioOptimization';
import type { AnchorProjection } from '@/lib/api/portfolio';

const ANCHORS: AnchorProjection[] = [
  { run_ref: 'a', label: 'A', expected_roi_pct: 14, roi_sigma_pct: 5, capex_eur: 25_000_000 },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const OPTIMIZE_PAYLOAD = {
  status: 'ok' as const,
  input_summary: { source: 'anchor_projections' as const, anchor_count: 1, projectable_anchor_count: 1 },
  portfolio: {
    weights: [1.0],
    allocations_eur: [25_000_000],
    expected_portfolio_roi_pct: 14,
    portfolio_variance_pp2: 25,
    portfolio_stddev_pp: 5,
    expected_return_eur: 3_500_000,
    return_ci_eur: [1_050_000, 5_950_000],
    selected_anchors: ['a'],
    rejected_anchors: [],
    solver_used: 'mean_variance' as const,
    budget_utilization: 0.625,
    diagnostics: { anchor_count: 1, correlation_rho: 0.25, risk_aversion: 0.5, per_anchor: [] },
  },
  persisted_artifact: null,
};

const FRONTIER_PAYLOAD = {
  status: 'ok' as const,
  input_summary: { source: 'anchor_projections' as const, anchor_count: 1, projectable_anchor_count: 1 },
  frontier: [
    {
      risk_aversion: 0.1,
      expected_portfolio_roi_pct: 14,
      expected_return_eur: 3_500_000,
      portfolio_stddev_pp: 5,
      return_ci_eur: [1_050_000, 5_950_000],
      budget_utilization: 1.0,
      weights: [1.0],
      selected_anchor_count: 1,
      solver_used: 'mean_variance',
    },
  ],
};

describe('usePortfolioOptimization', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('starts in an idle state', () => {
    const { result } = renderHook(() => usePortfolioOptimization());
    expect(result.current.loading).toBe(false);
    expect(result.current.error).toBeNull();
    expect(result.current.optimization).toBeNull();
    expect(result.current.frontier).toBeNull();
  });

  it('fires both endpoints in parallel and stores combined state on success', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const u = typeof url === 'string' ? url : url.toString();
      if (u.endsWith('/api/portfolio/optimize')) return jsonResponse(OPTIMIZE_PAYLOAD);
      if (u.endsWith('/api/portfolio/efficient-frontier')) return jsonResponse(FRONTIER_PAYLOAD);
      throw new Error(`Unexpected fetch: ${u}`);
    });

    const { result } = renderHook(() => usePortfolioOptimization());
    await act(async () => {
      await result.current.run({
        anchors: ANCHORS,
        budgetEur: 40_000_000,
        riskAversion: 0.5,
        correlationRho: 0.25,
        solver: 'mean_variance',
        frontierSampleCount: 5,
        frontierMin: 0.05,
        frontierMax: 5.0,
      });
    });

    expect(fetchSpy).toHaveBeenCalledTimes(2);
    expect(result.current.optimization?.portfolio?.solver_used).toBe('mean_variance');
    expect(result.current.frontier?.frontier).toHaveLength(1);
    expect(result.current.error).toBeNull();
    expect(result.current.loading).toBe(false);
    expect(result.current.lastInput?.anchors).toEqual(ANCHORS);
  });

  it('surfaces a friendly error message when the backend returns 400', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
      jsonResponse({ detail: 'Exactly one of `sweep_payload` or `anchor_projections`…' }, 400),
    );

    const { result } = renderHook(() => usePortfolioOptimization());
    await act(async () => {
      await result.current.run({
        anchors: ANCHORS,
        budgetEur: 40_000_000,
        riskAversion: 0.5,
        correlationRho: 0.25,
        solver: 'mean_variance',
        frontierSampleCount: 5,
        frontierMin: 0.05,
        frontierMax: 5.0,
      });
    });

    expect(result.current.optimization).toBeNull();
    expect(result.current.error).toMatch(/Exactly one of/);
    expect(result.current.loading).toBe(false);
  });

  it('reset() returns the hook to its idle state', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const u = typeof url === 'string' ? url : url.toString();
      if (u.endsWith('/api/portfolio/optimize')) return jsonResponse(OPTIMIZE_PAYLOAD);
      return jsonResponse(FRONTIER_PAYLOAD);
    });

    const { result } = renderHook(() => usePortfolioOptimization());
    await act(async () => {
      await result.current.run({
        anchors: ANCHORS,
        budgetEur: 40_000_000,
        riskAversion: 0.5,
        correlationRho: 0.25,
        solver: 'mean_variance',
        frontierSampleCount: 5,
        frontierMin: 0.05,
        frontierMax: 5.0,
      });
    });
    await waitFor(() => expect(result.current.optimization).not.toBeNull());

    act(() => result.current.reset());
    expect(result.current.optimization).toBeNull();
    expect(result.current.frontier).toBeNull();
    expect(result.current.lastInput).toBeNull();
  });
});
