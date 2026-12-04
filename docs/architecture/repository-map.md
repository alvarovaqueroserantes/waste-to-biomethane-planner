# Biomethane Planner — Repository Architecture Map

**Document type:** Principal architecture reference.
**Purpose:** Complete, current-state repository map for engineers, architects, AI agents, and contributors.
**Last updated:** 2026-05-25.
**Branch at time of analysis:** `dev-frontend`.

> **Top-level structure additions since 2026-05-03:**
>
> - `src/workflow.py`, `src/phase0_discovery.py`, `src/phase2_tribunal.py` — the unified `SpatialIntelligenceWorkflow` and its phase orchestrators.
> - `src/runtime/circuit_breaker.py`, `src/runtime/workflow_telemetry.py` — production runtime services.
> - `src/config/deployment_manifest.py` — typed deployment-manifest loader.
> - `src/business_case/heat_consumer_registry.py`, `capex_resolver.py`, `excel_ground_truth.py`, `financing.py` — business-case overlays.
> - `config/deployments/<region>.yaml`, `config/discovery_keywords/<cat>.yaml`, `config/financing_scenarios.json`, `config/capex_supplier_tiers.json`, `config/dcf_defaults.json`, `config/gnn_node_types.yaml`, `config/gnn_edge_relations.yaml`, `config/schemas/*.json` — region + category + financing data files.
> - `tests/workflow/` subpackage — phase 0 + approval gate + circuit breaker + workflow composition tests (138 test modules total).
> - `scripts/deliverable4_runner.sh`, `scripts/deliverable4_resume.sh`, `scripts/build_deliverable4_reports.py`, `scripts/build_deliverable4_candidate_csvs.py` — deliverable-4 packaging scripts.
> - `reports/deliverable/` — operator-facing deliverable artefacts (FINAL_REPORT, R1–R5, per-site CSVs).
> - `logs/deliverable4/` — per-run execution logs for deliverable batches.

---

## 1. High-Level Overview

Biomethane Planner is a full-stack platform for **waste-to-biomethane (WTB) investment analysis** in the Region A-Country C regional corridor. It combines a **Python backend** (FastAPI + heavy analytical pipeline) with a **Next.js TypeScript frontend** (the "Decision Room" UI) and a **multi-agent AI tribunal** (LangGraph).

The platform answers one core business question: *where should a biogas/POME processing plant be built, and is it financeable?*

Three major subsystems collaborate to produce that answer:

| Subsystem | Technology | Role |
|---|---|---|
| **Phase 1 Math Pipeline** | Python, NetworkX, PyTorch, scipy | Spatial graph extraction → TDA → GNN → ALNS site selection → DCF business case |
| **Cognitive Board** | LangGraph, Anthropic Claude, OpenAI | Multi-agent adversarial debate tribunal — verifies investment thesis |
| **Decision Room** | Next.js 15, TypeScript, Tailwind, deck.gl | Interactive UI for operators to launch runs, review candidates, inspect artifacts, and read verdicts |

These three subsystems are connected through:
- A **FastAPI REST API** that the frontend calls
- A **job bus** (`Academy`) that queues and tracks async work
- A **run repository** (file-based) that stores all artifacts per timestamped run reference

---

## 2. Top-Level Directory Tree

```text
waste-to-biomethane-planner/
├── .agents/                    # Claude Code agent skill definitions
├── .claude/                    # Claude Code project settings
├── .claudeignore               # Claude Code ignore rules
├── .dockerignore
├── .env                        # Live environment variables (not committed)
├── .env.example                # Environment variable template
├── .gitattributes
├── .gitignore
├── AGENTS.md                   # Agent documentation
├── PLANS.md                    # Development planning notes
├── README.md                   # Project README
├── Dockerfile                  # Docker image for pipeline runner
├── pytest.ini                  # Pytest configuration
├── requirements.txt            # Python dependencies
│
├── config/                     # Project-level configuration data
│   └── business_case_assumptions.json
│
├── data/                       # Structured data layers (see §9)
│   ├── 00_client_inputs/
│   ├── 01_raw/
│   ├── 02_interim/
│   ├── 03_processed/
│   ├── 04_external/
│   ├── scenarios/
│   └── runtime/
│
├── docs/                       # Documentation (see §12)
│   ├── repository-architecture-map.md  ← this file
│   ├── architecture.md
│   ├── BACKEND_PIPELINE_OUTPUTS_AND_AGENTIC_ARCHITECTURE.md
│   └── ...
│
├── frontend/                   # Next.js TypeScript SPA (see §7)
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── lib/
│   │   ├── pages/
│   │   ├── store/
│   │   └── types/
│   ├── next.config.mjs
│   ├── tsconfig.json
│   └── package.json
│
├── ops/                        # Windows machine setup scripts
│   └── windows/
│
├── scripts/                    # PowerShell pipeline automation
│
├── src/                        # Python backend source (see §6)
│   ├── __init__.py
│   ├── pipeline_orchestrator.py    ← Phase 1 CLI entry point
│   ├── api/                        ← FastAPI app
│   ├── agentic_layer/              ← LangGraph multi-agent system
│   ├── business_case/              ← DCF / financial modeling
│   ├── config/                     ← Runtime config, caching, logging
│   ├── heuristics/                 ← ALNS, Monte Carlo
│   ├── neural_graphs/              ← GATv2 encoder
│   ├── runtime/                    ← Academy, Halo, Graphectory, Policy
│   ├── spatial_metric/             ← Graph extraction, tensor projection
│   └── topology/                   ← TDA filtration
│
├── tests/                      # pytest test suite (see §11)
├── tools/                      # Bundled third-party tools
│   └── poppler-25.12.0/            ← PDF extraction library (pdftotext, etc.)
└── cache/                      # Runtime cache (JSON artefacts, pytest cache)
```

---

