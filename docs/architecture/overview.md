# Architecture

**Last Updated:** 2026-05-25

For a complete overview of capabilities, features, and UI components, see [Capabilities](../technical/capabilities.md). For the unified orchestrator: [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md).

## High-Level Shape

```text
Frontend operator actions
        |
        v
Next.js BFF routes (port 3077 dev)
        |
        v
FastAPI orchestration layer (port 8000) — 50 routes
        |
        +-- POST /api/v1/workflows  (canonical; composes Phase 0 → 2)
        +-- POST /api/v1/site/runs  (legacy site-scoped, preserved)
        +-- POST /api/v1/pipeline   (legacy pipeline-only, preserved)
        +-- scenario registry + deployment-manifest loader
        +-- run/process control + Academy job bus
        +-- dashboard bundle + Site service + Portfolio service
        +-- SSE streams (pipeline / jobs / SiteScout / workflows)
        +-- Bounded-Agentic policy engine
        |
        v
SpatialIntelligenceWorkflow.execute(WorkflowSpec)
        |
        +-- ① Phase 0 — DiscoveryOrchestrator → SiteScoutRunner
        |     polyglot keyword corpus (8 category YAMLs)
        |     progressive tier sweep (25 → 50 → 75 → 100 km)
        |     multi-provider cascade (Google → BrightData → Overpass)
        |     web evidence + LLM qualification + Constitutional Critic
        |     top-N Sentinel-2 + SAR verifier (opt-in)
        |     UUID5 entity resolution → cross-run KG
        |
        +-- ② Approval Gate (4 modes + per-category quotas W5)
        |     auto / manifest / interactive_cli / api_callback
        |     refuse_on_cognitive_failure = True (safe default)
        |     anchor reserved + global_safety_ceiling
        |
        +-- IF dry_run: return                  (cost-estimation flow)
        |
        +-- ③ Phase 1 — SpatialIntelligencePipeline
        |     1.1A topology  (Overpass + OSRM + elevation)
        |     1.1B metric    (+ H3 multi-resolution screening)
        |     1.2 TDA
        |     1.3 GATv2 / RGCN / Temporal GNN scoring
        |     [Cognitive Circuit Breaker] — 5 checks
        |     1.4 ALNS (feedstock_first | heat_first | balanced — W11)
        |     1.5 Business Case (financing scenarios + CAPEX tiers)
        |     1.6 Monte Carlo (optional)
        |
        +-- ④ Phase 2 — TribunalOrchestrator (opt-in)
        |     Regulatory + Environmental + Community + Contract
        |     Constitutional Critic (TR1–TR4)
        |     Tribunal Ensemble (N runs, sticky-HALT)
        |     Narrative Dossier
        |
        v
Run artifacts under data/scenarios/<slug>/runs/<run_ref>/
        +-- 01_raw / 02_interim / 03_processed
        +-- 04_agentic     (maps + approved candidate registries)
        +-- 05_deliberation (Phase 2 verdict + dossier)
        +-- 05_knowledge_graph (run-scoped KG snapshots)
        +-- logs/workflow.jsonl (append-only structured telemetry)
        +-- manifests (run + status + artifact + workflow summaries)
        |
        v
Cross-run persistent state (opt-in)
        +-- FAISS / pgvector (RAG embeddings, multi-tenant)
        +-- JSON / PostgresKGStore (supply-chain KG, UUID5)
        +-- SQLite / Postgres (LangGraph checkpoints + memory)
        +-- data/models/gatv2/ (versioned weights with LATEST pointer)
        +-- cache/training/node_labels.ndjson (RLAIF labels)
```

The architectural center is still the run directory. What changed in May 2026 is that the **control plane is now a single typed boundary** (`SpatialIntelligenceWorkflow`), with the manifest-driven `--deployment-manifest` flag making region rollout a data-only change rather than a code change.

## Draft Run & Integration Bridge

The platform now supports a **Draft Run** state to facilitate the **Global Oracle** workflow:

1. **Discovery Stage**: Initiated before the math pipeline. It creates the run directory and populates `04_agentic/maps_candidate_registry.json`.
2. **State Machine Integration**: The dashboard API returns a `200 OK` with an empty state for uninitialized or "Draft" runs, preventing polling storms and allowing the UI to render the discovery interface.
3. **Pipeline Attachment**: The `pipeline_orchestrator` accepts a `--run-id` flag, allowing it to "attach" to an existing Draft Run folder and consume approved discovery candidates as optimizer inputs.

## SaaS Transition Layer

The repository now includes the first implementation slice of the target enterprise architecture under `src/runtime/`.

```text
FastAPI control plane
    |
    +-- RunRepository + LocalArtifactStore
    +-- Academy job bus and run mailboxes
    +-- Halo DAG contracts
    +-- Topaz model router
    +-- Bounded-Agentic policy engine
    +-- Graphectory semantic auditor
    |
    v
Existing local pipeline, SiteScout, tribunal, and run artifacts
```

This is a compatibility-first migration. The default execution backend remains local subprocess execution so the Client PoC and existing tests continue to work. The new runtime seams define the interfaces that Redis, Postgres, and S3-compatible object storage will replace later.

## Execution Modes

The platform now exposes two explicit execution modes:

- `macro_discovery`
- `anchored_single_site`

Both flow through the same pipeline and the same run-artifact model. The difference is in the initialization contract:

- `macro_discovery` uses the existing regional bbox flow
- `anchored_single_site` resolves an explicit anchor, radius, and site label before spatial discovery and optimisation

