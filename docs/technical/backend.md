# Backend

**Last Updated:** 2026-05-25
**Source:** [src/](../../src/). For the comprehensive capabilities reference: [Capabilities](capabilities.md). For the unified orchestrator: [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md).

> **Canonical entry point.** Both the CLI (`python -m src.pipeline_orchestrator`) and the API (`POST /api/v1/workflows`) build a `WorkflowSpec` and execute [`SpatialIntelligenceWorkflow`](spatial-intelligence-workflow.md). This orchestrator composes Phase 0 (Discovery) + Approval Gate + Phase 1 (Pipeline) + Cognitive Circuit Breaker + Phase 2 (Tribunal, opt-in). The legacy `--legacy-pipeline-only` flag and `POST /api/v1/pipeline` remain available during the v1.x deprecation window. The Phase 1 stages below are wrapped, not replaced.

## Top-Level src/ Layout (2026-05-25)

```text
src/
├── workflow.py                          ← canonical orchestrator (WorkflowSpec + execute())
├── phase0_discovery.py                  ← Phase 0 wrapper (SiteScoutRunner + telemetry)
├── phase2_tribunal.py                   ← Phase 2 wrapper (LangGraph adapter)
├── pipeline_orchestrator.py             ← Phase 1 + CLI argparse + main()
├── agentic_layer/                       ← LangGraph V6 + SiteScout + RAG (90+ modules)
├── api/                                 ← FastAPI control plane (50 routes)
├── business_case/                       ← DCF, CI, financing, capex tiers, heat consumers
├── config/                              ← settings, runtime, performance, deployment_manifest
├── heuristics/                          ← ALNS, Monte Carlo, portfolio, site selector
├── neural_graphs/                       ← GATv2 + RGCN + temporal encoder + training
├── runtime/                             ← Academy, Halo, Topaz, Graphectory, policy,
│                                          persistence, security, circuit_breaker,
│                                          workflow_telemetry, artifacts, runs
├── spatial_metric/                      ← topology + H3 + OSRM + tensor projection
└── topology/                            ← Ripser + persistence analyzer
```

## Entry Points

### CLI (unified workflow, default behaviour)

```bash
.venv/bin/python -m src.pipeline_orchestrator \
    --anchor-site 10.02976,20.85758 \
    --anchor-label "Example Operator Example Site" \
    --city example_operator_example_example_site \
    --anchor-radius-km 100 \
    --approval-mode auto_approve_all
```

### CLI flag categories (in `parse_args`)

**Anchor + scope**

- `--anchor-site lat,lon` (required for `SpatialIntelligenceWorkflow` entrypoint)
- `--anchor-label "..."`
- `--anchor-radius-km <km>` (default 50; the deliverable runner uses 100)
- `--anchor-poi-id <id>` (pre-resolved anchor; e.g. `uml:PO0000000001`)
- `--scenario-id <key>`
- `--city <slug>`

**Phase 0 (Discovery)**

- `--use-approved-registry <path>` (resume mode — skip Phase 0)
- `--skip-discovery`

**Approval Gate**

- `--approval-mode {auto_approve_all,manifest,interactive_cli,api_callback}`
- `--approval-manifest <path>` (manifest mode)
- `--approval-callback-timeout <seconds>` (api_callback mode)
- `--minimum-approved <n>`

**Deployment manifest (`--deployment-manifest`)**

- Loads `config/deployments/<region>.yaml` (validated against `config/schemas/deployment_manifest.schema.json`).
- Populates anchor radius, per-category quotas, language profile, financing terms, objective mode.
- Explicit CLI flags override manifest values.

**Objective mode** (W11 — site-selector reversal)

- `--objective-mode {feedstock_first,heat_first,balanced}` — default `balanced`. `heat_first` anchors near heat-consumer clusters (a sales-driven build) instead of feedstock density.

**Per-category quotas (W5)**