## 3. Entry Points and Execution Flows

### 3.1 Phase 1 Math Pipeline (CLI)

**Entry point:** `src/pipeline_orchestrator.py` (`python -m src.pipeline_orchestrator`)

```
CLI args → build_run_context() → SpatialIntelligencePipeline.__init__()
                                     └── TopologyExtractor            (Sub-Phase 1.1A)
                                     └── SpatialTensorProjector       (Sub-Phase 1.1B)
                                     └── WitnessTopologyEngine        (Sub-Phase 1.2)
                                     └── SpatialFinancialEncoder      (Sub-Phase 1.3)
                                     └── ALNSSiteSelector             (Sub-Phase 1.4)
                                     └── BusinessCaseProjector        (Sub-Phase 1.5)
                                     └── MonteCarloSensitivityEngine  (Sub-Phase 1.6, optional)
                                     └── write_artifact_manifest()
```

The Docker entry point (`CMD` in `Dockerfile`) also calls this directly for a fixed city.

### 3.2 FastAPI Server

**Entry point:** `src/api/app.py` (run via `uvicorn src.api.app:app`)

The `app.py` module instantiates a `FastAPI` application, a `JobBus`, a `PolicyEngine`, and a `GraphectoryAuditor` at module load time. All HTTP routes are registered on this app.

```
Client HTTP Request
  → optional_auth_middleware (auth_mode check)
  → route handler in app.py
      → service.py (run/pipeline/artifact helpers)
      └── site_service.py (site-scoped dashboard/what-if helpers)
      └── academy.job_bus (async job submission)
      └── policy.engine (pre-flight policy checks)
```

### 3.3 Cognitive Board / AI Tribunal

**Entry point:** `src/agentic_layer/graph/workflow.py` (`run_agentic_workflow()` or `python -m src.agentic_layer.graph.workflow`)

```
run_agentic_workflow(user_prompt)
  → load_workflow()  →  LangGraph StateGraph
       START → supervisor_decide()
         └── conditional route → data_agent | pipeline_execution | logistics_agent
                               | neuro_logistics_agent | chemistry_agent
                               | debate_tribunal | narrative_agent
         (each specialist → back to supervisor until FINISH)
         narrative_agent → END
```

The supervisor uses Claude (or falls back to deterministic logic) to decide the next specialist at each step.

### 3.4 Frontend (Next.js)

**Entry point:** `frontend/src/app/layout.tsx` → `page.tsx` (home)

```
Browser → Next.js App Router
  → layout.tsx (global font, StoreProvider)
  → page.tsx (home — run catalog, LLM status, workflow links)
  → /site page.tsx (Decision Room — main workflow surface)
  → /tribunal page.tsx (debate theater)
  → /cockpit page.tsx (map view)
  → /runs page.tsx (run history table)
  → /chat page.tsx (AI Q&A)
  → /region_a-mill page.tsx (Region A-specific analysis surface)
  
  Frontend API routes (BFF) → proxy to FastAPI at NEXT_PUBLIC_API_URL
```

---

## 4. Backend Architecture

### 4.1 `src/api/` — FastAPI Application

The HTTP control plane. All external requests (from the frontend or scripts) enter here.

```
src/api/
├── app.py          ← Main FastAPI app, all route handlers, middleware
├── service.py      ← Business logic helpers: run CRUD, pipeline launch, artifact reads
├── site_service.py ← Site-scoped logic: dashboard assembly, preview, what-if simulation
└── scenario_registry.py ← Catalog of predefined scenario configs
```

Key route groups registered in `app.py`:

| Route prefix | Purpose |
|---|---|
| `GET /api/v1/dashboard` | Load current run dashboard JSON |
| `POST/GET /api/v1/jobs` | Submit/query async jobs via Academy bus |
| `GET /api/v1/jobs/{id}/stream` | SSE stream of job events |
| `GET/DELETE /api/v1/runs` | List and delete runs |
| `GET /api/v1/runs/{ref}/trace` | Execution trace for a run |
| `GET /api/v1/runs/{ref}/semantic-audit` | Graphectory semantic audit result |
| `POST /api/v1/pipeline` | Launch Phase 1 math pipeline |
| `POST /api/v1/agentic` | Launch Cognitive Board tribunal |
| `POST/GET /api/v1/site_scout` | SiteScout maps sweep |
| `POST /api/v1/site/runs` | Anchored single-site run lifecycle |
| `GET /api/v1/site/runs/{ref}/dashboard` | Site-scoped dashboard |
| `POST /api/v1/site/runs/{ref}/what-if` | What-if sensitivity simulation |
| `POST /api/v1/chat` | Streaming LLM chat (Claude / OpenAI fallback) |
| `GET /api/v1/llm-status` | LLM provider health |
| `GET /api/v1/providers/health` | Full provider health payload |
| `GET /api/v1/logs` | Pipeline/tribunal/sitescout log tail |
| `GET /api/v1/scenarios` | Scenario catalog |

CORS is configured to allow `localhost:3077` and `localhost:3000` (frontend dev ports).

### 4.2 `src/pipeline_orchestrator.py` — Phase 1 Pipeline

The core analytical pipeline. Instantiated by the API (`service.start_pipeline`) or run directly as a CLI tool or via Docker.

**Pipeline stages in sequence:**

| Sub-phase | Class | Output artifact |
|---|---|---|
| 1.1A | `TopologyExtractor` | `raw_topology.graphml` |
| 1.1B | `SpatialTensorProjector` | `metric_topology.graphml`, `network_distance_bundle.npz` |
| 1.2 | `WitnessTopologyEngine` | `topological_insights.json` |
| 1.3 | `SpatialFinancialEncoder` (GATv2) | `node_financial_scores.pt` |
| 1.4 | `ALNSSiteSelector` | `site_selection_master_plan.json` |
| 1.5 | `BusinessCaseProjector` | `business_case_projection.json` |
| 1.6 | `MonteCarloSensitivityEngine` | `sensitivity_pareto.json` (optional) |

