# Biomethane Planner — Pipeline Stages Deep Dive

**Last Updated:** 2026-05-25
**Audience:** engineers, algorithm designers, technical reviewers.
**Source:** [src/pipeline_orchestrator.py](../../src/pipeline_orchestrator.py) (533 LOC) — invoked by [`SpatialIntelligenceWorkflow`](spatial-intelligence-workflow.md) as Phase 1 (legacy direct invocation is still supported).

This document is the deep dive on each pipeline stage. For shorter orientation, start with [Capabilities](capabilities.md) and [Architecture Overview](../architecture/overview.md). For how Phase 1 composes with Phase 0 (Discovery), the Approval Gate, the Cognitive Circuit Breaker, and Phase 2 (Tribunal), see [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md).

---

## Pipeline Overview

The Phase 1 pipeline processes a geographic region from raw OpenStreetMap data through to an investment-grade facility network plan. It executes six sequential sub-phases, each with deterministic caching, thread-budget management, and a **Cognitive Circuit Breaker** that halts the pipeline if SiteScout upstream failed.

**Entry point:** `python -m src.pipeline_orchestrator`
**Configuration:** `src/config/runtime.py` (RunContext), `src/config/settings.py`
**Output:** `data/scenarios/<city_slug>/runs/<run_ref>/03_processed/site_selection_master_plan.json`

### Stage progress markers

The orchestrator emits progress at canonical milestones (consumed by the SSE pipeline stream — see [streaming-surface.md](streaming-surface.md)):

| Progress % | Marker |
|---|---|
| 0 | Initializing pipeline |
| 10 | Sub-Phase 1.1A completed (topology) |
| 30 | Sub-Phase 1.1B completed (metric projection) |
| 55 | Sub-Phase 1.2 completed (TDA) |
| 75 | Sub-Phase 1.3 completed (GATv2) |
| 75 | Cognitive Circuit Breaker gate |
| — | Sub-Phase 1.4 (ALNS) |
| 90 | Sub-Phase 1.5 completed (business case) |
| 95 | Sub-Phase 1.6 completed (Monte Carlo, optional) |
| 100 | Pipeline completed |

---

## Sub-Phase 1.1A: Topology Extraction

**Module:** [src/spatial_metric/graph_extractor.py](../../src/spatial_metric/graph_extractor.py) — `TopologyExtractor`
**Duration estimate:** 30–120 s (network-dependent)
**Cache:** Content-hash keyed; `reuse` policy skips download on repeat runs.

### What it does

Downloads and processes the road network for the configured bounding box using OSMnx + the Overpass API + optional OSRM. Persists the raw graph as `01_raw/raw_topology.graphml`, attaches per-node elevation, and tracks Overpass endpoint reliability.

### Key operations

1. **Bounding box definition.** Reads from `RunContext.bbox`. For anchored runs, derived from `anchor_site` + `anchor_radius_km`.
2. **OSM network download (multi-mirror Overpass).** Iterates Overpass mirrors with retry/backoff. The last successful endpoint is cached at `cache/overpass/overpass_last_success.txt` so subsequent runs hit a known-good mirror first.
3. **Graph simplification.** OSMnx simplification merges parallel edges and removes redundant nodes.
4. **Coordinate projection.** WGS84 → metric CRS (auto-resolved UTM or `--metric-crs-override EPSG:32648`).
5. **Elevation enrichment (Roadmap 1.3 / Step 11).** Per-node elevation via OpenTopoData. `gradient_profile` is attached to edges for downstream elevation costing.
6. **OSRM dynamic refresh (Roadmap 1.2 / Step 12).** Optional HTTP OSRM adapter with TTL-based tile refresh (`WTB_ROAD_NETWORK_REFRESH_DAYS=7`) and cassette-mode playback for CI.
7. **Persistence.** Writes `01_raw/raw_topology.graphml`, `01_raw/overpass_raw_dump.osm`, and elevation metadata into the run.

### Configuration

