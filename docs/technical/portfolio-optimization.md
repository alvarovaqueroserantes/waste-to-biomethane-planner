# Portfolio Optimisation

**Last Updated:** 2026-05-21
**Roadmap:** Step 5 / Roadmap 5.3 — backend signed off in phase-08-active-learning.md family; UI shipped at `/site?mode=portfolio`.
**Source files:** [src/heuristics/portfolio_optimizer.py](../../src/heuristics/portfolio_optimizer.py), [src/api/portfolio_service.py](../../src/api/portfolio_service.py), [frontend/src/components/portfolio/](../../frontend/src/components/portfolio/), [frontend/src/hooks/usePortfolioOptimization.ts](../../frontend/src/hooks/usePortfolioOptimization.ts).

## Why portfolio optimisation belongs here

The Tribunal returns a verdict per anchor. The Portfolio Optimiser is the natural successor: it turns N anchor verdicts into a single capital-allocation decision under a budget constraint, treating per-anchor verdicts as portfolio constituents.

The optimiser has two solvers and an efficient-frontier sweep, plus a Decision Room cockpit (`/portfolio` → permanent redirect to `/site?mode=portfolio`).

## Anchor projection

Each anchor enters the optimiser as an `AnchorProjection`:

```text
run_ref           "20260504T091913Z"
label             "Region A Example Site"
expected_roi_pct  14.2   # mean post-tax ROI (percentage points)
roi_sigma_pct      4.1   # std dev of post-tax ROI (pp)
capex_eur     12500000   # mid-point CAPEX (€)
```

The optimiser library exposes two adapters:

- `anchor_projection_from_sweep_entry(entry)` — extracts a projection from a `sweep_multi_anchor` envelope.
- `projections_from_sweep_result(payload)` — batch over the full envelope.

Or a caller can submit `AnchorProjectionDTO[]` directly; the `/portfolio` page uses this path because the cockpit assembles projections from the user's selected runs.

## Solvers

### Mean-variance (Markowitz QP)

The default. Maximises `mean - λ · variance` for risk-aversion `λ ∈ [0, ∞)`:

```text
maximise  Σ wᵢ μᵢ - λ · wᵀ Σ w
subject to:
  Σ wᵢ ≤ 1
  Σ wᵢ · capexᵢ ≤ budget
  wᵢ ≥ 0  (and wᵢ ≤ 1 when allow_partial=true)
```

Σ is constructed from per-anchor σᵢ and a single off-diagonal correlation prior ρ = `correlation_rho` (default 0.2). This is a deliberate simplification: we do not estimate full pairwise correlations from sparse history.

Implementation: scipy `minimize(method="SLSQP")`. On SLSQP failure (e.g. infeasible constraints), the service falls back to **binary greedy** and reports `solver_used="binary_greedy"` on the result.

### Binary greedy

Integer build/skip. Sorts anchors by Sharpe-like ratio `(μ - ρ_market) / σ`, walks the list, builds an anchor if its CAPEX fits the remaining budget. Returns weights in {0, 1}.

Use this when the operator needs a clean go/no-go decision rather than a partial-build portfolio.

## Efficient frontier

`POST /api/v1/portfolio/efficient-frontier` sweeps a **log-spaced** grid of risk-aversion values (e.g. `λ ∈ {0.01, 0.03, 0.1, 0.3, 1, 3, 10}`), runs `optimize_portfolio` at each, and returns one point per grid value:

```json
{
  "points": [
    {"lambda": 0.01, "expected_return": 0.131, "stddev": 0.052, "solver_used": "mean_variance", "weights": {...}},
    {"lambda": 0.10, "expected_return": 0.124, "stddev": 0.041, "solver_used": "mean_variance", "weights": {...}},
    {"lambda": 1.00, "expected_return": 0.087, "stddev": 0.022, "solver_used": "mean_variance", "weights": {...}}
  ]
}
```

`solver_used` is exposed **per point** so a frontier built from mixed SLSQP / greedy results remains auditable. The frontend EffortFrontier chart shows a small badge on greedy-fallback points.

## API surface

| Endpoint | Body |
|---|---|
| `POST /api/v1/portfolio/optimize` | `PortfolioOptimizationRequest` |
| `POST /api/v1/portfolio/efficient-frontier` | `PortfolioFrontierRequest` |

Both are also exposed through the Next.js BFF (`/api/portfolio/optimize`, `/api/portfolio/efficient-frontier`).

**Request validation:** `PortfolioOptimizationRequest._exactly_one_input` enforces that exactly one of `sweep_payload` and `anchor_projections` is supplied (model_validator).

**Persistence:** when `persist_to_run = {city_slug, run_ref}` is set, the result is written to `<run_dir>/04_agentic/portfolio_optimization.json`. The Decision Room artifact list picks this up automatically.

## Frontend cockpit

The Portfolio Cockpit lives at `/site?mode=portfolio`. Components:

| Component | Role |
|---|---|
| `PortfolioConfigPanel.tsx` | Inputs — budget, risk aversion, solver, `correlation_rho`, `allow_partial` |
| `EfficientFrontier.tsx` | Frontier curve (risk vs return) with per-point solver badge |
| `AllocationChart.tsx` | Capital allocation per anchor (pie + bar) |
| `usePortfolioOptimization()` | Orchestrates `optimize` + `efficient-frontier` in parallel; exposes `loading`, `error`, `optimization`, `frontier` |

The cockpit lives on the same `SiteShell` as the Decision Room — selection, the executive sidebar, and the artifact list are shared. The `?mode=portfolio` URL param drives which slot content renders.

`/portfolio` itself is a `permanentRedirect('/site?mode=portfolio')` for stable external links.

## Validation & tests

- [tests/test_portfolio_optimizer.py](../../tests/test_portfolio_optimizer.py) — solver correctness, SLSQP → greedy fallback path.
- [tests/test_portfolio_api.py](../../tests/test_portfolio_api.py) — request validation, persistence, efficient-frontier.
- Frontend unit tests under [frontend/tests/unit/portfolio/](../../frontend/tests/unit/portfolio/).

## Design notes

- **Library separation.** All business logic lives in `src/heuristics/portfolio_optimizer.py` (pure). The FastAPI module is a thin DTO + persistence layer so the optimiser stays reusable from the CLI, MCP, and notebooks.
- **Single correlation prior** (instead of full Σ estimation) — a defensible choice given how little cross-run history exists at PoC scale. Future work: per-pair correlations once 20+ runs land per country.
- **SLSQP fallback discipline** — surface `solver_used` on every output so downstream consumers can flag fallback-driven decisions instead of trusting all points equally.

## See Also

- [API Reference §3 — Portfolio Optimisation](../api/api-reference.md#3-portfolio-optimisation-)
- [Pipeline Stages Deep Dive §1.5](pipeline-stages.md#15-business-case--dcf) — projections that feed the optimiser
- [Capabilities §1.3](capabilities.md#13-optimisation--site-selection)
- Research Roadmap — Item 5.3