Stage telemetry, cache keys, and artifact paths are written to `artifact_manifest.json` at completion.

### 4.3 `src/agentic_layer/` — Multi-Agent AI Layer

```
src/agentic_layer/
├── __init__.py
├── claude_provider.py      ← API key resolution, provider status tracking, OpenAI fallback
├── env_utils.py            ← Environment utilities
├── feedstock_heuristics.py ← Feedstock availability scoring
├── site_scout_agent.py     ← SiteScout: maps/web discovery agent
├── maps_provider.py        ← Google Maps / OSM POI provider
├── rag_knowledge_base.py   ← RAG corpus loader and chunked retrieval
│
├── graph/                  ← LangGraph Cognitive Board
│   ├── state.py            ← AgenticWorkflowState TypedDict (shared agent memory)
│   ├── workflow.py         ← Graph topology, load_workflow(), run_agentic_workflow()
│   ├── memory.py           ← Episode memory manager (recall past runs)
│   ├── callbacks.py        ← ObservableAgentCallbackHandler (LangGraph callbacks)
│   ├── rag_sourcing.py     ← RAG document sourcing for agent context
│   │
│   ├── agents/             ← Specialist agent implementations
│   │   ├── supervisor.py       ← Hub: LLM routing decisions, supervisor_decide/route
│   │   ├── data_agent.py       ← Validates pipeline artifacts, regulatory data
│   │   ├── pre_flight.py       ← Pre-flight checks before pipeline
│   │   ├── cfo_agent.py        ← Financial case validation (DCF, IRR, ROI)
│   │   ├── risk_agent.py       ← Risk identification and scoring
│   │   ├── chemistry_agent.py  ← Biogas process chemistry validation
│   │   ├── logistics_agent.py  ← Supply chain and logistics analysis
│   │   ├── neuro_logistics.py  ← Neuro-symbolic CARM logistics agent (V6)
│   │   ├── debate_orchestrator.py ← Adversarial debate tribunal (bull/bear)
│   │   ├── synthesizer.py      ← Narrative investment memo generator
│   │   └── auditors.py         ← Audit helper functions
│   │
│   └── tools/              ← Agent-facing tool implementations
│       ├── llm_factory.py      ← LLM provider selection (Claude/OpenAI/Ollama)
│       ├── backend_tools.py    ← Tools to read artifacts, query data
│       └── pipeline_runner.py  ← Subprocess wrapper for launching Phase 1
│
├── mcp/                    ← Model Context Protocol server
│   └── server.py           ← MCP endpoint (exposes tools to Claude Desktop etc.)
│
├── meta_tools/             ← Higher-order tool bundles
│   ├── bundles.py          ← Predefined tool collections
│   └── registry.py         ← Tool registration and lookup
│
└── training/               ← Agent training utilities
    ├── marl_debater.py     ← Multi-agent reinforcement learning debater scaffold
    └── synthetic_scenarios.py ← Synthetic scenario generation for training data
```

#### Cognitive Board workflow topology (V6)

```
START
  │
  ▼
supervisor  ──────────────────────────────────────────────┐
  │                                                       │
  ├─► data_agent          → supervisor                    │
  ├─► pipeline_execution  → supervisor                    │
  ├─► logistics_agent     → supervisor                    │
  ├─► neuro_logistics_agent → supervisor                  │
  ├─► chemistry_agent     → supervisor                    │
  ├─► debate_tribunal     → supervisor                    │
  ├─► narrative_agent     → END  (terminal)               │
  └─► FINISH              → END                           │
        ▲                                                 │
        └─────────────────────────────────────────────────┘
```

The supervisor uses Claude to decide which specialist to invoke next. Max 10 iterations prevent infinite loops. Deterministic fallback operates when no LLM is available.

### 4.4 `src/business_case/` — Financial Modeling

```
src/business_case/
├── assumptions.py           ← Loads config/business_case_assumptions.json
├── ci_score.py              ← Composite investment score (CI) calculator
├── dcf_calculator.py        ← Discounted cash flow analysis engine
├── infrastructure_context.py ← Infrastructure cost context
├── pipeline_router.py       ← Routes to correct pipeline variant
├── projector.py             ← BusinessCaseProjector (main orchestrator)
├── registry_builder.py      ← Builds the business context registry
├── sez.py                   ← Special Economic Zone benefit calculations
├── thermo_oracle.py         ← Thermodynamic energy yield estimates
└── assets/                  ← Reference data assets (PDFs, lookup tables)
```

### 4.5 `src/spatial_metric/` — Spatial Analysis

```
src/spatial_metric/
├── graph_extractor.py    ← TopologyExtractor: downloads and processes OSM road network
├── tensor_projector.py   ← SpatialTensorProjector: all-pairs shortest-path distance matrix
├── distance_bundle.py    ← Sparse MSSP distance bundle format
├── poi_registry.py       ← Point-of-interest registry (mills, ports, substations)
├── feedstock_inventory.py   ← Client (client) feedstock inventory loader
└── assets/               ← Reference shapefiles, KML boundaries
```

### 4.6 `src/topology/` — Topological Data Analysis

```
src/topology/
├── filtration_engine.py    ← WitnessTopologyEngine: TDA witness complex filtration
└── persistence_analyzer.py ← Persistent homology analysis (Betti numbers, death/birth)
```

### 4.7 `src/neural_graphs/` — Graph Neural Network

```
src/neural_graphs/
├── gat_encoder.py      ← SpatialFinancialEncoder: GATv2 graph attention network
├── dataset_builder.py  ← Builds PyTorch Geometric dataset from spatial graph
└── assets/             ← Model weights, embeddings (if present)
```

### 4.8 `src/heuristics/` — Combinatorial Optimization

