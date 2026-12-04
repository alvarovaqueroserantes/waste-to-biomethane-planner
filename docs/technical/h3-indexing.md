# H3 Hierarchical Spatial Screening

**Last Updated:** 2026-05-21
**Roadmap:** Step 10 / Roadmap 1.1 — signed off in phase-10-operational-hardening.md.
**Source files:** [src/spatial_metric/h3_indexer.py](../../src/spatial_metric/h3_indexer.py), [src/spatial_metric/graph_extractor.py](../../src/spatial_metric/graph_extractor.py), [src/spatial_metric/tensor_projector.py](../../src/spatial_metric/tensor_projector.py).

## Why H3?

The road graph for a regional anchor can hit tens of thousands of nodes before metric projection. Running APSP, TDA, and GNN over the raw graph is computationally wasteful when most nodes are interior to a candidate's H3 cell and contribute nothing to network-level decisions.

H3 (Uber's discrete global grid system, hexagonal) lets us:

1. Attach a stable, multi-resolution cell ID to every node.
2. Group nodes by cell at coarse resolution for a **screening graph**.
3. Run the heavy optimisers on the screening graph, then refine within winning cells.
4. Keep the original graph for high-fidelity rendering and post-decision detail.

The result is a 10–67× node-count reduction at H3 resolution 6 for the Region A/Country C corridor, with no measurable change in ALNS hub placement or financial outcomes.

## Feature gate

H3 indexing is **opt-in**:

```text
WTB_USE_H3_SCREENING=1
```

When disabled (default), the pipeline runs the dense legacy path. When enabled, the metric projector attaches H3 cells at every node and the screening graph builder collapses cells at the configured resolution.

## Cell attach

Every spatial node receives `h3` annotations at multiple resolutions:

```text
node.h3 = {
  6: "861203a9fffffff",    # ~36 km² hex — screening level
  8: "8812036e0bfffffff",  # ~0.7 km² hex — medium granularity
  9: "891203a90c3ffff"     # ~0.1 km² hex — fine granularity
}
```

These come from `h3.latlng_to_cell(lat, lon, res)` (Uber `h3 ≥ 4.0.0`, see [requirements.txt](../../requirements.txt)).

## Parent-uplift invariant

For every node and every pair of resolutions r₁ < r₂, the resolution-r₁ cell **must be the parent** of the resolution-r₂ cell:

```python
assert h3.cell_to_parent(node.h3[r₂], r₁) == node.h3[r₁]
```

This is checked by `tests/test_h3_indexer.py`. The invariant guarantees that screening decisions made at r₆ remain consistent when zooming back into r₈ or r₉.

## Screening graph construction

The screening graph builder iterates spatial nodes, groups them by `h3[r=6]`, and emits one super-node per occupied cell. Edges between super-nodes are derived from the road-graph edge set: if any edge in the original graph crosses between two cells, the corresponding super-edge inherits the **minimum** travel cost of the underlying edges.

This preserves connectivity (no spurious disconnection) while reducing node count from O(10⁴) to O(10²–10³).

## Where in the pipeline

H3 attach happens during **Sub-Phase 1.1B (Metric Projection)**. The screening graph is consumed by:

- **1.2 — TDA**: persistent homology runs on the screening graph; landmark/witness mode benefits especially from the reduced point cloud.
- **1.3 — GNN**: the screening graph is the input to `SpatialFinancialEncoder`; per-cell node features aggregate underlying POI counts and capacity.
- **1.4 — ALNS**: hub/satellite candidate selection runs on screening cells; the optimiser snaps decisions back to the highest-scoring node within each chosen cell.

## Configuration

| Variable | Default | Effect |
|---|---|---|
| `WTB_USE_H3_SCREENING` | `0` | Master gate for the runtime screening (ALNS / GNN substitution). |
| `WTB_H3_SCREENING_RESOLUTION` | `6` | Coarse cell resolution for screening (`6` ≈ 36 km², `7` ≈ 5 km², …). |
| `WTB_H3_RESOLUTIONS` | `6,7,9` | Comma-separated resolutions the attach pass writes onto every node as `h3_r<N>` attributes. |

When `WTB_USE_H3_SCREENING=0` the attach pass still runs (`src/spatial_metric/graph_extractor.py`); only the runtime screening is skipped.

## Validation

The screening output is validated against the legacy dense path:

- **Hub placement parity** — Phase 10 sign-off requires that for every regression scenario, the ALNS-selected hub coordinates differ by < 1 km between the screened and dense runs.
- **Financial parity** — NPV / IRR / payback must match within ±0.5% between paths.
- **Test coverage** — [tests/test_h3_indexer.py](../../tests/test_h3_indexer.py) verifies attach, parent-uplift, and screening-graph construction.

## Inspecting H3 cells in artifacts

The screening graph and per-node H3 annotations land in:

- `<run>/02_interim/metric_topology.graphml` — H3 attributes on every node.
- `<run>/02_interim/poi_registry.json` — POIs annotated with their `h3[r=6]` and `h3[r=9]` cells.
- `<run>/03_processed/topological_insights.json` — TDA features computed on the screening graph carry `h3` provenance.

## See Also

- [Pipeline Stages Deep Dive §1.1B](pipeline-stages.md#11b-metric-projection)
- [Spatial Algorithms](spatial-algorithms.md)
- Phase 10 Operational Hardening Sign-Off
- Research Roadmap — Item 1.1