| Parameter / env | Default | Description |
|---|---|---|
| `--network-type` | `drive` | OSMnx network type (`drive` / `walk` / `bike` / `all`) |
| `--metric-crs-override` | auto UTM | Force specific CRS (e.g. `EPSG:32648`) |
| `--cache-policy` | `reuse` | `reuse` / `refresh` / `off` |
| `WTB_OVERPASS_DIRECT_ENDPOINT` | `https://lz4.overpass-api.de/api/interpreter` | Primary Overpass mirror |
| `WTB_OVERPASS_FALLBACK_ENDPOINTS` | (built-in mirrors) | Comma-separated additional mirrors |
| `WTB_OVERPASS_HTTP_RETRY_COUNT` | `3` | HTTP retries before failover |
| `WTB_OVERPASS_HTTP_BACKOFF_SECONDS` | `5.0` | Linear back-off between retries |
| `WTB_ROAD_NETWORK_REFRESH_DAYS` | `7` | OSRM tile TTL (days) |
| `WTB_ELEVATION_PENALTY_ALPHA_UP` | `1.0` | Elevation cost knob, uphill |
| `WTB_ELEVATION_PENALTY_ALPHA_DOWN` | `0.7` | Elevation cost knob, downhill |

---

## Sub-Phase 1.1B: Metric Distance Projection

**Module:** [src/spatial_metric/tensor_projector.py](../../src/spatial_metric/tensor_projector.py) — `SpatialTensorProjector`
**Duration estimate:** 1–10 min (graph size, distance backend, H3 screening)
**Cache:** Content-hash keyed on graph topology + POI set.

### What it does

Constructs a metric distance space over the road network. Computes pairwise distances between POI nodes (potential facility sites, feedstock sources, energy gateways) using either the sparse MSSP backend or the dense APSP legacy backend. Constructs the unified `poi_registry.json` and the H3 hierarchical index (when enabled).

### Key operations

1. **POI registry construction.** Merges feedstock sources, energy gateways, population centres, and discovered candidates into `02_interim/poi_registry.json` with semantic categories.
2. **Metric CRS projection.** All coordinates projected to metric space for distance computation.
3. **H3 hierarchical attach (Roadmap 1.1 / Step 10).** Every spatial node receives multi-resolution H3 cell IDs (`r=6` for screening, `r=8/9` for detail). Opt-in via `WTB_USE_H3_SCREENING=1`. See [h3-indexing.md](h3-indexing.md).
4. **Border-friction penalty.** SG/MY cross-border edges are penalised during projection to reflect customs friction.
5. **Distance computation:**
   - **Sparse (default).** MSSP (multi-source shortest path) with landmark sampling. Output: `02_interim/network_distance_bundle.npz`.
   - **Dense (legacy).** Full APSP via Floyd-Warshall. Output: `02_interim/apsp_distance_matrix.npy`. Used for small graphs.
6. **Business context registry.** `02_interim/business_context_registry.json` from client XLSX/CSV/PDF + SiteScout context.
7. **Thermo feedstock registry.** `02_interim/thermo_feedstock_registry.json` linking facilities to thermodynamic properties (POME, poultry, etc.).

### Configuration

| Parameter / env | Default | Description |
|---|---|---|
| `--distance-backend` | `mssp_sparse` | `mssp_sparse` (recommended) or `dense_legacy` |
| `WTB_LANDMARK_FRACTION` | `0.08` | Landmark nodes for sparse MSSP as a fraction of graph nodes |
| `WTB_LANDMARK_MIN` / `WTB_LANDMARK_MAX` | `128` / `1024` | Clamp on the landmark count |
| `WTB_USE_H3_SCREENING` | `0` | Enable H3 hierarchical screening graph (Step 10) |
| `WTB_H3_SCREENING_RESOLUTION` | `6` | Coarse cell resolution for screening (~36 km²) |
| `WTB_H3_RESOLUTIONS` | `6,7,9` | Resolutions attached to every node as `h3_r<N>` attributes |

---

## Sub-Phase 1.2: Topological Data Analysis (TDA)

**Module:** `src/topology/filtration_engine.py` — `WitnessTopologyEngine`  
**Duration estimate:** 30 seconds – 5 minutes (graph density dependent)  
**Cache:** Not separately cached (fast enough to recompute)