```
src/heuristics/
├── site_selector.py        ← ALNSSiteSelector: Adaptive Large Neighbourhood Search
├── alns_solver.py          ← Core ALNS destroy/repair operators
└── monte_carlo_engine.py   ← MonteCarloSensitivityEngine: NPV/IRR sensitivity sweep
```

### 4.9 `src/config/` — Configuration and Runtime Infrastructure

```
src/config/
├── settings.py       ← Global config object (config.*), city slug utilities, JSON I/O
├── runtime.py        ← RunContext dataclass, build_run_context(), path management
├── cache_manager.py  ← StageCacheManager, write_artifact_manifest()
├── logger.py         ← Structured logging, RunStatusTracker, run status JSON
├── acceleration.py   ← Hardware acceleration profile (CPU/GPU/MPS detection)
└── performance.py    ← Stage telemetry, progress estimation, thread budget
```

### 4.10 `src/runtime/` — Async Runtime Subsystems

The runtime layer contains several independent subsystems responsible for async job management, state auditing, policy enforcement, and persistence.

```
src/runtime/
│
├── academy/                ← Job Bus and async execution framework
│   ├── schemas.py          ← RunJob, JobEvent Pydantic models
│   ├── job_bus.py          ← LocalJsonJobBus + RedisJobBus (adapter pattern)
│   ├── worker.py           ← Background worker (polls job bus, executes jobs)
│   ├── executor.py         ← Executes individual job types
│   ├── events.py           ← Job event constructors
│   ├── locks.py            ← File-based distributed lock
│   ├── mailbox.py          ← Per-run message mailbox (cancel signals etc.)
│   └── job_bus.py          ← build_job_bus() factory (local or Redis)
│
├── artifacts/              ← Artifact store
│   ├── store.py            ← Local filesystem artifact store
│   └── s3_store.py         ← S3-compatible artifact store (production)
│
├── graphectory/            ← Semantic audit engine
│   ├── semantic_checks.py  ← Individual semantic validation rules
│   ├── consensus_detector.py ← Checks for agent consensus in debate
│   ├── evidence_coverage.py  ← Verifies artifact evidence breadth
│   └── state_graph_auditor.py ← GraphectoryAuditor: orchestrates all checks
│
├── halo/                   ← Pipeline DAG and scheduling
│   ├── dag.py              ← PipelineDAG: directed acyclic graph of pipeline stages
│   ├── scheduler.py        ← build_pipeline_dag(): constructs DAG manifest
│   ├── executor.py         ← DAG-aware stage executor
│   ├── resource_model.py   ← Resource requirements per stage
│   └── cache_keys.py       ← Cache key derivation per DAG node
│
├── persistence/            ← Database persistence
│   └── postgres.py         ← PostgreSQL run metadata store
│
├── policy/                 ← Policy engine for launch governance
│   ├── schemas.py          ← PolicyDecision model
│   ├── rules.py            ← Concrete policy rules
│   ├── engine.py           ← PolicyEngine: evaluates rules, asserts allowed
│   └── decision_log.py     ← Policy decision audit log
│
├── runs/                   ← Run repository
│   └── repository.py       ← RUN_REPOSITORY: run CRUD, artifact catalog
│
├── security/               ← Auth
│   └── auth.py             ← auth_mode(), resolve_auth_context()
│
└── topaz/                  ← Routing utilities
    └── router.py           ← Topaz router (internal request routing helpers)
```

**Academy Job Bus** is the key async contract. `LocalJsonJobBus` persists jobs as JSON files under `data/runtime/academy/`. A `RedisJobBus` adapter is present for production use (requires `WTB_ACADEMY_BUS=redis` and `WTB_REDIS_URL`).

---

## 5. Frontend Architecture

### 5.1 Overview

The frontend is a **Next.js 15 App Router** application written in TypeScript, styled with Tailwind CSS, using deck.gl for maps and Recharts for charts.

It communicates with the Python backend exclusively through its own **BFF (Backend For Frontend) API routes** under `frontend/src/app/api/`. These routes proxy to `NEXT_PUBLIC_API_URL` (the FastAPI server).

Frontend runs on port `3077` (configured in `next.config.mjs`).

### 5.2 Page Structure

```
frontend/src/app/
├── layout.tsx           ← Root layout: fonts, StoreProvider wrapper
├── page.tsx             ← Home — platform overview, run catalog, LLM health, workflow entry
├── globals.css          ← Global Tailwind CSS base
│
├── site/page.tsx        ← "Decision Room" — primary operator workflow surface
│                            Runs full lifecycle: discovery → optimization → tribunal → verdict
├── cockpit/page.tsx     ← Map cockpit view (deck.gl interactive map)
├── tribunal/page.tsx    ← AI debate theater — agent verdicts, debate transcript
├── runs/page.tsx        ← Run history table, run management
├── chat/page.tsx        ← LLM-powered Q&A on run data
├── region_a-mill/page.tsx  ← Region A-specific mill analysis surface
│
└── api/                 ← BFF API routes (Next.js server-side, proxy to FastAPI)
    ├── agentic/route.ts
    ├── chat/route.ts
    ├── dashboard/route.ts
    ├── final-memo/route.ts
    ├── site_scout/route.ts
    ├── llm-status/route.ts
    ├── logs/route.ts
    ├── pipeline/route.ts
    ├── pipeline/status/route.ts
    ├── scenarios/route.ts
    ├── jobs/[jobId]/events/route.ts
    ├── jobs/[jobId]/stream/route.ts
    ├── runs/route.ts
    ├── runs/[runRef]/route.ts
    ├── runs/[runRef]/semantic-audit/route.ts
    ├── runs/[runRef]/trace/route.ts
    ├── runs/stage-history/route.ts
    ├── site/preview/route.ts
    ├── site/runs/route.ts
    ├── site/runs/[runRef]/artifacts/route.ts
    ├── site/runs/[runRef]/dashboard/route.ts
    └── site/runs/[runRef]/what-if/route.ts
```

