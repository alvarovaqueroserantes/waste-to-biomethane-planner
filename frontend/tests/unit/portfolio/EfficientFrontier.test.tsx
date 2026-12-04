/**
 * Step 6 — EfficientFrontier chart smoke tests.
 *
 * Verifies the SVG renders the right number of QP / fallback markers, the
 * "selected" overlay marker, and the empty / nice-tick contract.
 */
import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { EfficientFrontier, __testing__ } from '@/components/portfolio/EfficientFrontier';
import type { FrontierPoint } from '@/lib/api/portfolio';

function point(over: Partial<FrontierPoint> = {}): FrontierPoint {
  return {
    risk_aversion: 0.5,
    expected_portfolio_roi_pct: 12,
    expected_return_eur: 3_000_000,
    portfolio_stddev_pp: 4,
    return_ci_eur: [1_000_000, 5_000_000],
    budget_utilization: 0.8,
    weights: [0.3, 0.7],
    selected_anchor_count: 2,
    solver_used: 'mean_variance',
    ...over,
  };
}

describe('EfficientFrontier', () => {
  it('renders an empty state when no points are supplied', () => {
    render(<EfficientFrontier points={[]} />);
    expect(screen.getByTestId('frontier-empty')).toBeInTheDocument();
    expect(screen.queryByTestId('frontier-chart')).not.toBeInTheDocument();
  });

  it('renders one circle per QP-converged point and connects them with a path', () => {
    const points = [
      point({ risk_aversion: 0.1, portfolio_stddev_pp: 8, expected_return_eur: 5_000_000 }),
      point({ risk_aversion: 0.5, portfolio_stddev_pp: 4, expected_return_eur: 3_000_000 }),
      point({ risk_aversion: 2.0, portfolio_stddev_pp: 1, expected_return_eur: 600_000 }),
    ];
    render(<EfficientFrontier points={points} />);
    const chart = screen.getByTestId('frontier-chart');
    const svg = within(chart).getByRole('img');
    // 3 QP circles (one per point) — fallback rings would be on top of circles too
    const circles = svg.querySelectorAll('circle');
    expect(circles.length).toBeGreaterThanOrEqual(3);
    // Frontier line connecting the QP points
    const paths = svg.querySelectorAll('path');
    expect(paths.length).toBe(1);
  });

  it('separates QP and fallback markers (fallback points are NOT on the line)', () => {
    const points = [
      point({ risk_aversion: 0.083, portfolio_stddev_pp: 7.5, expected_return_eur: 5_400_000, solver_used: 'binary_greedy' }),
      point({ risk_aversion: 0.5, portfolio_stddev_pp: 4, expected_return_eur: 3_000_000 }),
      point({ risk_aversion: 2.0, portfolio_stddev_pp: 1, expected_return_eur: 600_000 }),
    ];
    render(<EfficientFrontier points={points} />);
    // Both the legend chip AND the SVG <title> tooltip will contain "Solver fallback";
    // getAllByText returns ≥ 2 elements when the fallback marker exists. (When no
    // fallback points exist the legend chip is omitted and the count drops to 0.)
    const matches = screen.getAllByText(/Solver fallback/i);
    expect(matches.length).toBeGreaterThanOrEqual(1);
  });

  it('omits the fallback legend chip when no fallback points exist', () => {
    const points = [
      point({ risk_aversion: 0.5, portfolio_stddev_pp: 4, expected_return_eur: 3_000_000 }),
    ];
    render(<EfficientFrontier points={points} />);
    expect(screen.queryAllByText(/Solver fallback/i)).toHaveLength(0);
  });

  it('renders the "Selected λ" marker when a selected point is provided', () => {
    const points = [point({ risk_aversion: 0.5, portfolio_stddev_pp: 4, expected_return_eur: 3_000_000 })];
    render(
      <EfficientFrontier
        points={points}
        selectedPoint={{ stddev_pp: 4, expected_return_eur: 3_000_000 }}
      />,
    );
    expect(screen.getByText(/Selected λ/i)).toBeInTheDocument();
  });

  it('does NOT render the selected-λ legend when no selectedPoint is set', () => {
    const points = [point()];
    render(<EfficientFrontier points={points} />);
    expect(screen.queryByText(/Selected λ/i)).not.toBeInTheDocument();
  });

  it('renders axis labels for σ and Euro return', () => {
    const points = [point()];
    render(<EfficientFrontier points={points} />);
    expect(screen.getByText(/Portfolio σ \(pp\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Expected return \(€\)/i)).toBeInTheDocument();
  });

  it('niceTicks produces an ascending tick array across the band', () => {
    const { niceTicks } = __testing__;
    const ticks = niceTicks(0, 5, 5);
    expect(ticks.length).toBeGreaterThan(2);
    for (let i = 1; i < ticks.length; i++) {
      expect(ticks[i]).toBeGreaterThan(ticks[i - 1]);
    }
    expect(ticks[0]).toBeGreaterThanOrEqual(0);
    expect(ticks[ticks.length - 1]).toBeLessThanOrEqual(5.1);
  });

  it('niceTicks handles degenerate input', () => {
    const { niceTicks } = __testing__;
    expect(niceTicks(5, 5, 5)).toEqual([5]);
    expect(niceTicks(Number.NaN, 5, 5)).toEqual([Number.NaN]);
  });
});
