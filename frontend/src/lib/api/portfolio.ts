import { fetchJson } from './errors';

// ── Request DTOs ────────────────────────────────────────────────────────────

export interface AnchorProjection {
  run_ref: string;
  expected_roi_pct: number;
  roi_sigma_pct: number;
  capex_eur: number;
  label?: string;
}

export type PortfolioSolver = 'mean_variance' | 'binary_greedy';

export interface PortfolioOptimizationRequest {
  // Provide EITHER anchor_projections OR sweep_payload — the backend enforces this.
  anchor_projections?: AnchorProjection[];
  sweep_payload?: Record<string, unknown>;
  budget_eur: number;
  risk_aversion?: number;
  correlation_rho?: number;
  solver?: PortfolioSolver;
  allow_partial?: boolean;
  persist_to_run?: { city_slug: string; run_ref: string };
}

export interface EfficientFrontierRequest {
  anchor_projections?: AnchorProjection[];
  sweep_payload?: Record<string, unknown>;
  budget_eur: number;
  correlation_rho?: number;
  risk_aversion_min?: number;
  risk_aversion_max?: number;
  sample_count?: number;
}

// ── Response DTOs ───────────────────────────────────────────────────────────

export interface AnchorAllocationDetail {
  run_ref: string;
  label: string;
  expected_roi_pct: number;
  roi_sigma_pct: number;
  capex_eur: number;
  weight: number;
  allocation_eur: number;
}

export interface PortfolioResult {
  weights: number[];
  allocations_eur: number[];
  expected_portfolio_roi_pct: number;
  portfolio_variance_pp2: number;
  portfolio_stddev_pp: number;
  expected_return_eur: number;
  return_ci_eur: [number, number];
  selected_anchors: string[];
  rejected_anchors: string[];
  solver_used: PortfolioSolver;
  budget_utilization: number;
  diagnostics: {
    anchor_count: number;
    correlation_rho: number;
    risk_aversion: number;
    per_anchor: AnchorAllocationDetail[];
    [k: string]: unknown;
  };
}

export interface PortfolioOptimizationResponse {
  status: 'ok' | 'empty';
  input_summary: {
    source: 'sweep_payload' | 'anchor_projections';
    anchor_count: number;
    succeeded_count?: number;
    failed_count?: number;
    projectable_anchor_count: number;
  };
  portfolio: PortfolioResult | null;
  config?: {
    budget_eur: number;
    risk_aversion: number;
    correlation_rho: number;
    solver: PortfolioSolver;
    allow_partial: boolean;
  };
  persisted_artifact: string | null;
  reason?: string;
}

export interface FrontierPoint {
  risk_aversion: number;
  expected_portfolio_roi_pct: number;
  expected_return_eur: number;
  portfolio_stddev_pp: number;
  return_ci_eur: [number, number];
  budget_utilization: number;
  weights: number[];
  selected_anchor_count: number;
  solver_used: PortfolioSolver;
}

export interface EfficientFrontierResponse {
  status: 'ok' | 'empty';
  input_summary: PortfolioOptimizationResponse['input_summary'];
  frontier: FrontierPoint[];
  anchors?: { run_ref: string; label: string; capex_eur: number }[];
  reason?: string;
}

// ── Client wrappers ─────────────────────────────────────────────────────────

export async function optimizePortfolio(
  request: PortfolioOptimizationRequest,
): Promise<PortfolioOptimizationResponse> {
  return fetchJson<PortfolioOptimizationResponse>(
    '/api/portfolio/optimize',
    {
      method: 'POST',
      body: JSON.stringify(request),
    },
    'Could not run portfolio optimization',
  );
}

export async function computeEfficientFrontier(
  request: EfficientFrontierRequest,
): Promise<EfficientFrontierResponse> {
  return fetchJson<EfficientFrontierResponse>(
    '/api/portfolio/efficient-frontier',
    {
      method: 'POST',
      body: JSON.stringify(request),
    },
    'Could not compute efficient frontier',
  );
}