### 5.3 Component Structure

```
frontend/src/components/
│
├── nav/
│   └── AppNav.tsx              ← Top navigation bar with active page highlighting
│
├── platform/
│   ├── ActionCard.tsx          ← Generic action tile
│   └── StatusBadge.tsx         ← Status indicator (ok/running/error/warning/idle)
│
├── providers/
│   └── StoreProvider.tsx       ← Zustand store hydration wrapper
│
├── map/                        ← deck.gl map components
│   ├── CockpitMap.tsx          ← Full map canvas with layers
│   ├── SafeCockpitMap.tsx      ← SSR-safe map wrapper
│   ├── LayerToggle.tsx         ← Map layer visibility controls
│   ├── MapTooltip.tsx          ← Hover tooltip
│   ├── PhaseSlider.tsx         ← Timeline phase slider
│   ├── PipelineControls.tsx    ← Pipeline launch controls on map
│   ├── TerrainSourceBadge.tsx
│   └── useDeckLayers.ts        ← Hook: builds deck.gl layer configs
│
├── sidebar/                    ← Executive dashboard sidebar
│   ├── ExecutiveSidebar.tsx    ← Container for financial KPIs
│   ├── CIScoreGauge.tsx        ← Composite Investment score gauge
│   ├── MetricCard.tsx          ← Single KPI display card
│   ├── NPVCurveChart.tsx       ← NPV vs. discount rate chart
│   └── ROIWaterfallChart.tsx   ← ROI waterfall breakdown
│
├── site/                       ← Decision Room panel components
│   ├── DecisionHero.tsx        ← Top verdict banner
│   ├── WorkflowRail.tsx        ← Left-rail workflow step navigator
│   ├── DiscoveryPanel.tsx      ← Candidate discovery and approval
│   ├── OptimizationPanel.tsx   ← Pipeline math results display
│   ├── TribunalDecisionPanel.tsx ← Tribunal verdict summary
│   ├── InvestmentMemoPanel.tsx ← Rendered investment memo
│   ├── AgenticTracePanel.tsx   ← Agent execution trace
│   ├── ArtifactInspector.tsx   ← Raw artifact browser
│   ├── CandidateComparisonDrawer.tsx ← Side-by-side candidate compare
│   ├── CognitiveBoard.tsx      ← Cognitive board status view
│   ├── EvidenceRibbon.tsx      ← Evidence source ribbon
│   ├── NarrativeStack.tsx      ← Stacked narrative/memo display
│   ├── OnboardingGuide.tsx     ← First-run onboarding
│   ├── RunNarrativePanel.tsx   ← Per-run narrative view
│   ├── RunReadinessStrip.tsx   ← Run readiness indicator
│   ├── RunSwitcher.tsx         ← Switch between run references
│   ├── WhatIfPanel.tsx         ← What-if sensitivity controls
│   ├── AgentVerdictBadge.tsx
│   └── charts/
│       ├── MonteCarloHistogram.tsx  ← NPV distribution chart
│       ├── RevenueWaterfallChart.tsx
│       └── WasteFlowSankey.tsx     ← Feedstock flow Sankey diagram
│
├── tribunal/                   ← Tribunal theater components
│   ├── DebateTheater.tsx       ← Full debate transcript renderer
│   ├── AgentReportCard.tsx     ← Individual agent verdict card
│   ├── RiskFlagChips.tsx       ← Risk flag pill chips
│   └── VerdictHero.tsx         ← Final verdict hero banner
│
├── cognitive-board/            ← Cognitive board components
│   ├── CognitiveBoard.tsx
│   ├── AgentOrganigram.tsx     ← Agent hierarchy visualization
│   ├── AgentVerdictBadge.tsx
│   ├── DebateRoundSummary.tsx
│   └── WhatIfPanel.tsx
│
├── chat/                       ← Chat interface components
│   ├── ChatInterface.tsx
│   ├── MessageBubble.tsx
│   ├── ScenarioDeltaCard.tsx
│   ├── SuggestedQuestions.tsx
│   └── ToolExecutionCard.tsx
│
├── ui/                         ← Shared primitive UI components
│   ├── Toast.tsx
│   ├── badge.tsx
│   ├── card.tsx
│   ├── separator.tsx
│   └── tooltip.tsx
│
└── KeyboardShortcuts.tsx       ← Global keyboard shortcut handler
```

### 5.4 Hooks

```
frontend/src/hooks/
├── useActiveRunDashboard.ts    ← Polls active run dashboard data
├── useCollapseState.ts         ← Panel collapse/expand state
├── useJobPolling.ts            ← Polls job status by job ID
├── useJobStream.ts             ← Consumes SSE job event stream
├── usePolling.ts               ← Generic interval polling utility
├── useRunArtifacts.ts          ← Fetches run artifact catalog
├── useRunCatalog.ts            ← Fetches and caches run list
├── useRunSemanticAudit.ts      ← Fetches semantic audit for a run
├── useRunTrace.ts              ← Fetches execution trace for a run
└── useStageHistory.ts          ← Fetches per-stage duration history
```

### 5.5 Lib Layer

