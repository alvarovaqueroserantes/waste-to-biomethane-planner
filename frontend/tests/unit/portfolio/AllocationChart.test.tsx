/**
 * Step 6 — AllocationChart smoke tests (roadmap 5.3 frontend).
 *
 * Verifies the horizontal-bar allocation visualization renders correctly across
 * happy / empty / fallback paths.
 */
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { AllocationChart, __testing__ } from '@/components/portfolio/AllocationChart';
import type { PortfolioResult } from '@/lib/api/portfolio';

const SAMPLE: PortfolioResult = {
  weights: [0.4, 0.12, 1.0],
  allocations_eur: [10_000_000, 2_160_000, 12_000_000],
  expected_portfolio_roi_pct: 11.74,
  portfolio_variance_pp2: 13.84,
  portfolio_stddev_pp: 3.72,
  expected_return_eur: 2_835_200,
  return_ci_eur: [1_073_577, 4_596_823],
  selected_anchors: ['a', 'b', 'c'],
  rejected_anchors: [],
  solver_used: 'mean_variance',
  budget_utilization: 0.604,
  diagnostics: {
    anchor_count: 3,
    correlation_rho: 0.25,
    risk_aversion: 0.5,
    per_anchor: [
      { run_ref: 'a', label: 'CityK', expected_roi_pct: 14, roi_sigma_pct: 5, capex_eur: 25_000_000, weight: 0.4, allocation_eur: 10_000_000 },
      { run_ref: 'b', label: 'CityF', expected_roi_pct: 22, roi_sigma_pct: 10, capex_eur: 18_000_000, weight: 0.12, allocation_eur: 2_160_000 },
      { run_ref: 'c', label: 'CityE', expected_roi_pct: 8, roi_sigma_pct: 2, capex_eur: 12_000_000, weight: 1.0, allocation_eur: 12_000_000 },
    ],
  },
};

describe('AllocationChart', () => {
  it('renders one row per anchor with label and run_ref', () => {
    render(<AllocationChart portfolio={SAMPLE} />);
    expect(screen.getByText('CityK')).toBeInTheDocument();
    expect(screen.getByText('CityF')).toBeInTheDocument();
    expect(screen.getByText('CityE')).toBeInTheDocument();
    expect(screen.getByText('a')).toBeInTheDocument();
    expect(screen.getByText('b')).toBeInTheDocument();
    expect(screen.getByText('c')).toBeInTheDocument();
  });

  it('renders allocation amounts formatted in euros', () => {
    render(<AllocationChart portfolio={SAMPLE} />);
    expect(screen.getByText('€10.00M')).toBeInTheDocument();
    expect(screen.getByText('€2.16M')).toBeInTheDocument();
    expect(screen.getByText('€12.00M')).toBeInTheDocument();
  });

  it('shows formatted percentages, μ, and σ alongside each bar', () => {
    render(<AllocationChart portfolio={SAMPLE} />);
    // Match the combined per-row caption "40.0% · μ 14.0% · σ 5.0pp" et al.
    expect(screen.getByText(/40\.0%.*μ 14\.0%.*σ 5\.0pp/)).toBeInTheDocument();
    expect(screen.getByText(/100\.0%.*μ 8\.0%.*σ 2\.0pp/)).toBeInTheDocument();
  });

  it('renders an empty state when no anchors are provided', () => {
    const empty: PortfolioResult = {
      ...SAMPLE,
      diagnostics: { ...SAMPLE.diagnostics, per_anchor: [] },
    };
    render(<AllocationChart portfolio={empty} />);
    expect(screen.getByTestId('allocation-empty')).toBeInTheDocument();
    expect(screen.queryByTestId('allocation-chart')).not.toBeInTheDocument();
  });

  it('renders the chart container in the happy path', () => {
    render(<AllocationChart portfolio={SAMPLE} />);
    expect(screen.getByTestId('allocation-chart')).toBeInTheDocument();
  });

  it('formats euros across decade boundaries', () => {
    const { fmtEur } = __testing__;
    expect(fmtEur(999)).toBe('€999');
    expect(fmtEur(1_500)).toBe('€1.5K');
    expect(fmtEur(2_500_000)).toBe('€2.50M');
    expect(fmtEur(1_200_000_000)).toBe('€1.20B');
    expect(fmtEur(Number.NaN)).toBe('€—');
  });
});