### What it does

Applies Topological Data Analysis to the metric distance space. Constructs a witness complex over landmark nodes and computes persistent homology to extract structural features of the feedstock supply network.

### Key operations

1. **Landmark selection:** Samples representative nodes from the POI registry as "landmark" witnesses.
2. **Witness complex construction:** For each point, identifies the closest landmarks. Constructs a simplicial complex that captures topological connectivity.
3. **Persistent homology (via Ripser):** Computes birth/death persistence diagrams.
   - **β₀ (connected components):** How many disconnected supply clusters exist?
   - **β₁ (1-cycles):** Are there supply loops that enable redundant routes?
4. **Feature extraction:**
   - Void radius: spatial gaps in feedstock coverage
   - Network resilience score: robustness to node removal
   - Topological prominence: identifies structurally significant facility locations
5. **Anchor recommendation:** When not in anchored mode, topological prominence guides hub site recommendation.

### Topology modes

| Mode | Description | When to use |
|---|---|---|
| `landmark_witness` | Sparse witness complex (default) | Large graphs; production mode |
| `dense_legacy` | Dense Vietoris-Rips complex | Small graphs; testing; deprecated for large regions |

### Output

`03_processed/topological_insights.json`:
```json
{
  "betti_numbers": { "beta_0": 3, "beta_1": 7 },
  "void_radius_km": 12.4,
  "network_resilience": 0.84,
  "persistence_diagrams": [...],
  "anchor_recommendation": { "node_id": "...", "score": 0.91 }
}
```

---

## Sub-Phase 1.3: Graph Attention (GATv2)

**Module:** [src/neural_graphs/gat_encoder.py](../../src/neural_graphs/gat_encoder.py) — `SpatialFinancialEncoder`
**Duration estimate:** 10–60 s on CPU; ~5 s with CUDA / MPS.
**Acceleration:** `WTB_ACCELERATION_MODE=auto` (CUDA → MPS → CPU).

### What it does

Applies a graph-attention network (GATv2) to the road network to compute per-node financial suitability scores. The scores reflect proximity to feedstock, network centrality, thermodynamic viability, and market context. **Two opt-in variants** (Steps 14, 15) extend the base encoder without breaking the contract:

- `WTB_GNN_TEMPORAL=1` — concatenate a 12-dim `monthly_index` feature for seasonal feedstock availability (Step 14 / Roadmap 2.3).
- `WTB_GNN_HETERO=1` — swap the GATv2 backbone for an RGCN heterogeneous GNN (4 node types × 4 edge relations) (Step 15 / Roadmap 2.2).

Both behave as drop-in replacements — same return contract, same scoring head.

### Architecture

```
Input graph (PyTorch Geometric, screening graph when H3 enabled)
    Node features:
      - Network centrality (betweenness, closeness, PageRank)
      - Feedstock proximity scores (binned by distance tier)
      - Carbon richness, nitrogen richness indicators
      - Sector encoding (NACE-based)
      - Temporal decay factors
      - [Optional] monthly_index (12-dim seasonal vector) — WTB_GNN_TEMPORAL=1

    Edge features:
      - Road distance (km)
      - Road type encoding
      - Elevation gradient (Step 11)

Backbone (GATv2 base / RGCN heterogeneous):
    - GATv2: 8 attention heads × 64 channels → 4 heads × 32 → aggregation
    - RGCN: 4 relations × 64 channels → projection head

Output:
    node_financial_scores.pt   shape [N_nodes, 1] ∈ [0, 1]
    attention_weights.pt       (GATv2 only)
```

### Verdict-driven fine-tuning

The encoder consumes weights from the GATv2 model registry. The default is the deterministic baseline; `WTB_GATV2_LOAD_LATEST=1` loads the most recent fine-tuned version produced by the weekly cron. See [gnn-training.md](gnn-training.md) for the full training pipeline.

### Configuration