## Backend Module Boundaries

| Area | Modules | Responsibility |
|---|---|---|
| Orchestration | `src/pipeline_orchestrator.py` | CLI entry point, stage ordering, manifests, run telemetry, subprocess-compatible execution |
| Runtime/config | `src/config/*` | settings, run-context creation, manifests, cache/materialization, performance telemetry |
| Scenario API | `src/api/scenario_registry.py`, `src/api/service.py`, `src/api/app.py` | scenario catalog, request normalization, process launch, dashboard bundle, run summaries, traces, logs |
| Spatial metric | `src/spatial_metric/*` | graph extraction, projection, POI registry generation, anchored discovery integration |
| Topology | `src/topology/*` | anchor recommendation or anchored snap handling, persistence analysis |
| Neural graphs | `src/neural_graphs/*` | graph dataset building and GATv2 financial scoring |
| Heuristics | `src/heuristics/*` | ALNS optimisation, stochastic risk engine, Monte Carlo |
| Business case | `src/business_case/*` | commercial context, thermodynamics, DCF, projection |
| Agentic layer | `src/agentic_layer/*` | LangGraph tribunal workflow, SiteScout staged discovery, RAG, provider fallback logic |
| Runtime transition | `src/runtime/*` | Academy jobs, artifact store, run repository, Halo DAG, Topaz routing, policy, semantic audit |

## Runtime Architecture Modules

| Module | Current implementation | Production direction |
|---|---|---|
| src/runtime/artifacts | `LocalArtifactStore` over repository files | S3-compatible object store adapter |
| src/runtime/runs | `RunRepository` over `data/scenarios` | Postgres read models plus object pointers |
| `src/runtime/academy` | local JSON job bus, optional Redis adapter, worker leases, worker execution | Redis Streams/queues with durable worker fleets |
| `src/runtime/halo` | DAG model and pipeline DAG manifest | scheduler-backed CPU/GPU node execution |
| `src/runtime/topaz` | routing decisions and audit log | cost/latency-aware model router with budgets |
| `src/runtime/policy` | hard/soft launch checks | complete Bounded-Agentic authorization layer |
| `src/runtime/graphectory` | semantic audit scorer | complete graph-state evaluator for tribunal output |
| `src/runtime/persistence` | Postgres schema and adapter | default production read-model store |
| `src/runtime/security` | optional API-key/OIDC-compatible auth context | route-level RBAC and tenant isolation |

## Frontend Architecture

The active frontend information architecture is intentionally reduced to three primary routes:

- `/` for `General`
- `/site` for `Specific Location`
- `/runs` for `Runs`

Legacy routes remain only as compatibility redirects or wrappers. The active navigation no longer exposes separate cockpit, chat, or tribunal destinations.

```text
frontend/src/app/
  page.tsx                 General
  site/page.tsx            Specific Location
  runs/page.tsx            Runs
  region_a-mill/page.tsx      Compatibility implementation behind /site
  api/*/route.ts           Thin BFF routes
```

The frontend remains thin by design:

- BFF routes proxy FastAPI
- `dashboardLoader.ts` loads `/api/v1/dashboard`
- `transformers.ts` reshapes backend data into `DashboardPayload`
- pages handle polling, operator actions, and presentation

## Anchored PoC Architecture

The Client PoC is now modeled as a scenario preset, not as the platform identity.

- `src/api/scenario_registry.py` defines `single_site_demo`
- the preset provides default anchor, label, radius, provider defaults, and map center
- the request contract also accepts arbitrary coordinates and overrides, so the same flow can run against any site

Anchored runs now persist:

- `scenario_id`
- `anchor_site`
- `anchor_label`
- `anchor_radius_km`
- `provider_overrides`
- resolved `target_bbox`

## Discovery And Tribunal Architecture

The current modularization level is contract-first rather than class-per-service.

Implemented now:

- Google Places is the primary anchored POI discovery provider
- Brave Search is the primary web-evidence provider
- DDGS remains fallback-only
- Client inventory remains deterministic fallback memory
- Bright Data Maps remains the staged candidate-review provider
- `dynamic_poi_registry.json` captures anchored discovery context separately from the canonical optimizer POI registry
- `maps_candidate_registry.json` captures staged candidates for human review and later promotion

The tribunal remains run-attached:

- LangGraph writes outputs into `04_agentic/`
- FastAPI can launch it against a selected run
- `/runs` now surfaces both structured trace state and raw logs for tribunal activity

## Storage Architecture

```text
data/scenarios/<city_slug>/
  city_manifest.json
  runs/
    <run_ref>/
      01_raw/
      02_interim/
        poi_registry.json
        dynamic_poi_registry.json
      03_processed/
      04_agentic/
        maps_candidate_registry.json
      logs/
        pipeline.log
        sitescout.log
        tribunal.log
      manifests/
        run_manifest.json
        run_status.json
        artifact_manifest.json
```

This remains file-based. There is no shared database yet.

## Dependency Direction

Preferred direction:

```text
config/runtime -> pipeline + agents -> run artifacts -> FastAPI -> Next.js pages
```

Current deviations and transitional debt:

- macro mode still depends on the existing Region A-Country C regional bbox
- the transformed dashboard model still lives in the frontend, not in FastAPI DTO classes
- some internal file names and legacy routes still reference the older Region A-first PoC history
- Academy, Halo, Topaz, AWO, Graphectory, and Bounded-Agentic are implemented as internal transitional modules, but Redis/Postgres/S3/OIDC production binding is not complete yet