```
frontend/src/lib/
├── api/
│   ├── errors.ts           ← Standardized API error types
│   ├── jobs.ts             ← Job submission and polling API calls
│   ├── providers.ts        ← LLM provider status API calls
│   ├── runs.ts             ← Run CRUD API calls
│   └── site.ts             ← Site run lifecycle API calls
│
├── server/
│   ├── fastapi.ts          ← Server-side fetch wrapper for FastAPI
│   ├── backendStatus.ts    ← Backend availability probe
│   └── llmStatus.ts        ← LLM provider status fetch
│
├── colorConstants.ts       ← Design system color tokens
├── dashboardEmpty.ts       ← Empty dashboard state factory
├── dashboardLoader.ts      ← Dashboard data loading utilities
├── dataResolver.ts         ← Resolves data fields from raw API responses
├── defaultScenario.ts      ← Default scenario config and types
├── designTokens.ts         ← Design token values
├── devexParser.ts          ← DEVEX financial spreadsheet parser
├── exportRunPdf.ts         ← PDF export utility for run reports
├── financialRecalculator.ts ← Client-side financial what-if recalculation
├── sanitizeMemo.ts         ← Sanitizes LLM-generated memo HTML
├── siteDashboardAdapter.ts ← Adapts raw API response to frontend dashboard model
├── transformers.ts         ← Data transformation utilities
├── upgradingParser.ts      ← Parses upgrading/biomethane parameters
└── utils.ts                ← General utilities (cn(), etc.)
```

### 5.6 State Management

```
frontend/src/store/
└── useDashboardStore.ts    ← Zustand store: activeRunRef, dashboard state

frontend/src/types/
└── dashboard.ts            ← TypeScript types for dashboard data model
```

---

## 6. Data Layer

The data directory follows a layered pipeline structure.

```
data/
├── 00_client_inputs/       ← Raw client-provided data (read-only reference)
│   ├── feedstock/          ← Palm mill feedstock CSVs, KML boundaries, PDFs
│   ├── financials/         ← Business case assumptions, DEVEX spreadsheets
│   ├── infraestructure/    ← Gas pipeline specs, infrastructure maps
│   └── thermodynamics/     ← Biogas calculator PDFs, thermodynamic specs
│
├── 01_raw/                 ← Extracted raw data from OSM/client inputs
│   ├── overpass_raw_dump.osm     ← OpenStreetMap Overpass API dump
│   └── raw_topology.graphml      ← Extracted road network topology
│
├── 02_interim/             ← Processed intermediate artifacts
│   ├── business_context_registry.json
│   ├── dynamic_poi_registry.json
│   ├── metric_topology.graphml
│   ├── network_distance_bundle.npz
│   ├── node_index_mapping.json
│   ├── poi_registry.json
│   ├── snapped_client_features.json
│   └── thermo_feedstock_registry.json
│
├── 03_processed/           ← Final analysis outputs
│   ├── business_case_projection.json
│   ├── dcf_analysis.json
│   ├── node_financial_scores.pt
│   ├── sensitivity_pareto.json
│   ├── single_site_poc.json
│   ├── site_selection_master_plan.json
│   └── topological_insights.json
│
├── 04_external/            ← Externally sourced/synthetic reference data
│   └── synthetic_contexts/
│       └── country_a_region_a_business_context.json
│
├── scenarios/              ← Per-city/per-scenario run archives
│   └── {city-slug}/
│       └── runs/
│           └── {run-ref}/      ← Per-run artifact directory
│               ├── 01_raw/
│               ├── 02_interim/
│               ├── 03_processed/
│               ├── logs/
│               └── manifests/
│                   └── artifact_manifest.json
│
└── runtime/                ← Live runtime state (not committed)
    ├── academy/            ← Job bus state (jobs/, events/ JSON files)
    ├── logs/               ← Pipeline and agent log files
    └── status/             ← Run status JSON files
```

The `data/scenarios/` directory is the run repository. Each run is identified by a `run_ref` (timestamp-based slug), and contains its own copy of the pipeline's artifacts and logs.

---

## 7. Configuration and Environment

### 7.1 Root-level config

| File | Purpose |
|---|---|
| `.env` | Live environment variables (API keys, paths, feature flags) |
| `.env.example` | Template — documents all required and optional variables |
| `config/business_case_assumptions.json` | Financial model parameters (CAPEX, OPEX, IRR targets, etc.) |
| `pytest.ini` | Pytest test runner configuration |
| `requirements.txt` | Python dependency list |

### 7.2 Key environment variables (from `.env.example`)

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` / `CLAUDE_API_KEY` | Anthropic Claude access |
| `OPENAI_API_KEY` | OpenAI fallback LLM |
| `NEXT_PUBLIC_API_URL` | FastAPI backend URL (used by Next.js BFF routes) |
| `DATA_ROOT` | Override default data directory path |
| `WTB_REDIS_URL` / `REDIS_URL` | Redis URL for production Academy job bus |
| `WTB_ACADEMY_BUS` | `local` (default) or `redis` |
| `WTB_TESTING_MODE` | Skip external provider calls in tests |
| `WTB_SKIP_OVERWRITE_VALIDATION` | Bypass run overwrite check |
| `WTB_AUTH_MODE` | Auth mode: `off` / `dev` / `token` |

### 7.3 Frontend config

```
frontend/
├── next.config.mjs         ← Next.js config (port 3077, API rewrites)
├── tsconfig.json           ← TypeScript compiler options
├── postcss.config.mjs      ← PostCSS (Tailwind)
├── components.json         ← shadcn/ui component configuration
└── .eslintrc.json          ← ESLint rules
```

---

## 8. Scripts and Automation

### 8.1 `scripts/` — PowerShell Pipeline Automation

```
scripts/
├── run-pipeline.ps1         ← Launches Phase 1 pipeline with configurable args
├── run-agentic-workflow.ps1 ← Launches Cognitive Board workflow
├── run-tests.ps1            ← Runs pytest test suite
├── clean-workspace.ps1      ← Clears cache, logs, and runtime state
├── reset-demo-state.ps1     ← Resets data to demo baseline
└── reset-run-state.ps1      ← Deletes runs to allow fresh start
```

### 8.2 `ops/windows/` — Machine Setup (Windows)

```
ops/windows/
├── prepare-machine.ps1          ← Master setup: installs deps, configures environment
├── audit-machine.ps1            ← Reports installed software, Python, CUDA state
├── install-poppler.ps1          ← Installs Poppler PDF library
├── add-defender-exclusions.ps1  ← Adds WTB dirs to Windows Defender exclusions
├── remove-defender-exclusions.ps1
├── set-pagefile-systemmanaged.ps1 ← Sets pagefile for large memory workloads
└── README.md
```

### 8.3 `Dockerfile`

Single-stage Python 3.12-slim image. Runs Phase 1 pipeline directly:

```
CMD ["python", "-m", "src.pipeline_orchestrator",
     "--city", "Region A-Country C Regional Link",
     "--storage-mode", "versioned"]