| Variable | Default | Effect |
|---|---|---|
| `WTB_GNN_TEMPORAL` | `0` | Enable 12-dim monthly_index encoder |
| `WTB_GNN_HETERO` | `0` | Swap GATv2 for RGCN heterogeneous backbone |
| `WTB_GATV2_LOAD_LATEST` | `0` | Load latest fine-tuned weights from the registry |
| `WTB_ACCELERATION_MODE` | `auto` | Device autodetect |

### Explainability

Attention weights are extracted from GATv2 and stored for explainability. Nodes with high average received attention are flagged as "spatially significant" in the explainability section of the dashboard. RGCN mode does not produce attention weights; the dashboard skips this section when heterogeneous mode is active.

---

## Sub-Phase 1.4: ALNS Optimization

**Module:** `src/heuristics/site_selector.py` — `ALNSSiteSelector`  
**Module:** `src/heuristics/alns_solver.py` — `ALNSSolver`  
**Duration estimate:** 1–5 minutes (facility count and iteration budget)

### What it does

Uses Adaptive Large Neighborhood Search (ALNS) to find the optimal hub-and-satellite facility network. ALNS is a meta-heuristic that iteratively destroys and repairs candidate solutions, escaping local optima through probabilistic acceptance (Simulated Annealing).

### Algorithm structure

```
Phase 1: Hub Selection
  - Candidate hubs: nodes with financial score > threshold
  - Initial placement: geographic centroid of eligible facilities
  - ALNS destroy: remove hub, reassign satellites
  - ALNS repair: place new hub to minimize total collection distance
  
Phase 2: Satellite Selection (up to num_facilities=9)
  - Coverage radius: 25 km default
  - Satellite constraint: must be within coverage_radius_m of at least one hub
  - Objective: maximize feedstock capture within budget
  
Phase 3: Network Routing
  - Assign feedstock sources to nearest satellite
  - Compute collection routes using precomputed distance bundle
  - Infrastructure cost: trenching cost × route length
```

### Objective function

```
minimize:
  ∑(collection_distance_km × collection_cost_per_km)
  + ∑(hub_capex)
  + ∑(satellite_capex)
  + ∑(trenching_cost × route_km)
  
subject to:
  coverage_radius_m × num_satellites ≥ feedstock_coverage_requirement
  feedstock_availability[i] ≤ processing_capacity[j]
```

### Cognitive Circuit Breaker gate

Before ALNS executes, the orchestrator checks `04_agentic/maps_candidate_registry.json` for a `cognitive_failure` or `status == "failed"` flag. If detected, the pipeline halts immediately — it will not run ALNS on hallucinated or fallback-only data.

This prevents the financial model from producing confident-looking projections based on fabricated feedstock supply assumptions.

### Output

`03_processed/site_selection_master_plan.json`:
```json
{
  "hub_facilities": [...],
  "satellite_facilities": [...],
  "collection_routes": [...],
  "total_capex_eur": 24500000,
  "annual_feedstock_tons": 85000,
  "network_coverage_pct": 0.73,
  "optimization_iterations": 2400,
  "convergence_delta": 0.0003
}
```

---

## Sub-Phase 1.5: Business Case Projection

**Module:** `src/business_case/projector.py` — `BusinessCaseProjector`  
**Duration estimate:** 5–30 seconds

### What it does

Projects the financial performance of the optimized facility network over a 20-year horizon. Combines thermodynamic simulation, CI score computation, DCF analysis, and revenue modeling.

### Computation chain

```
1. ThermoOracle simulation
   - Co-digestion balance (carbon/nitrogen ratio)
   - Methane yield from feedstock composition
   - Haldane inhibition check (toxicity flag)
   
2. CI Score calculation
   - LCA-based carbon intensity (gCO₂e/MJ)
   - Marketability band: premium / low_carbon / standard / non_compliant
   
3. Revenue modeling (per year)
   - Biomethane revenue: yield × gas price × grid injection tariff
   - Carbon credit revenue: CI score × carbon credit price × volume
   - Heat recovery revenue: waste heat fraction × heat price
   
4. DCF analysis (20 years)
   - Three temporal phases: 2026, 2028, 2030
   - CAPEX schedule and depreciation
   - OPEX per facility and processing tier
   - Tax modeling (corporate rate from business context)
   - NPV, IRR, payback period, cash-flow series
   
5. Stochastic confidence bands
   - Risk-adjusted discount rate from Monte Carlo (if available)
   - P10/P50/P90 NPV and IRR
```

