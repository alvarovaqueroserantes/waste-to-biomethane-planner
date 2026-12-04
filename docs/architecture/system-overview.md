# System Overview

**Last Updated:** 2026-05-25

## Contents

- [Purpose](#purpose)
- [Quick Links](#quick-links)
- [Implemented Product Surfaces](#implemented-product-surfaces)
- [Core Capabilities](#core-capabilities)
- [Current Runtime Modes](#current-runtime-modes)
- [Implemented Versus Partial](#implemented-versus-partial)
- [Primary Constraints](#primary-constraints)

## Quick Links

For a comprehensive technical overview, start here:

- [Capabilities](../technical/capabilities.md) — complete technical & visual capabilities reference (recommended starting point)
- [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md) — the canonical orchestrator
- Current State — detailed implementation status
- [Architecture](overview.md) — system topology and module boundaries

## Purpose

Biomethane Planner OS is a multi-region decision-support system for waste-to-biomethane planning. The current codebase combines:

- **Unified three-phase workflow** (`SpatialIntelligenceWorkflow`) that composes Phase 0 (SiteScout Discovery) + Approval Gate + Phase 1 (Spatial Pipeline) + Cognitive Circuit Breaker + Phase 2 (Tribunal Deliberation, opt-in).
- Geospatial extraction (Overpass + OSRM + elevation), metric-space construction, **H3 hierarchical screening**.
- Witness-complex topology analysis (Ripser).
- GATv2-based spatial-financial scoring with **temporal and heterogeneous (RGCN) variants** behind the same contract.
- ALNS-based facility selection with **three objective modes** (`feedstock_first` / `heat_first` / `balanced`).
- Business case (DCF / NPV / IRR / payback), CI-score, Monte Carlo sensitivity, with **financing-scenario and CAPEX-tier overlays** loaded from JSON.
- LangGraph V6 Cognitive Board with 11 specialists, **Constitutional Critic (TR1–TR4)**, **N-run tribunal ensemble** with sticky-HALT, and a **Narrative Dossier** writer.
- **Cross-run Knowledge Graph** with deterministic UUID5 entity resolution.
- **Persistent vector store** (pgvector adapter) and **Postgres KG / agentic memory** backends.
- **Sentinel-2 + Claude Vision + SAR facility verifier**.
- A Next.js operator application (dev port **3077**) with **site-v2 shell**, **Portfolio Cockpit**, and **SSE-driven live updates**.
- A **deployment-manifest framework** (`config/deployments/<region>.yaml`) that makes region rollout a data-only change.

The Region A-Country C scenario family remains the reference implementation. Deliverable 4 (four-site Region A biogas-hub ranking) shipped 2026-05-22; the underlying machinery is now region-agnostic.

## Implemented Product Surfaces

### 1. Next.js Operator Application

The Next.js application in `frontend/` exposes three primary pages and several compatibility redirects:

| Route | Status | Current role |
|---|---|---|
| `/` | **Active** | Command Center. Platform portrait, scenario catalog, recent runs, capability overview, LLM-provider health. Navigation surface to `/site`. |
| `/site` | **Active** | Decision Room. Full Global Oracle workflow: site seeding → SiteScout discovery → staged review → math pipeline → tribunal launch → what-if. |
| `/runs` | **Active** | Run inventory. Stage telemetry, trace inspection, pipeline/SiteScout/tribunal log tailing, run deletion. |
| `/cockpit` | **Redirect** | Redirects to `/site`. |
| `/region_a-mill` | **Redirect** | Redirects to `/site`. |
| `/chat` | **Redirect** | Redirects to `/site`. |
| `/tribunal` | **Redirect** | Redirects to `/site`. |

`/feedstock-map` is not present in the current `frontend/src/app` route tree.

### 2. Python Spatial Pipeline

The Python pipeline in `src/pipeline_orchestrator.py` remains the main computation engine. It writes versioned run artifacts under `data/scenarios/<city_slug>/runs/<run_ref>/` and supports explicit anchored execution via `--anchor-site`.

### 3. Agentic Workflow

The LangGraph workflow in `src/agentic_layer/graph/workflow.py` can attach to an existing completed run or trigger the pipeline through `PipelineRunner`. It writes its outputs to `04_agentic/` inside the selected run.

### 4. FastAPI Service

`src/api/app.py` exposes a smaller separate API surface for raw dashboard reads and chat. It is not the primary backend for the Next.js application.

## Core Capabilities

The following capabilities are directly verified in code:

- versioned scenario runs with `city_manifest.json`, per-run manifests, logs, and status tracking
- sparse landmark-witness topology mode and sparse distance-bundle backend
- optional dense legacy topology and distance backends
- stage telemetry, ETA estimation, and machine preflight checks
- business registry construction from client CSV/XLSX/PDF/PPTX inputs
- business-case projection with CI and thermodynamic enrichment
- post-projection DCF analysis with IRR, NPV, payback, stochastic bands, and cash-flow series
- anchored execution with a fixed WGS84 hub coordinate and run-local snapped-site metadata
- inventory-grounded SiteScout discovery written into `poi_registry.json.site_scout_discovery`
- staged discovery candidate review written into `04_agentic/maps_candidate_registry.json`
- promotion of approved staged candidates into future anchored reruns through `WTB_MAPS_CANDIDATE_REGISTRY`
- operator-facing logs for pipeline, tribunal, and SiteScout subprocess runs
- scenario-aware chat with Claude-first execution plus a financial recalculation tool loop; OpenAI fallback requires `WTB_LLM_FALLBACK_ENABLED=1`
- LLM provider health reporting through `data/.llm_provider_status.json` and `/api/llm-status`

## Current Runtime Modes

### Pipeline

- direct CLI execution
- PowerShell wrapper execution
- Next.js-triggered detached subprocess execution
- LangGraph-triggered attach-or-run execution through `PipelineRunner`

### Agentic

- direct CLI execution
- PowerShell wrapper execution
- Next.js-triggered detached subprocess execution

### UI/Data Access

- Next.js route handlers reading artifacts from disk
- FastAPI service reading raw artifacts from disk

## Implemented Versus Partial

### Implemented

- end-to-end Region A-focused pipeline to dashboard flow
- anchored reruns from the frontend through `POST /api/pipeline`
- run-aware dashboard payload transformation through `dashboardLoader.ts`
- tribunal memo generation and transcript storage
- SiteScout maps-sweep staging and approval-state persistence
- DCF exposure in the cockpit, sidebar, home surface, and anchored decision room
- Claude-first provider resolution in both Node.js and Python chat surfaces, with OpenAI fallback disabled unless explicitly opted in

### Partial

- generic multi-geography support
- MCP server compatibility with current artifacts
- production deployment topology
- integrated authentication and authorization
- source-controlled frontend unit and E2E tests
- FastAPI alignment with the richer Next.js dashboard contract

### Not Confirmed

- production readiness for distributed deployment
- correctness of MCP tool execution against current artifacts
- operation outside the Region A-Country C dataset family without code changes

## Primary Constraints

- The system is strongly artifact-driven. Most user-visible features depend on files already written to disk.
- Several surfaces still hard-code Region A-specific slugs, labels, anchor coordinates, and synthetic-context filenames.
- The fixed macro-region bounding box in configuration is not dynamically derived from arbitrary `--city` values.