```

No frontend build is included in this Dockerfile. It is for the backend pipeline only.

---

## 9. Testing Structure

```
tests/
├── conftest.py                          ← Shared fixtures, test configuration
├── test_acceleration_runtime.py         ← Hardware acceleration profile tests
├── test_agentic_workflow.py             ← Cognitive Board workflow integration tests
├── test_api_app.py                      ← FastAPI route unit tests
├── test_debate_agents.py                ← Debate tribunal agent tests
├── test_enterprise_runtime.py           ← Academy job bus / runtime tests
├── test_graph_extractor_runtime.py      ← TopologyExtractor tests
├── test_llm_provider_policy.py          ← LLM provider selection and policy tests
├── test_machine_prep.py                 ← Machine preflight check tests
├── test_persistence_analyzer.py         ← TDA persistence analyzer tests
├── test_pipeline_orchestrator_cli.py    ← CLI argument parsing and pipeline tests
├── test_runtime_optimization.py         ← Runtime optimization and thread budget tests
├── test_scenario_runtime.py             ← Scenario registry and run context tests
├── test_spatial_metrics.py              ← Spatial metric calculation tests
└── test_sparse_distance_backend.py      ← Sparse MSSP distance backend tests
```

Test runner is configured in `pytest.ini`. The `WTB_TESTING_MODE=1` flag disables external API calls so tests can run without API keys.

---

## 10. Documentation Structure

```
docs/
├── README.md                ← Docs index
├── agents/                  ← Agentic stack
├── api/                     ← API reference + MCP tools
├── architecture/            ← System topology, module map, this file
├── contributing/            ← AI-assistant instructions, standards, branching model
├── improvements/baselines/  ← Phase-0 characterization baseline (a test fixture)
├── onboarding/              ← Quickstart + repository tour
├── operations/              ← Runbooks, environment variables, testing
├── technical/               ← Topic-specific deep dives
└── workflows/               ← Operator workflows
```

Plans, reports, sign-offs, deliverables and dossiers moved to docs-vault on 2026-09-13 (index); `docs/` keeps only what the doc-reference gate verifies.

---

## 11. Dependency and Package Management

### Python (`requirements.txt`)

Key dependency groups (inferred from source imports):

| Category | Packages |
|---|---|
| HTTP server | `fastapi`, `uvicorn`, `sse-starlette`, `httpx` |
| LLM / AI | `anthropic`, `openai`, `langgraph`, `langchain` |
| Spatial / Graph | `osmnx`, `networkx`, `scipy`, `numpy` |
| ML / Neural | `torch`, `torch-geometric` |
| Data | `pandas`, `pydantic` |
| PDF parsing | `pdfplumber`, `pypdf` (+ bundled `poppler`) |
| Persistence | `psycopg2` / `asyncpg` (PostgreSQL) |
| Optional | `redis` (for `RedisJobBus`) |

### JavaScript / TypeScript (`frontend/package.json`)

Key dependency groups (inferred from source imports):

| Category | Packages |
|---|---|
| Framework | `next`, `react`, `react-dom` |
| Maps | `deck.gl`, `mapbox-gl` |
| Charts | `recharts`, `d3` |
| State | `zustand` |
| Styling | `tailwindcss`, `lucide-react` |
| UI primitives | `shadcn/ui` (badge, card, separator, tooltip) |
| HTTP | Native `fetch` (via Next.js) |

---

## 12. Cross-Module Dependency Diagram

```
                    ┌────────────────────┐
                    │   Next.js Frontend  │
                    │  (Decision Room UI) │
                    └────────┬───────────┘
                             │ HTTP (BFF API routes)
                             ▼
                    ┌────────────────────┐
                    │   FastAPI Backend   │   ◄── src/api/app.py
                    │  src/api/app.py    │
                    └──┬─────┬─────┬────┘
                       │     │     │
          ┌────────────┘     │     └──────────────┐
          │                  │                    │
          ▼                  ▼                    ▼
  ┌───────────────┐  ┌──────────────┐   ┌────────────────┐
  │ Phase 1 Math  │  │  Cognitive   │   │  Academy       │
  │   Pipeline    │  │  Board       │   │  Job Bus       │
  │ (orchestrator)│  │ (LangGraph)  │   │ (async jobs)   │
  └───────┬───────┘  └──────┬───────┘   └────────────────┘
          │                  │
   ┌──────┴──────┐     ┌────┴──────────────┐
   │ Spatial /   │     │ Agent specialists: │
   │ Topology /  │     │ - supervisor       │
   │ GNN /       │     │ - cfo_agent        │
   │ ALNS /      │     │ - risk_agent       │
   │ BusinessCase│     │ - chemistry_agent  │
   └──────┬──────┘     │ - logistics_agent  │
          │            │ - debate_tribunal  │
          ▼            │ - synthesizer      │
   ┌─────────────┐     └────────┬───────────┘
   │  data/      │              │
   │ scenarios/  │◄─────────────┘
   │ {run-ref}/  │   (both systems write artifacts
   │ artifacts   │    to the same run directory)
   └─────────────┘