### Country A market defaults

| Parameter | Default value |
|---|---|
| SEDA Feed-in Tariff | MYR 0.31/kWh |
| Carbon credit price | MYR 15/tCO₂e |
| Corporate tax rate | 24% |
| Hub CAPEX | €12,000,000 |
| Satellite CAPEX | €1,500,000 |
| Trenching cost | €80,000/km |
| Discount rate | 8% (risk-adjusted) |

These defaults are overridden by `SyntheticBusinessContext` when SiteScout successfully generates market context for a new geography.

---

## Sub-Phase 1.6: Monte Carlo Sensitivity (Optional)

**Module:** `src/heuristics/monte_carlo_engine.py` — `MonteCarloSensitivityEngine`  
**Duration estimate:** 1–5 minutes (1000 simulations default)  
**Activation:** `WTB_ENABLE_MONTE_CARLO=1` or `ENABLE_MONTE_CARLO` in config

### What it does

Runs 1000 randomized simulations of the business case, varying key financial parameters within calibrated uncertainty ranges. Computes P10/P50/P90 bands for IRR, NPV, ROI, CAPEX, and carbon revenue.

### Uncertainty ranges (default)

| Parameter | Distribution | Range |
|---|---|---|
| Gate fee (EUR/ton) | Normal | ±30% |
| Electricity price | Log-normal | ±25% |
| CAPEX estimate | Normal | ±20% |
| Feedstock availability | Beta | 60–100% of nominal |
| Carbon credit price | Log-normal | ±40% |
| Gas price | Normal | ±20% |

### Output

`03_processed/sensitivity_pareto.json`:
```json
{
  "simulations": 1000,
  "irr_p10": 0.062,
  "irr_p50": 0.114,
  "irr_p90": 0.187,
  "npv_p50_meur": 8.3,
  "capex_sensitivity_rank": ["gate_fee", "feedstock_availability", "capex"],
  "risk_flags": ["ROI_SPREAD_EXCESSIVE"]
}
```

Risk flags generated here are consumed by the tribunal Risk Agent to determine whether to vote HALT or CONDITIONAL.

---

## Stage Telemetry & Observability

Every stage is instrumented with:

- **Wall-clock timing:** `StageTelemetryRecorder` records start/end time per stage
- **Cache hit/miss:** Whether the stage used cached output or recomputed
- **Thread budget:** Number of threads allocated and used
- **ETA estimation:** `PipelineProgressEstimator` uses historical stage timings to estimate remaining time
- **Machine preflight:** CPU count, available memory, GPU availability, disk space

All telemetry is written to `manifests/artifact_manifest.json` at pipeline completion.

---

## Stage Telemetry & Observability — Streaming

The orchestrator persists every stage's start, finish, and machine-preflight summary into `manifests/artifact_manifest.json`. The SSE pipeline stream surfaces the same `(state, stage, progress)` triple in real time:

- `GET /api/v1/pipeline/status` — snapshot (used by the polling fallback)
- `GET /api/v1/pipeline/stream` — Server-Sent Events

See [streaming-surface.md](streaming-surface.md) for the event schema and client patterns.

---

## References

- [Module Map](../architecture/module-map.md)
- [System Diagrams](../architecture/system-diagram.md)
- [Spatial Algorithms](spatial-algorithms.md)
- [H3 Spatial Screening](h3-indexing.md)
- [GNN Training Pipeline](gnn-training.md)
- [Streaming Surface](streaming-surface.md)
- [Portfolio Optimisation](portfolio-optimization.md)
- [Pipeline Orchestrator source](../../src/pipeline_orchestrator.py)
- [ALNS Solver source](../../src/heuristics/alns_solver.py)
- [Business Case Projector source](../../src/business_case/projector.py)
