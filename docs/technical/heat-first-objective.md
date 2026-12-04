# Heat-First Objective Mode (W11)

**Last Updated:** 2026-05-25
**Source files:** [src/heuristics/site_selector.py](../../src/heuristics/site_selector.py), [src/business_case/heat_consumer_registry.py](../../src/business_case/heat_consumer_registry.py), [config/discovery_keywords/heat_consumer.yaml](../../config/discovery_keywords/heat_consumer.yaml).

## Motivation

The legacy site selector anchors near **feedstock density**: pick a centroid where palm-oil-mill effluent / poultry / food-waste sources cluster. That maximises supply-side proximity but ignores the demand side. For markets where the bottleneck is finding heat **off-takers** (industrial parks, district-heat consumers, drying plants), the optimal hub is the one closest to **demand**.

W11 reverses the objective. `--objective-mode heat_first` makes the SiteSelector anchor near heat-consumer clusters; the supply side is solved as a downstream constraint instead of a primary driver.

## Three modes

| Mode | Anchor | Optimises | When to use |
|---|---|---|---|
| `feedstock_first` (legacy) | Near feedstock cluster centroid | Σ feedstock priority-score × proximity | Supply-bound markets (e.g. Region A — POME is abundant) |
| `heat_first` (new) | Near heat-consumer cluster centroid | Σ heat-demand match × proximity | Demand-bound markets (e.g. European industrial parks) |
| `balanced` (default) | Pareto frontier of supply + demand | Weighted sum (0.5 supply + 0.5 demand) | Mixed markets / exploration phase |

CLI: `--objective-mode {feedstock_first,heat_first,balanced}`.

Deployment manifest: `objective_mode: heat_first`.

**Status:** `src/pipeline_orchestrator.py` parses the mode (CLI first, then the manifest) and `src/agentic_layer/services/input_validator.py` warns when a non-`feedstock_first` mode has no `thermodynamics/` inputs, but `src/heuristics/site_selector.py` does not read the mode yet.

## Heat-Consumer Registry

`src/business_case/heat_consumer_registry.py` reduces the heat-consumer candidates (`category` or `optimizer_category` equal to `heat_consumer`; discovery keywords in [config/discovery_keywords/heat_consumer.yaml](../../config/discovery_keywords/heat_consumer.yaml)) around a hub coordinate to a `HeatConsumerCluster`: the nearest consumer and the MWh-weighted centroid of the consumers within `cluster_radius_km` (default 12 km). Demand is `annual_thermal_mwh`, else `peak_demand_kw` × 4,000 h.

## Anchor score

`heat_anchor_score()` turns a cluster into a sampling weight `α × normalised_size × exp(-d_centroid / decay_km)` (defaults `alpha=0.35`, `decay_km=8`, `cluster_size_norm=5`). Its docstring targets ALNS candidate seeding; the site selector does not call it yet, and no environment variable tunes it. `objective_mode_from_env()` reads `WTB_OBJECTIVE_MODE`.

## Caveat — current heat coverage gap

As Deliverable 4 documented (22 May final report, §7 caveat 3, in docs-vault), heat-offset revenue was essentially zero (<0.1% of total) across all four Region A sites. The model is *looking* for heat-demand neighbours but isn't finding viable matches near the chosen feedstock-rich anchors. Two paths were proposed:

1. **Re-run in `heat_first` mode** — the anchor itself moves toward heat-consumer clusters, surfacing nearby feedstock as the secondary problem.
2. **Provide operator CSV overrides** — local heat-demand data outside SiteScout's reach.

Neither is wired into the site selector yet (see Status above).

## Tests

- [tests/test_heat_consumer_registry.py](../../tests/test_heat_consumer_registry.py) — cluster context, anchor score, `objective_mode_from_env()`.

## See Also

- [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md)
- [Discovery Keywords](discovery-keywords.md) — the `heat_consumer.yaml` category
- [Business-Case Overlays](business-case-overlays.md) — financing / CAPEX overlays
- [Pipeline Stages §1.4](pipeline-stages.md) — ALNS optimisation
