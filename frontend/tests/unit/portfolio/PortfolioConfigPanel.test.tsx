/**
 * Step 6 — PortfolioConfigPanel smoke tests.
 *
 * Verifies the panel renders anchor rows, propagates edits, disables the
 * Run button under invalid input, and triggers callbacks.
 */
import { describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import {
  PortfolioConfigPanel,
  type PortfolioConfigState,
} from '@/components/portfolio/PortfolioConfigPanel';

const BASE: PortfolioConfigState = {
  anchors: [
    { run_ref: 'a', label: 'A', expected_roi_pct: 14, roi_sigma_pct: 5, capex_eur: 25_000_000 },
  ],
  budgetEur: 40_000_000,
  riskAversion: 0.5,
  correlationRho: 0.25,
  solver: 'mean_variance',
  frontierSampleCount: 20,
  frontierMin: 0.05,
  frontierMax: 5.0,
};

describe('PortfolioConfigPanel', () => {
  it('renders anchor count and Run button', () => {
    render(<PortfolioConfigPanel value={BASE} onChange={() => undefined} onRun={() => undefined} loading={false} />);
    expect(screen.getByText(/Anchor projections \(1\)/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Run optimization/i })).toBeEnabled();
  });

  it('disables the Run button when there are no anchors', () => {
    render(
      <PortfolioConfigPanel
        value={{ ...BASE, anchors: [] }}
        onChange={() => undefined}
        onRun={() => undefined}
        loading={false}
      />,
    );
    expect(screen.getByRole('button', { name: /Run optimization/i })).toBeDisabled();
  });

  it('disables the Run button when budget is zero', () => {
    render(
      <PortfolioConfigPanel
        value={{ ...BASE, budgetEur: 0 }}
        onChange={() => undefined}
        onRun={() => undefined}
        loading={false}
      />,
    );
    expect(screen.getByRole('button', { name: /Run optimization/i })).toBeDisabled();
  });

  it('fires onRun when the button is clicked', () => {
    const onRun = vi.fn();
    render(<PortfolioConfigPanel value={BASE} onChange={() => undefined} onRun={onRun} loading={false} />);
    fireEvent.click(screen.getByRole('button', { name: /Run optimization/i }));
    expect(onRun).toHaveBeenCalledTimes(1);
  });

  it('adds an anchor when the Add button is clicked', () => {
    const onChange = vi.fn();
    render(<PortfolioConfigPanel value={BASE} onChange={onChange} onRun={() => undefined} loading={false} />);
    fireEvent.click(screen.getByRole('button', { name: /Add anchor/i }));
    expect(onChange).toHaveBeenCalledTimes(1);
    const next = onChange.mock.calls[0][0] as PortfolioConfigState;
    expect(next.anchors).toHaveLength(2);
  });

  it('loads the sample anchors when "Load samples" is clicked', () => {
    const onChange = vi.fn();
    render(
      <PortfolioConfigPanel
        value={{ ...BASE, anchors: [] }}
        onChange={onChange}
        onRun={() => undefined}
        loading={false}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: /Load samples/i }));
    const next = onChange.mock.calls[0][0] as PortfolioConfigState;
    expect(next.anchors.length).toBeGreaterThanOrEqual(3);
  });

  it('shows "Optimizing…" when loading is true', () => {
    render(<PortfolioConfigPanel value={BASE} onChange={() => undefined} onRun={() => undefined} loading />);
    expect(screen.getByRole('button', { name: /Optimizing…/i })).toBeDisabled();
  });
});