- `--per-category-quota "pome=60,poultry=30,food_waste=40,municipal_organic=25,..."` — Approval-Gate caps per category. Overrides manifest. Sums must respect the deployment manifest's `global_safety_ceiling`.

**W19 (Client comment 1a) — single-mill POME**

- `--exclude-non-anchor-feedstock` — restrict POME supply to the anchor mill; surrounding palm mills are routed to `supplemental_candidates` instead of the optimizer.

**Phase 1**

- `--storage-mode versioned|overwrite`
- `--run-id <ref>`
- `--metric-crs-override EPSG:32648`
- `--cache-policy reuse|refresh|off`
- `--topology-mode landmark_witness|dense_legacy`
- `--distance-backend mssp_sparse|dense_legacy`
- `--thread-profile auto|8|10|12|16`
- `--preflight-policy warn|strict|off`
- `--network-type drive|walk|bike|all`
- `--benchmark-output <path>`
- `--skip-monte-carlo`

**Phase 2 (opt-in)**

- `--enable-tribunal`
- `--tribunal-ensemble-runs <n>` (default 5)

**Lifecycle**

- `--dry-run` — exit after Approval Gate (cost-estimation flow)
- `--legacy-pipeline-only` — bypass `SpatialIntelligenceWorkflow` and run only Phase 1 (deprecated; kept for one release)
- `--provider-overrides-json` — inline JSON or `.json` file path

### Subprocess invocation by FastAPI

When the API launches the CLI via `start_workflow` / `start_pipeline`, it injects:

- `WTB_MAPS_CANDIDATE_REGISTRY` (the approved registry path Phase 1's `PoiRegistryBuilder` consumes)
- `WTB_SYNTHETIC_MARKET_CONTEXT` (when present)
- `WTB_HEURISTIC_FEEDSTOCK_PLAN_JSON` (when present)
- `WTB_EXCLUDE_NON_ANCHOR_POME_FEEDSTOCK=1` (when `--exclude-non-anchor-feedstock` is set)
- `--provider-overrides-json` resolved from inline JSON or file (TD-016)

### Academy mode

`WTB_EXECUTION_BACKEND=academy` makes `start_workflow` / `start_pipeline` / `run_maps_sweep` / `start_agentic` queue jobs onto the Academy bus instead of spawning subprocesses inside FastAPI. Worker:

```bash
WTB_EXECUTION_BACKEND=academy \
.venv/bin/python -m src.runtime.academy.worker --queue default
```

Supported job types: `pipeline`, `sitescout`, `tribunal`, `what_if`, `meta_tool`, `workflow` (composite).

## SaaS Transition Runtime

New backend runtime packages:

| Package | Responsibility |
|---|---|
| src/runtime/artifacts | Local artifact-store facade over current files, shaped for S3-compatible storage |
| src/runtime/runs | Repository facade for run paths, artifact reads, and artifact catalogs |
| `src/runtime/academy` | Academy job schemas, local JSON bus, optional Redis adapter, mailboxes, worker shell |
| `src/runtime/halo` | DAG node model, resource classes, pipeline DAG manifest |
| `src/runtime/topaz` | Model routing decisions and audit logging |
| `src/runtime/policy` | Bounded-Agentic launch and verdict policy checks |
| `src/runtime/graphectory` | Semantic audit over final agentic state |
| `src/runtime/persistence` | Postgres schema and persistence adapter for production read models |
| `src/runtime/security` | Optional API-key and OIDC-compatible auth context hooks |

`src/api/service.py` now delegates new artifact and run-path reads through `RunRepository` and `LocalArtifactStore`. This preserves compatibility with `data/scenarios/...` while creating a replacement seam for Postgres and object storage.

Worker execution:

```powershell
$env:WTB_EXECUTION_BACKEND="academy"
.\.venv\Scripts\python.exe -m src.runtime.academy.worker --queue default
```

Supported worker job types now include:

- `pipeline`
- `sitescout`
- `tribunal`
- `what_if`
- `meta_tool`

## Request Standardization

The canonical backend request model is now the FastAPI `ScenarioRequest`:

```json
{
  "mode": "anchored_single_site",
  "scenarioId": "single_site_demo",
  "sourceRunRef": "20260420T171514Z",
  "anchorSite": {
    "lat": 10.16001,
    "lon": 20.55711,
    "label": "Example Site reference site"
  },
  "searchRadiusKm": 50,
  "providerOverrides": {}
}
```

This contract is handled in `src/api/app.py` and normalized in `src/api/service.py`.

For the Global Oracle flow, anchored math execution requires `sourceRunRef`. New anchored sites are created through `POST /api/v1/site/runs` without `sourceRunRef`, which initializes a draft discovery run and starts SiteScout first.

## Pipeline Stages

| Stage | Module | Main Output |
|---|---|---|
| Runtime bootstrap | `src/config/runtime.py`, `src/config/logger.py` | run directories, manifests, `pipeline.log` |
| 1.1A Graph extraction | `src/spatial_metric/graph_extractor.py` (+ `osrm_adapter.py`) | `01_raw/raw_topology.graphml`, elevation, OSRM tiles |
| 1.1B Metric projection (+ H3) | `src/spatial_metric/tensor_projector.py` (+ `h3_indexer.py`, `distance_bundle.py`, `poi_registry.py`) | `02_interim/metric_topology.graphml`, POI registries, distance bundle, H3 cells |
| 1.2 Topology / TDA | `src/topology/filtration_engine.py`, `src/topology/persistence_analyzer.py` | `03_processed/topological_insights.json` |
| 1.3 GNN scoring (GATv2 / RGCN / temporal) | `src/neural_graphs/gat_encoder.py` (+ `dataset_builder.py`, `model_registry.py`, `training.py`) | `03_processed/node_financial_scores.pt` |
| Cognitive Circuit Breaker | `src/pipeline_orchestrator.py` L334–355 | halts pipeline if `cognitive_failure` upstream |
| 1.4 ALNS optimisation | `src/heuristics/site_selector.py`, `alns_solver.py` | `03_processed/site_selection_master_plan.json` |
| 1.5 Business projection | `src/business_case/projector.py` (+ `dcf_calculator.py`, `assumptions.py`, `ci_score.py`, `thermo_oracle.py`, `infrastructure_context.py`, `sez.py`) | `03_processed/business_case_projection.json` |
| 1.6 Monte Carlo (optional) | `src/heuristics/monte_carlo_engine.py` | `03_processed/sensitivity_pareto.json` |

For algorithm-level descriptions of each stage and the H3 / OSRM / elevation augmentations, see [Pipeline Stages Deep Dive](pipeline-stages.md). For the GNN training pipeline that feeds Sub-Phase 1.3 weights, see [GNN Training Pipeline](gnn-training.md).

## Scenario And Runtime Layer

`src/api/scenario_registry.py` introduces a backend-owned scenario catalog.

Verified scenarios:

- `single_site_demo`
- `region_a_macro_discovery`

`src/config/runtime.py` now persists anchored run context with:

- `anchor_label`
- `anchor_radius_km`
- `scenario_key`
- `provider_overrides`

These values are written into `manifests/run_manifest.json` and reused by FastAPI and the frontend.

Draft discovery runs are created by the API before math artifacts exist. They include `workflow_state: draft_discovery`, the anchor coordinate, search radius, dynamic bbox, provider overrides, and the run-local `04_agentic/` directory required by SiteScout.

## Anchored Discovery Layer

The anchored discovery path still centers on `src/spatial_metric/poi_registry.py`, but it now persists a clearer separation of concerns:

- `02_interim/poi_registry.json`
  - canonical optimizer-visible POIs
  - approved candidate promotion history
- `02_interim/dynamic_poi_registry.json`
  - anchored discovery context
  - provider summaries
  - query summaries
  - staged approved-candidate references

Current provider order:

1. Google Places for anchored POI discovery
2. Brave Search for web evidence
3. DDGS fallback when Brave fails
4. Bright Data Maps when selected/configured for staged review sourcing
5. Overpass OSM as zero-cost enrichment/fallback
6. Optional Client inventory fallback when enabled by operating profile or explicit env override

Bright Data is still used for staged review candidate generation through `SiteScoutAgent.build_maps_candidate_registry(...)`.

The anchored discovery layer now starts from a coordinate-scoped heuristic feedstock plan. RAG can infer local equivalents for the reference carbon/nitrogen thermodynamic pattern; when RAG is unavailable, SiteScout can ask the LLM Scout to generate coordinate-specific maps queries, and deterministic regional sector priorities remain available when no LLM provider is configured. SiteScout executes those targets inside the anchor-derived bbox and stores the exact plan, `location_context`, sector priorities, and `target_bbox` in `04_agentic/maps_candidate_registry.json`.

Site dashboards expose `qualitySignals` so a run can be technically complete while still being marked as low or fallback evidence quality.

For new global sites, FastAPI starts SiteScout discovery preflight before the math pipeline. `start_pipeline` rejects anchored execution until `sourceRunRef` points to a staged registry with at least one approved candidate.

## Optimisation Layer

The mathematical engine is preserved.

Anchored single-site mode changes only the initialization:

- anchor coordinates are snapped to the graph
- the search radius becomes run-specific
- bbox derivation is runtime-specific
- ALNS keeps the anchor as the protected master hub seed
- approved staged candidates can be promoted into future reruns
- candidate target roles are mapped into optimizer-compatible `pome` and `poultry` categories before promotion

Macro mode remains available and still uses the current regional bbox.

## Business And Tribunal Layers

The business-case and tribunal stack remain file-based and run-local.

- `03_processed/business_case_projection.json` keeps the thermodynamic and economic summary
- `04_agentic/*` keeps tribunal transcript, verdict, memo, and candidate review artifacts

FastAPI can launch the tribunal against a selected run and now writes run-local tribunal logs when a run is targeted.

## Tribunal Intelligence Artifacts

### `investment_verdict.json` — extended schema

```json
{
  "recommendation": "CONDITIONAL",
  "consensus_reached": false,
  "rounds_completed": 3,
  "risk_flags": ["ROI_SPREAD_EXCESSIVE", "CAPEX_UNCERTAINTY_HIGH"],
  "conditions": ["Confirm feedstock supply contracts before CAPEX commit"],
  "field_operations_tasks": [
    {
      "target": "Acme Poultry Farm",
      "coordinates": "3.12N, 101.7E",
      "action": "Verify active operations and negotiate gate-fee contract"
    }
  ]
}
```

`field_operations_tasks` is populated by the Risk Agent when it votes HALT or CONDITIONAL and uncertainty exceeds the `ROI_SPREAD_EXCESSIVE` or `CAPEX_UNCERTAINTY_HIGH` thresholds. Empty list when verdict is PROCEED.

### `maps_candidate_registry.json` — extended schema

```json
{
  "market_dynamics_section": "(Acme Poultry) -[COMPETES_FOR_FEEDSTOCK_WITH]-> (Beta Biogas)\n(Acme Poultry) -[POTENTIAL_FEEDSTOCK_BUYER_OF]-> (WTB Hub 1)"
}
```

`market_dynamics_section` is written by `SiteScoutAgent._compile_regional_dossier()` when the LLM extracts competitive relational triplets from the qualified-candidate list. Empty string when LLM is unavailable or fewer than 2 candidates qualify.

### `04_agentic/final_investment_memo.md` — extended schema

When `field_operations_tasks` is non-empty the memo includes a `## 🛠️ Required Field Operations & Risk Mitigation` section with a markdown table of tasks.

## Core Artifacts

```text
02_interim/poi_registry.json
02_interim/dynamic_poi_registry.json
03_processed/site_selection_master_plan.json
03_processed/business_case_projection.json
03_processed/dcf_analysis.json
04_agentic/maps_candidate_registry.json          ← includes market_dynamics_section
04_agentic/investment_verdict.json               ← includes field_operations_tasks
04_agentic/debate_transcript.json
04_agentic/final_investment_memo.md              ← includes Field Operations table
logs/pipeline.log
logs/sitescout.log
logs/tribunal.log
manifests/run_manifest.json
manifests/run_status.json
manifests/artifact_manifest.json
```

## Runtime Services

FastAPI is the main backend control plane for:

- Scenario catalog
- Pipeline launch + Site (Global Oracle) launch
- Tribunal launch
- SiteScout maps sweep (incl. `entity-override` ops)
- Portfolio optimisation + efficient frontier (`POST /api/v1/portfolio/{optimize,efficient-frontier}`)
- SSE streams: pipeline status, jobs, SiteScout live feed
- Run listing, deletion, trace, logs, mailbox
- Stage history (paginated)
- Provider status + LLM status journal
- Raw dashboard bundle + site-scoped dashboard
- Academy job submission, polling, cancellation
- Artifact catalogs (`LocalArtifactStore`)
- Bounded-Agentic policy decisions on launches
- Graphectory semantic audit
- RLAIF field feedback intake (`POST /api/v1/field-feedback`)
- MCP health (`/api/v1/mcp/health`)
- Chat streaming (`POST /api/v1/chat`)

### Persistence

The default deployment is **file-first**. Persistent backends are opt-in:

| Subsystem | Local default | Opt-in Postgres backend | Switch |
|---|---|---|---|
| Vector store (RAG) | FAISS in-process | `PGVectorStoreAdapter` | `WTB_VECTOR_STORE=pgvector` |
| Knowledge Graph | `cache/kg_store/v1.json` | `PostgresKGStore` | `WTB_KG_STORE=postgres` |
| Agentic memory | SQLite (`langgraph-checkpoint-sqlite`) | `PostgresAgenticMemory` | `WTB_MEMORY_BACKEND=postgres` |

DDL bootstraps live under `ops/sql/`. Multi-tenant scope via `WTB_TENANT_ID` / `WTB_WORKSPACE_ID` / `WTB_PROJECT_ID`. See [Persistence Layer](persistence-layer.md) and [Knowledge Graph](knowledge-graph.md).

## MCP Server

`src/agentic_layer/mcp/server.py` exposes the WTB backend as a Model Context Protocol server (v7.0) via FastMCP.

Start the server:

```bash
fastmcp run src/agentic_layer/mcp/server.py --transport sse --port 8001
# or
fastmcp run src/agentic_layer/mcp/server.py --stdio
```

See [mcp-tools.md](../api/mcp-tools.md) for the full tool reference.

The FastAPI backend exposes a health check for the MCP layer at `GET /api/v1/mcp/health`. All `/api/v1/mcp/*` routes are protected by an optional per-IP rate limit (10 req/min) and `X-Api-Key` header guard when `WTB_MCP_API_KEY` is set.

## Field Feedback Endpoint

`POST /api/v1/field-feedback` accepts analyst verification of tribunal-generated field tasks.

```json
{
  "run_ref": "20260504T091913Z",
  "task_index": 0,
  "target": "Acme Poultry Farm",
  "coordinates": "3.12N, 101.7E",
  "verified": true,
  "actual_tonnage_tpd": 12.5,
  "notes": "Confirmed active, gate-fee negotiable",
  "submitted_by": "analyst"
}
```

Response includes a `reward_signal` (`+1.0` confirmed, `-0.8` rejected, `-0.4` tonnage overestimate). Feedback is persisted to the `field_feedback` table in `cache/agentic_memory.db` and consumed by the MARL retraining loop. See [learning-loop.md](../agents/learning-loop.md).