```

**Dependency direction:**
- Frontend depends on FastAPI (never the reverse).
- FastAPI orchestrates both the pipeline and the agentic layer.
- Both the pipeline and the agentic layer write artifacts to the same run directory under `data/scenarios/`.
- The agentic layer's `pipeline_runner.py` can spawn the Phase 1 pipeline as a subprocess.
- The `config/` module is imported by nearly all backend modules.
- The `runtime/` module is imported by `api/` and the agentic layer but not directly by the pipeline stages.

---

## 13. Current Architectural Observations

### Confirmed architectural facts

1. **Run-as-file-system pattern:** All pipeline and tribunal outputs are written to disk as JSON/GraphML/NPZ/PT files under `data/scenarios/{city-slug}/runs/{run-ref}/`. There is no database as the primary artifact store — PostgreSQL (`runtime/persistence/postgres.py`) exists but appears supplementary.

2. **Dual entry points for pipeline launch:** The Phase 1 pipeline can be started (a) directly via CLI (`python -m src.pipeline_orchestrator`), (b) via FastAPI POST `/api/v1/pipeline`, (c) from within the Cognitive Board via `pipeline_runner.py` subprocess call.

3. **Academy job bus is local-first:** `LocalJsonJobBus` is the default and uses the filesystem. `RedisJobBus` exists as a production upgrade path, gated by `WTB_ACADEMY_BUS=redis`.

4. **Chat streaming is server-to-client streaming:** The `/api/v1/chat` route returns a `StreamingResponse` that pipes Claude's text stream token-by-token. The frontend consumes this as a plain text stream.

5. **SSE for job events:** Job progress is exposed via Server-Sent Events at `/api/v1/jobs/{id}/stream`, consumed by `useJobStream.ts`.

6. **Provider fallback chain:** Claude (primary) → OpenAI GPT-4o-mini (fallback, if `OPENAI_API_KEY` present) → deterministic stub. Status is written to a status file polled by the frontend.

7. **Supervisor LLM-driven routing:** The Cognitive Board supervisor makes routing decisions using Claude. If no LLM is available, a deterministic fallback sequence runs all specialists linearly.

8. **Policy engine pre-flight:** Before launching a pipeline or tribunal, `PolicyEngine.evaluate_pipeline_launch()` / `evaluate_tribunal_start()` checks policy rules. Policy decisions are returned in the API response and stored with the run.

9. **Graphectory semantic audit:** After a run, `GraphectoryAuditor.audit()` performs semantic checks (evidence coverage, consensus, completeness) and returns a structured audit report accessible at `/api/v1/runs/{ref}/semantic-audit`.

10. **SiteScout as preflight:** For anchored single-site runs (`/api/v1/site/runs`), SiteScout must run first (maps sweep) to produce a candidate registry. The second call with `sourceRunRef` then launches the full math pipeline.

### Reasonable architectural interpretations

- The `runtime/halo/` DAG subsystem appears designed for future parallel stage execution. Currently the pipeline runs stages sequentially in `pipeline_orchestrator.py`, but `build_pipeline_dag()` generates a DAG manifest used only in the artifact manifest metadata.
- `runtime/topaz/router.py` is present but its role is not explicitly connected to any active route in the current codebase. Likely an internal routing abstraction for future multi-city or multi-tenant scenarios.
- The `training/` subpackage (`marl_debater.py`, `synthetic_scenarios.py`) suggests future MARL/RL-based agent training is planned but not yet wired into the main execution paths.
- runtime/artifacts/s3_store.py indicates a production S3 artifact store is planned but not wired by default.

---

## 14. Unclear or Inconsistent Areas

- **`src/agentic_layer/mcp/server.py`**: A Model Context Protocol server is present but its connection to the main execution flow is not visible from `app.py`. It may be intended for Claude Desktop integration or future tool exposure.
- **`runtime/halo/executor.py`**: DAG-aware stage execution logic exists but the current `pipeline_orchestrator.py` runs stages imperatively. It is unclear whether `halo/executor.py` is actively used or is a planned replacement.
- **`cache/` directory at root**: Used by the pipeline's `StageCacheManager`, but the exact caching scheme (content-addressed vs. path-based) requires reading `cache_manager.py` in detail.
- **`data/04_external/synthetic_contexts/`**: Contains one synthetic JSON context for Country A/Region A. How this feeds into the RAG pipeline is not fully clear from directory inspection alone.
- **`src/agentic_layer/graph/agents/auditors.py`**: Present alongside other agents but not registered in `workflow.py`'s `load_workflow()`. Likely used as helper functions rather than a graph node.
- **PostgreSQL persistence (`runtime/persistence/postgres.py`)**: Present but it is not clear from `app.py` whether it is actively used or reserved for production.

---

## 15. Recommended Next Documentation Improvements

1. **Add an `ADR/` directory** (Architectural Decision Records) to capture key design decisions: file-based run storage vs. database-first, LangGraph over custom orchestration, ALNS over integer programming, etc.
2. **Document the data schema** for `artifact_manifest.json`, `site_selection_master_plan.json`, and `business_case_projection.json` — these are the primary pipeline outputs consumed by the frontend.
3. **Clarify the Halo DAG executor** — document whether it is a future replacement for the imperative pipeline or a currently active parallel execution engine.
4. **MCP server documentation** — document how `src/agentic_layer/mcp/server.py` is meant to be deployed and what tools it exposes.
5. **Frontend environment variables** — document all `NEXT_PUBLIC_*` variables and their defaults in one place.
6. **Sequence diagrams** for the two primary run modes: (a) `anchored_single_site` SiteScout → pipeline → tribunal flow, and (b) CLI-only Phase 1 pipeline.
7. **Training infrastructure** — clarify the scope and status of `agentic_layer/training/` and whether `marl_debater.py` is currently used or is a future research scaffold.
8. **Test coverage map** — add a document or CI badge showing which modules have test coverage and which do not (e.g., `topology/`, `neural_graphs/`, `runtime/halo/`).
