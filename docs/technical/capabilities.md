# Biomethane Planner — Technical & Visual Capabilities

**Last Updated:** 2026-06-16
**Repository Status:** Production-ready operator PoC (Mode A) + experimental 24/7 **Autonomous Feedstock Swarm** (Mode B, shadow-by-default). `SpatialIntelligenceWorkflow` is the only orchestration boundary for operator runs. 16-phase SiteScout rollout signed off; all 15 research-roadmap items shipped; multi-country generalisation (S1-S4) closed 2026-05-26; **Autonomous Feedstock Swarm Phase 1-5 + Flow-1 multi-agent build (M1-M8) shipped 2026-06-04 → 2026-06-16**; **BrightData retired 2026-06-04** (Google Places primary). Deliverable 4 (four-site Region A study) shipped 2026-05-22.

## Executive Summary

Biomethane Planner is an enterprise-grade decision-support platform for waste-to-biomethane (WTB) infrastructure planning. The system combines non-Euclidean spatial optimisation, multi-agent reasoning, persistent cross-run knowledge, satellite-grade evidence, and executive dashboarding to enable rapid site selection, financial modeling, due-diligence review, and portfolio optimisation across global geographies.

**Core value proposition:**

- Automated discovery and verification of feedstock supply across global geographies
- Spatial optimisation of hub-and-satellite networks on non-Euclidean road metrics with elevation cost
- Multi-agent due-diligence (seven specialists) plus adversarial CFO/Risk tribunal with N-run consensus
- Cross-run, multi-tenant Knowledge Graph for portfolio-scale learning
- Executive-quality dashboard with real-time SSE streams, what-if recalculation, and PDF memo export
- Portfolio optimisation surface (mean-variance + efficient frontier) for capital-allocation decisions
- **24/7 Autonomous Feedstock Swarm (Mode B)** that walks the planet feedstock-by-feedstock, accumulates a persistent Neo4j Knowledge Graph, and is governed by atomic cost-unit + USD budget ceilings (shadow-by-default; see [Autonomous Feedstock Swarm](autonomous-feedstock-swarm.md))

---

## 1. Technical Capabilities

### 1.1 Spatial & Geographic Analysis

**Road Network Extraction**

- OSM via Overpass (multi-mirror with fallback, last-success memory, retry/backoff)
- OSMnx-driven road graph extraction with caching
- OpenTopoData elevation enrichment (per-node elevation; gradient profile)
- OSRM HTTP adapter with TTL-based tile refresh (`WTB_ROAD_NETWORK_REFRESH_DAYS=7`) and cassette playback for CI

**Metric Distance Space**

- APSP via dense Floyd-Warshall OR sparse multi-source-shortest-path (MSSP) backend (`--distance-backend mssp_sparse|dense_legacy`)
- SG/MY border-friction penalty applied during projection
- UTM auto-detection for metric CRS (override via `--metric-crs-override EPSG:32648`)
- Elevation-aware costing: `WTB_ELEVATION_PENALTY_ALPHA_UP`, `WTB_ELEVATION_PENALTY_ALPHA_DOWN`, gradient_profile master-plan block

**Hierarchical H3 Indexing** (Step 10 / Roadmap 1.1)

- Uber H3 multi-resolution cell attach on every spatial node
- Screening graph builder collapses cells at coarse resolution (r6) before optimisation; 10–67× node-count reduction
- Parent-uplift invariant: H3 hierarchy is preserved across resolutions
- Opt-in: `WTB_USE_H3_SCREENING=1`; see [technical/h3-indexing.md](h3-indexing.md)

**Topological Data Analysis**

- Ripser-based persistent homology (witness complexes)
- Floyd-Warshall metric enforcement, port-gravity warping
- Landmark/witness mode for sparse computation (`--topology-mode landmark_witness|dense_legacy`)
- Persistent H1 selector for anchor recommendation with medoid fallback

**POI Registry & Business Context**

- Carbon-rich (POME) + nitrogen-rich (poultry) co-digestion targets
- Sector-priority table for 30+ countries (ISO-2 from coordinate bbox heuristic)
- Multi-language query expansion (`PolyglotSourcing`)
- Persistent POI registry under `cache/poi_registry/`

### 1.2 Graph Neural Networks & Scoring

**GATv2 base encoder** (`src/neural_graphs/gat_encoder.py`)

- Spatial-financial encoder over road graph
- Attention-weight outputs for explainability
- Acceleration profile (CUDA / MPS / CPU autodetect; `WTB_ACCELERATION_MODE=auto`)

**Heterogeneous GNN (RGCN)** (Step 15 / Roadmap 2.2)

- 4 node types × 4 edge relations
- Backbone swap from GATv2 to relational GCN behind the same scoring contract
- Opt-in: `WTB_GNN_HETERO=1`; pure additive (returns identical contract)
- See [technical/gnn-training.md](gnn-training.md)

**Spatiotemporal GNN** (Step 14 / Roadmap 2.3)

- 12-dim monthly_index per-node features (seasonal feedstock availability)
- `TemporalEncoder` concatenated to GAT input
- Opt-in: `WTB_GNN_TEMPORAL=1`

**Verdict-driven training loop** (Step 13 / Roadmap 2.1)

- Every signed tribunal memo emits NDJSON training labels (idempotent)
- Weekly cron (`ops/cron/finetune_gatv2.cron`) gates refit on min label count
- `scripts/finetune_gatv2.py` + `scripts/train_gatv2.py` (synthetic / field_feedback / list / prune)
- Versioned model registry with warm-start, `WTB_GATV2_LOAD_LATEST=1`

### 1.3 Optimisation & Site Selection

**ALNS (Adaptive Large Neighborhood Search)**

- `src/heuristics/alns_solver.py`, `site_selector.py`
- Three solution phases: anchor → main → late
- Stochastic risk engine (conformal-prediction volatility scaling)
- Multi-phase solution structure with CI-driven scoring

**CAPEX & Trenching Model**

- Master hub: €12 M
- Satellite hub: €1.5 M
- Trenching: €80 k/km (Country A construction basis, ~45% European cost)
- Gateway-readiness bonus: €12 / ton biomass when within 15 km

**Monte Carlo Sensitivity**

- Engine: `src/heuristics/monte_carlo_engine.py`
- Gated by `WTB_ENABLE_MONTE_CARLO=1`; `WTB_MONTE_CARLO_SIMULATIONS=500` default
- Pareto frontier persisted at `<run>/03_processed/sensitivity_pareto.json`

**Portfolio Optimiser** (Step 5 / Roadmap 5.3)

- `src/heuristics/portfolio_optimizer.py` + `src/api/portfolio_service.py`
- Mean-variance (Markowitz QP) with SLSQP fallback
- Binary greedy (integer build/skip) fallback
- Efficient frontier on log-spaced risk-aversion grid; `solver_used` exposed per point
- FastAPI surface: `POST /api/v1/portfolio/optimize`, `POST /api/v1/portfolio/efficient-frontier`
- See [technical/portfolio-optimization.md](portfolio-optimization.md)

### 1.4 Financial Analysis & Projections

**DCF**

- 20-year cash-flow projection with three temporal phases (2026, 2028, 2030)
- NPV, IRR, payback, stochastic bands (P10/P50/P90)
- Risk-adjusted discount rates from conformal volatility

**Carbon Intensity (CI) Score**

- LCA-based gCO₂e/MJ score per facility pairing
- Marketability bands: premium (≤ −30), low-carbon (≤ 0), standard
- Co-digestion simulation; thermodynamic equilibrium validation

**Business-Case Assumptions** (`config/business_case_assumptions.json`)

- Versioned (`assumption_model_version`); SEZ tax rates; gateway/heat decay distances
- Sanity bounds on dry-matter and methane yield per feedstock family
- Region A defaults override for FIT rate, gate fees, land price, carbon credits, EUR/MYR FX

### 1.5 Data Ingestion & Business Context

**Multi-format ingestion**

- CSV / XLSX / PDF / PPTX via LangChain document loaders, `unstructured[pptx]`, `pypdf`, `pdf2image`
- DEVEX Excel parser (`frontend/src/lib/devexParser.ts`) extracts totalDevexEur, internalCostEur, externalCostEur
- Gas-upgrading CSV (H₂S threshold, CAPEX, OPEX) for POME-heavy blends

**External Data Integration**

- Google Places (structured POIs, primary)
- BrightData Dataset Provider (multi-keyword discovery via async snapshot + polling; Phase 17.8-D partial-fetch fallback)
- BrightData Maps Provider (Google Maps SERP via zone API)
- BrightData Places Enrichment (post-trim url_collection: phone, website, hours, rating)
- Overpass / OpenStreetMap (zero-cost; 429 → 120 s cooldown, 2× 5xx → 60 s cooldown)
- Brave Search (web evidence snippets)
- Sentinel-2 (Claude Vision optical verification), Sentinel-1 (SAR radar verification)

### 1.6 Agentic Intelligence Layer

**LangGraph V6 Cognitive Board** (supervisor-routed Plan-and-Solve)

The supervisor routes between 12 specialists:

| Node | Role |
|---|---|
| `supervisor` | CEO orchestrator (Plan-and-Solve, 7 routing rules, max 10 iterations) |
| `data_agent` | RAG audit, missing-data detection, enrichment planning |
| `pipeline_execution` | Subprocess driver for the mathematical backend |
| `logistics_agent` | TDA cocycles, pipeline routing, void geometry |
| `neuro_logistics_agent` | Neuro-symbolic CARM (Constraint-Aware Retrieval Module) |
| `chemistry_agent` | Feedstock blend, C:N ratio, Haldane toxicity |
| `regulatory_agent` | Permits, FIT rates, compliance risk |
| `environmental_agent` | EIA-style review: land use, protected areas, odour/effluent |
| `community_agent` | Social-license-to-operate, stakeholder engagement |
| `contract_agent` | Supply/off-take agreements, counterparty concentration |
| `debate_tribunal` | Adversarial CFO vs. Risk with constitutional critic (TR1–TR4) |
| `narrative_agent` | Investment memo + narrative dossier synthesis |

**Tribunal Ensemble** (Step 8.4 / Roadmap 3.2)

- N-run aggregator with weighted majority voting
- Per-run varied temperatures (0.10 → 1.00, step 0.15)
- HIGH_DISAGREEMENT_FLAG when verdict variance exceeds threshold
- Sticky-HALT conservatism: ties resolve toward HALT when P10_ROI_NEGATIVE or P10_LOSS_POSSIBLE
- `WTB_TRIBUNAL_ENSEMBLE_RUNS=5` (opt-in)
- See [technical/tribunal-ensemble.md](tribunal-ensemble.md)

**Constitutional Critic** (Step 8.3 / Roadmap 3.1)

- `tribunal_critic.py` enforces hard rules on CFO/Risk messages (TR1–TR4)
- One-shot LLM revision or pass-through flag

**SiteScout Discovery System**

- 16-phase production envelope (Phases 00–16 all signed off)
- Today / Sweet-spot / Full-power tier schedules (`WTB_SITESCOUT_TIER_SCHEDULE_KM=25,50,75`)
- Multi-provider cascade with circuit breakers
- Batch LLM qualification (`WTB_SITESCOUT_QUALIFY_WORKERS=8`, fallback `=3` for OpenAI ladder)
- Streaming NDJSON sidecar at `04_agentic/maps_candidate_registry.ndjson` (Phase 9 G-15)
- Polyglot sourcing for non-English markets
- Visual + SAR facility verification (`WTB_FACILITY_VERIFIER_VISUAL=1`)
- Cross-run KG persistence with deterministic UUID5 entity IDs

**Cross-run Knowledge Graph** (Steps 7–8 / Roadmap 4.2)

- JSON store at `cache/kg_store/v1.json` (default, PoC)
- Optional `PostgresKGStore` backend; `WTB_KG_STORE=postgres`
- 5-level entity resolution (operator override → deterministic → embedding cosine → LLM → fresh)
- Phase 17.13-B operator-grade metadata: industry_code, lat/lon, address, volume_tpd_known, source_ids
- Visualisation: `scripts/kg_visualize.py` → interactive HTML + SVG
- See [technical/knowledge-graph.md](knowledge-graph.md)

**Persistent Vector Store** (Step 7 / Roadmap 5.2)

- FAISS in-process (default)
- `PGVectorStoreAdapter` opt-in via `WTB_VECTOR_STORE=pgvector`
- HNSW + cosine; sentence-transformers/all-MiniLM-L6-v2 (384-dim)
- Multi-tenant via `WTB_TENANT_ID`, `WTB_WORKSPACE_ID`, `WTB_PROJECT_ID`
- See [technical/persistence-layer.md](persistence-layer.md)

**Prompt Caching** (Anthropic ephemeral)

- `cached_system_message()` and `cached_text_block()` wrap prompts in `cache_control: {"type":"ephemeral"}`
- Per-model floor: Sonnet/Opus 1024 tokens (~4 096 chars), Haiku 2 048 tokens (~8 192 chars)
- Override: `WTB_CACHE_CONTROL_MIN_CHARS=4096`
- Coverage test: `tests/test_prompt_caching_coverage.py`
- See [technical/prompt-caching.md](prompt-caching.md)

**LLM Provider Strategy**

- Claude (Anthropic) is the primary provider for every role
- Role-specific model knobs: `WTB_CLAUDE_REASONING_MODEL`, `WTB_CLAUDE_SUPERVISOR_MODEL`, `WTB_CLAUDE_DEBATE_MODEL`, `WTB_CLAUDE_NARRATIVE_MODEL`, `WTB_CLAUDE_VLM_MODEL`, `WTB_CLAUDE_UTILITY_MODEL`
- OpenAI fallback is opt-in (`WTB_LLM_FALLBACK_ENABLED=1`); failure modes log to `data/.llm_provider_status.json`
- Ollama autostart in `WTB_TESTING_MODE=1` for deterministic offline tests
- Cost-aware router selects Haiku for triage/qualification, Sonnet for reasoning/debate

**RAG Knowledge Base**

- Multimodal: PDFs (text + Claude Vision page extraction), PPTX, CSV
- FAISS or pgvector backend
- Scope inference from path tokens (domain, feedstock, geography)
- Graceful degradation when RAG unavailable (`WTB_ENABLE_RAG=auto`)

### 1.7 Runtime & Execution Modes

**Execution Backends**

- **Local subprocess (default).** Detached process per pipeline / SiteScout / tribunal.
- **Academy job queue.** `src/runtime/academy/` job bus, worker, executor. Local JSON queue today; Redis Streams target for production.

**Job Types**

- `pipeline`, `sitescout`, `tribunal`, `what_if`, `meta_tool`

**Run Lifecycle**

- Draft discovery runs before math execution (`mode=discovery_preflight`)
- Versioned run directories under `data/scenarios/<slug>/runs/<run_ref>/`
- `01_raw/`, `02_interim/`, `03_processed/`, `04_agentic/`, `05_knowledge_graph/`, `logs/`, `manifests/`
- Subprocess tracker for cancellation cooperation (`src/agentic_layer/services/subprocess_tracker.py`)
- Run repository facade (src/runtime/runs/repository.py)

### 1.8 Policy, Governance & Safety

**Bounded-Agentic Policy Engine**

- Launch-time and verdict-time policy checks
- `src/runtime/policy/engine.py`, `rules.py`, `decision_log.py`
- Soft warnings vs. hard blocks
- Audit log of decisions via `decision_log`

**Cognitive Circuit Breaker** (pipeline_orchestrator.py L334–355)

- Checks `04_agentic/maps_candidate_registry.json` for cognitive_failure / status=failed
- Halts ALNS + Monte Carlo if LLM provider failure detected upstream
- Prevents "ALNS on hallucinated data" failure mode

**Constitutional Critic & Hard Rules**

- `constitutional_critic.py` for SiteScout candidates
- `tribunal_critic.py` for tribunal messages (TR1: CFO citation, TR2: Risk HALT grounding, TR3: competitor sourcing, TR4: numeric traceability)

**Semantic Audit (Graphectory)**

- `src/runtime/graphectory/` — `state_graph_auditor`, `consensus_detector`, `evidence_coverage`, `semantic_checks`
- Persisted under `data/runtime/graphectory/audits/`

### 1.9 Observability & Telemetry

**Pipeline Instrumentation**

- `StageTelemetryRecorder`, `PipelineProgressEstimator`, `TerminalProgressRenderer`
- Per-stage thread budgets (`stage_thread_budget`, `--thread-profile auto|8|10|12|16`)
- Cache-key hit/miss telemetry; bottleneck summary
- Machine preflight + `prepare_machine_defaults` (Windows-first)

**Real-time Streaming** (Step 16 / Roadmap 5.1)

- `GET /api/v1/pipeline/stream` — Server-Sent Events
- `GET /api/v1/jobs/{job_id}/stream` — SSE for job events
- `GET /api/v1/site/runs/{run_ref}/site_scout/stream` — SSE for live discovery candidates
- Polling fallback at `/api/v1/pipeline/status` retained
- See [technical/streaming-surface.md](streaming-surface.md)

**Provider Health**

- `data/.llm_provider_status.json` (active provider, fallback status, last error)
- `GET /api/v1/llm-status` (Claude/OpenAI/Ollama readiness)
- `GET /api/v1/providers/health` (maps providers, RAG)

**Step Telemetry**

- `step_telemetry.py` for per-agent timing and cost tracking

---

## 2. Visual & UI Capabilities

### 2.1 Executive Decision Cockpit (`/site`)

The Decision Room is a refactored shell (`site-v2/SiteShell.tsx`) with four content slots:

- **Slot A** — Workflow rail (SOURCE → VERIFY → DEBATE → SIGN) + discovery status
- **Slot B** — Right sidebar info card (node details, artifact list, tribunal memo)
- **Slot C** — Bottom dock (pipeline progress strip, live log viewer)
- **Slot D** — Modals dock (discovery review, tribunal, what-if, artifact browser)

**Hero KPIs**

- NPV (€), IRR (%), Payback (years), ROI (%), biomethane capacity (tons/yr), CI score (gCO₂e/MJ)
- Stochastic bands (P10/P50/P90) per metric
- Verdict pill (PROCEED / CONDITIONAL / HALT)

**Evidence & Provenance Ribbon**

- Provider attribution (Google Places, BrightData, Overpass, Brave)
- Inventory fallback notifications
- Discovery plan visibility (targets, sector priorities)
- Audit-trail links to semantic audit reports

**Spatial Workspace**

- MapLibre 4.7 + Deck.gl 9.3 + react-map-gl 7.1
- Layers: POME (carbon), poultry (nitrogen), ports, facilities, arcs, terrain
- Toggleable layer set; phase slider (2026 / 2028 / 2030)
- 3D terrain (opt-in for performance)
- Click-to-inspect node details, layer popover, deck overlay

**Why-This-Network Narrative**

- Deterministic backend-generated narrative (`explainability` block)
- Bullets, facility cards, sensitivity narratives, next-best actions

**Financial Visuals**

- NPV curve chart (discount-rate sweep)
- ROI waterfall (decomposition)
- CI score radial gauge with marketability band
- DCF cash-flow series

**Chat Surface** (`/api/chat`)

- Claude Anthropic SDK with `recalculate_financials` tool
- OpenAI fallback (`WTB_LLM_FALLBACK_ENABLED=1`)
- Streams text + scenario deltas
- Driven by `financialRecalculator.ts` and `siteDashboardAdapter.ts`

### 2.2 Discovery & Staging (Decision Room modals)

- **DiscoverySheet** — bottom sheet with candidate review
- **CandidatesTable** — sortable / filterable DataTable with bulk approve/reject (Phase 17.x)
- Status taxonomy: pending_review, approved, rejected, needs_review
- Approval flows through `POST /api/site_scout` `action=update_reviews`
- Live SSE feed (`useStreamingSiteScout`) shows candidates as they're discovered

### 2.3 Run History & Inspection (`/runs`)

- DataTable of all runs (latest highlighted, sortable columns, status pills)
- Detailed run trace with stage timeline, log viewer (LogViewer.tsx — multi-source tail, live)
- Stage history endpoint (paginated, default limit 5)
- Delete with confirmation
- Bulk approval / rejection for staging

### 2.4 Tribunal & Investment Memo

- **AgentOrgigram** showing all 4–11 specialists with verdict badges
- **DebateTheater** showing CFO vs. Risk turn-by-turn with citations
- **DebateRoundSummary** with consensus indicator
- **VerdictHero** with colour-coded recommendation
- Investment memo rendered via `react-markdown` + `remark-gfm`
- PDF export via `exportRunPdf.ts` (jsPDF + html2canvas)

### 2.5 Portfolio Cockpit (`/site?mode=portfolio`)

- `PortfolioConfigPanel` — budget, risk aversion, solver type, correlation
- `EfficientFrontier` — frontier curve (risk vs return) with per-point solver_used badge
- `AllocationChart` — capital allocation per anchor (pie / bar)
- `usePortfolioOptimization` orchestrates `/api/portfolio/optimize` + `/api/portfolio/efficient-frontier` in parallel
- See [technical/portfolio-optimization.md](portfolio-optimization.md)

### 2.6 Shared UI System (`ui-v2/`)

- New design system (Slice 1.3+): Button, IconButton, Card, DataTable, StatusPill, Chip, ConfirmDialog, Dialog, Popover, Tabs
- Radix primitives + Tailwind + CVA (class-variance-authority)
- Lucide icons, Inter / Inter Tight / JetBrains Mono fonts
- Light + dark themes (theme toggle persisted)

### 2.7 SSE Live Indicators

Every streaming hook (`usePipelineStatusStream`, `useJobStream`) emits `transport: 'sse' | 'polling' | 'idle'` so the UI can show a live badge and gracefully degrade on connection loss.

### 2.8 Autonomous Feedstock Swarm Surface (`/swarm`)

`SwarmSurface.tsx` is a five-tab cockpit for the swarm (controlled tab state so cross-tab deep-links work):

- **Map** — `SwarmMap` + `SwarmRunControl` (world map of KG candidates; country checklist + Claude/DeepSeek toggle + start/stop run).
- **Monitor** — `MonitorPanel` with **Live | History** segments. Live: hero status card, throughput strip, spend, latest cycle, collapsible Advanced (model mix + agent tree). History: `DataTable` of `SwarmSession` rows from the run-session ledger (`GET /api/v1/swarm/sessions`), expandable to cycle cards.
- **Graph** — `SwarmGraphPanel` (`react-force-graph-2d`, WebGL). Server-side filter knobs: feedstock, country, predicates, min-confidence, grown-since-run, node-cap. Headline KPIs + SVG growth sparkline. Node click → detail card + Google Maps link. Backed by `GET /api/v1/kg/graph` + `GET /api/v1/kg/stats`.
- **Report** — `SwarmReportPanel` (operator run report).
- **Assistant** — `SwarmAssistantPanel`. **Multi-agent** conversational platform: a supervisor (Claude Opus) routes each turn across 4 specialists (KG Analyst · Research & RAG · Financial & Simulation · Report & Viz writer), tier-routed via DeepSeek (reasoning) + Claude Opus (synthesis), with a visible **agent-orchestration timeline** (model badges); single-agent `PlatformAssistant` is the "fast" fallback. **Persistent, resumable conversations** (sidebar: rename/delete/pin/search; `?c=` resume) backed by a Redis/JSON store. Artifact cards — chart/graph/report **+ map/table/code/image** — with PNG/PDF + whole-conversation Markdown/PDF export. Backed by `POST /api/v1/assistant/chat` + the conversation CRUD/search API (SSE). Provider toggle: Claude / DeepSeek / **Auto** (tiered).

See [technical/frontend.md — Swarm Surface](frontend.md#swarm-surface-swarm) for full interaction detail and [api/api-reference.md §10b–10d](../api/api-reference.md) for the backing endpoints.

---

## 3. Operational Capabilities

### 3.1 Scenario Management

**Predefined Scenarios**

- `global_coordinate_anchor` — arbitrary lat/lon anchor
- `region_a_country_c_regional_link` — Region A/Country C corridor
- `region_a_country_c_macro_region` — broader macro discovery
- `single_site_demo` — Region A anchored single-site baseline

**Scenario Configuration**

- Anchor coordinate, label, search radius
- Business assumptions (CAPEX, OPEX, market context — JSON, versioned)
- Provider overrides per scenario
- Synthetic market context (when primary data unavailable)

### 3.2 What-If Analysis

- `POST /api/v1/site/runs/{run_ref}/what-if`
- Parameters: gate_fee_delta_eur_ton, capex_delta_pct, electricity_price_delta_eur_mwh, carbon_price_delta_eur_ton, feedstock_availability_delta_pct, free-form prompt
- Deterministic partial rerun over the current business-case state (no full pipeline / ALNS rebuild)
- Frontend implementation also drives chat-based what-if via `financialRecalculator.ts`

### 3.3 Multi-Geography Support

**Current**

- Region A / Country C baseline scenarios
- Anchored mode for arbitrary global coordinates
- ISO-2 country detection via coordinate bbox heuristic (30+ countries)
- Sector-priority table covers MY, SG, ID, TH, VN, PH, IN, ES, etc.

**Extensibility**

- Scenario registry accepts arbitrary bounding boxes
- Sector-priority overrides via `inject_dynamic_sector_priorities()`
- Provider override hooks per region
- Polyglot sourcing for native-language search

### 3.4 Debugging & Development Support

- Structured JSON logs with correlation IDs (`src/config/logger.py`)
- Run-scoped logs at `<run>/logs/pipeline.log`, `sitescout.log`, `tribunal.log`
- LangGraph node execution traces with `ObservableAgentCallbackHandler`
- LLM call recording: model, prompts, completion tokens, latency
- Tool execution audit trail
- Phase-0 characterization tests pin baseline behaviour (`tests/test_sitescout_characterization.py`)
- Replay harness: `scripts/replay-sitescout.py [--capture-baseline]`

---

## 4. Integration Capabilities

### 4.1 External APIs & Services

**Maps & Geospatial**

- Google Places, BrightData Maps + Dataset + Enrichment, Overpass / OSM, Mapbox / MapLibre / Protomaps PMTiles
- OpenTopoData, Sentinel-2 (STAC), Sentinel-1 (SAR)

**Search**

- Brave Search, DuckDuckGo (supplementary), client inventory

**LLM Services**

- Anthropic Claude (primary; Opus 4.7 / Sonnet 4.6 / Haiku 4.5)
- OpenAI (opt-in fallback)
- Ollama (local, deterministic test mode)

**Persistence**

- FAISS (default, in-process)
- pgvector (`PGVectorStoreAdapter`, opt-in)
- PostgresKGStore (cross-run KG)
- LangGraph checkpoint-sqlite (memory) + PostgresAgenticMemory (multi-tenant)
- Redis Streams (Academy production target)
- S3-compatible object store (src/runtime/artifacts/s3_store.py)

### 4.2 FastAPI Surface (Highlights)

See [api/api-reference.md](../api/api-reference.md) for the full contract. Headline endpoints:

- `POST /api/v1/site/runs` — Global Oracle anchored launch (with policy engine)
- `POST /api/v1/pipeline` — Spatial pipeline (with cognitive circuit breaker)
- `POST /api/v1/agentic` — Tribunal workflow
- `POST /api/v1/portfolio/optimize` — Mean-variance / binary greedy
- `POST /api/v1/portfolio/efficient-frontier` — Frontier sweep
- `GET /api/v1/pipeline/stream` — SSE
- `GET /api/v1/runs/{run_ref}/semantic-audit` — Graphectory audit
- `GET /api/v1/llm-status`, `POST /api/v1/llm-status` — Provider health
- `POST /api/v1/field-feedback` — RLAIF label intake
- `POST /api/v1/site_scout` — Discovery (`maps_sweep` / `update_reviews`)
- `POST /api/v1/site_scout/entity-override` — Operator-tier KG override (level 0 of entity resolver)

### 4.3 MCP (Model Context Protocol) Server

- `src/agentic_layer/mcp/server.py` exposes ~15 deterministic WTB tools
- FastMCP framework (SSE + stdio)
- Tools: feedstock blend simulation, pipeline route calculation, CI score projection, artifact readers, metadata accessors, market intelligence
- Auth + rate-limit middleware in `src/api/app.py` for MCP routes

### 4.4 Frontend BFF Routes (Highlights)

- `/api/pipeline/stream`, `/api/pipeline/status`, `/api/pipeline`
- `/api/runs`, `/api/runs/[runRef]/trace`, `/api/runs/[runRef]/semantic-audit`, `/api/runs/stage-history`
- `/api/site/preview`, `/api/site/runs`, `/api/site/runs/[runRef]/dashboard`, `/api/site/runs/[runRef]/what-if`
- `/api/portfolio/optimize`, `/api/portfolio/efficient-frontier`
- `/api/site_scout` (GET / POST)
- `/api/chat` (Claude + OpenAI fallback with `recalculate_financials` tool)
- `/api/llm-status`, `/api/logs`, `/api/dashboard`, `/api/scenarios`, `/api/agentic`, `/api/final-memo`
- `/api/kg-graph`, `/api/kg-stats` — proxy `GET /api/v1/kg/graph` and `GET /api/v1/kg/stats` for the Graph tab
- `/api/swarm-sessions` — proxy `GET /api/v1/swarm/sessions` for the Monitor tab History view
- `/api/assistant-chat` — raw SSE passthrough to `POST /api/v1/assistant/chat` for the Assistant tab

---

## 5. Deployment & Operational Characteristics

### 5.1 Local Development Setup

```powershell
# Backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Frontend (dev port 3077)
cd frontend && npm install && npm run dev -- --port 3077

# FastAPI
.\.venv\Scripts\uvicorn.exe src.api.app:app --reload --port 8000

# MCP server (optional)
fastmcp run src/agentic_layer/mcp/server.py --transport sse --port 8001
```

### 5.2 Deployment Units

- **Python backend.** FastAPI + subprocess pipeline / SiteScout / tribunal. Dockerfile present (`python:3.12-slim`).
- **Next.js frontend.** App Router; SSR + selective CSR (Decision Room uses `dynamic({ ssr: false })`). Builds to a static-ish bundle plus BFF routes.
- **Academy worker.** Optional; `python -m src.runtime.academy.worker --queue default`.
- **MCP server.** Optional; SSE / stdio.
- **Cron jobs.** Weekly GATv2 fine-tuning (`ops/cron/finetune_gatv2.cron`).

### 5.3 Configuration & Secrets

**Required**

- `CLAUDE_API_KEY` (Anthropic)

**Optional**

- `OPENAI_API_KEY` + `WTB_LLM_FALLBACK_ENABLED=1`
- `GOOGLE_MAPS_API_KEY`, `BRAVE_SEARCH_API_KEY`, `WTB_BRIGHTDATA_API_KEY`
- `WTB_POSTGRES_DSN`, `WTB_PGVECTOR_DSN`, `DATABASE_URL`
- `HF_TOKEN`, `WTB_POPPLER_PATH`

See [operations/environment-variables.md](../operations/environment-variables.md) for the full reference.

### 5.4 Performance & Scalability

**Typical Execution Times** (regional anchored run)

- SiteScout discovery: 3–10 min (provider / radius dependent; sweet-spot 50 km ≈ 5 min)
- Math pipeline: 5–10 min (topology, GNN, ALNS, DCF)
- Tribunal (single-run): 2–4 min
- Tribunal ensemble (5 runs): 10–20 min
- What-if recalc: < 5 s
- Portfolio optimisation: < 5 s for ≤ 20 anchors

**Scalability**

- Local mode: single machine (RTX 5070 reference)
- Academy: horizontally scalable via Redis + worker fleet (target)
- Multi-tenant Postgres + pgvector for cross-run learning at portfolio scale

---

## 6. Quality Attributes

### 6.1 Reliability

- Versioned artefacts under `data/scenarios/<slug>/runs/<ref>/`
- Idempotent re-runs (with cache reuse)
- Graceful provider degradation (`OpenAI` fallback, Overpass mirrors with last-success memory, BrightData partial-fetch)
- Cognitive circuit breaker prevents downstream stages from running on hallucinated upstream data
- Replay harness pins Phase-0 SiteScout behaviour against a captured baseline

### 6.2 Security

- Optional auth middleware (`src/runtime/security/auth.py`): RBAC scaffolding for OPERATOR / ANALYST roles
- Bearer-token + RBAC enforcement on mutating routes (`RBAC_OPERATOR`, `RBAC_ANALYST` dependencies)
- MCP-specific auth + rate-limit middleware
- Secrets in environment variables (never committed)
- Multi-tenant isolation via `WTB_TENANT_ID`, `WTB_WORKSPACE_ID`, `WTB_PROJECT_ID`
- Caveat: auth is opt-in; default deployment is still unauthenticated. See operations/security.md.

### 6.3 Observability

- Structured JSON logging
- Per-stage telemetry; bottleneck summaries
- Provider status journal at `data/.llm_provider_status.json`
- LangGraph node / tool execution traces
- Phase-0 CI gate runs `test_sitescout_characterization.py` three times consecutively under `PYTHONHASHSEED=0`

### 6.4 Usability

- Three-route operator surface (`/`, `/site`, `/runs`) + portfolio sub-mode
- Live SSE indicators across runs / pipeline / SiteScout
- PDF memo export
- Keyboard shortcuts (`KeyboardShortcuts.tsx`, `cmdk` command palette)
- Dark / light theme persisted

---

## 7. Limitations & Future Roadmap

### 7.1 Current Limitations

- **Auth still opt-in.** RBAC scaffolding present but production hardening pending. See reports/known-limitations.md.
- **Single-machine pipeline.** Academy job queue is local JSON today (Redis target).
- **MCP server caveats.** Some tool surfaces still target older artifact locations; see [api/mcp-tools.md](../api/mcp-tools.md).
- **Limited frontend tests.** Vitest covers transformers/portfolio/hooks; Playwright covers a smoke flow. Full E2E coverage is partial.
- **Multi-geography defaults.** Sector priorities and region_a fallbacks are tuned for MY/SG; arbitrary geographies fall back to GLOBAL profile.
- **Tribunal ensemble cost.** N-run consensus increases tribunal time × N; default is single-run (opt-in).

### 7.2 Planned Enhancements

- Distributed execution (Academy → Redis Streams + worker fleet)
- Cloud storage (LocalArtifactStore → S3 by default)
- Production database (PostgreSQL for runs + metadata read models)
- Expanded frontend test suite (E2E across portfolio + tribunal flows)
- OIDC authentication and tenant routing
- Active-learning loop fully closed (only research-roadmap item not yet started: 4.3 active learning)

---

## Appendix: Feature Parity Matrix

| Feature | Status | Notes |
|---|---|---|
| **SpatialIntelligenceWorkflow umbrella** | ✅ Implemented | Phase 0 + Gate + Phase 1 + CB + Phase 2; `POST /api/v1/workflows`; CLI default |
| **Autonomous Feedstock Swarm** | 🧪 Experimental (P1–P5 + A1–A4 + B) | Conductor + per-feedstock desks; **shadow-by-default**, budget-governed; live desks enqueue real pipeline jobs; `--daemon` + cron/Cloud Scheduler; per-cycle lessons + GATv2 telemetry. **Flow 1 (no-location, 24/7):** global H3 region walk (A1, continent-by-continent, no-repeat), per-region feedstock-type detection (A2), **dynamic expert creation** (A3 — the platform writes its own specialist), Google reverse-geocode land/country precision (A4), and the **cockpit world map** (B — clustered MapLibre over `GET /api/v1/swarm/candidates`, `/swarm` Map + Insights tabs). `src/runtime/swarm/`; OFF in `main` |
| **Google Place Details enrichment** | 🧪 Experimental (P3) | Reviews/photos/hours on the Top-N; reviews citing tonnage → Tier-1 evidence; opt-in `WTB_GOOGLE_PLACE_DETAILS_ENABLED`; non-destructive; OFF by default |
| **Approval Gate (4 modes)** | ✅ Implemented | auto / manifest / interactive_cli / api_callback; `refuse_on_cognitive_failure` default-on |
| **Cognitive Circuit Breaker** | ✅ Implemented | 5 checks; typed verdict; SSE-surfaced |
| **Workflow telemetry sidecar** | ✅ Implemented | `<run>/logs/workflow.jsonl`; jq/Loki-parseable |
| **Deployment manifest framework** | ✅ Implemented | `config/deployments/<region>.yaml` + JSON schema; `--deployment-manifest` |
| **Per-category quotas (W5)** | ✅ Implemented | `--per-category-quota` + manifest-driven; 8 categories |
| **Heat-first objective mode (W11)** | ✅ Implemented | `--objective-mode heat_first` anchors near heat consumers |
| **Single-mill POME exclusion (W19)** | ✅ Implemented | `--exclude-non-anchor-feedstock` |
| **Resume mode (skip Phase 0)** | ✅ Implemented | `--use-approved-registry <path>` |
| **Discovery keyword YAMLs (8 cat)** | ✅ Implemented | pome / poultry / food_waste / municipal_organic / agro_industrial / horeca_basin / heat_consumer / other_waste |
| **Per-category quotas in Approval Gate** | ✅ Implemented | `tests/test_approval_gate_quotas.py` |
| **Financing scenarios overlay** | ✅ Implemented | `config/financing_scenarios.json` + `financing.py` |
| **CAPEX supplier tiers** | ✅ Implemented | `config/capex_supplier_tiers.json` + `capex_resolver.py` |
| **DCF defaults file** | ✅ Implemented | `config/dcf_defaults.json` |
| **Excel ground-truth ingest** | ✅ Implemented | `excel_ground_truth.py` + schema |
| **Heat-consumer registry** | ✅ Implemented | `heat_consumer_registry.py` + heat-consumer discovery keywords |
| **HORECA basin builder** | ✅ Implemented | `horeca_basin_builder.py` for restaurants/hospitality clusters |
| **Entity capacity KG** | ✅ Implemented | `entity_capacity_kg.py` |
| **Escalation router** | ✅ Implemented | `escalation_router.py` |
| **Evidence enrichment** | ✅ Implemented | `evidence_enrichment.py` |
| **Input validator** | ✅ Implemented | `input_validator.py` |
| **Name-category sanity** | ✅ Implemented | `name_category_sanity.py` |
| **Retrieval evaluator** | ✅ Implemented | `retrieval_evaluator.py` |
| **Deliverable runner / report builder** | ✅ Implemented | `scripts/deliverable4_*.sh`, `build_deliverable4_*.py` |
| Spatial graph extraction (OSM + Overpass + OSRM) | ✅ Implemented | Multi-mirror, last-success memory, TTL refresh |
| H3 hierarchical screening | ✅ Implemented | Step 10; `WTB_USE_H3_SCREENING=1` |
| Elevation costing | ✅ Implemented | Step 11; `WTB_ELEVATION_PENALTY_ALPHA_UP/_DOWN` |
| Metric projection (MSSP sparse + dense) | ✅ Implemented | Auto-selected by `--distance-backend` |
| TDA / persistent homology | ✅ Implemented | Ripser + witness complexes |
| GATv2 base | ✅ Implemented | Spatial-financial encoder |
| Spatiotemporal GNN | ✅ Implemented | Step 14; `WTB_GNN_TEMPORAL=1` |
| Heterogeneous GNN (RGCN) | ✅ Implemented | Step 15; `WTB_GNN_HETERO=1` |
| GNN training cron (NDJSON labels) | ✅ Implemented | Step 13; weekly `ops/cron/finetune_gatv2.cron` |
| ALNS optimisation | ✅ Implemented | Three-phase, stochastic risk engine |
| Monte Carlo sensitivity | ✅ Implemented | Opt-in; `WTB_ENABLE_MONTE_CARLO=1` |
| Business case / DCF | ✅ Implemented | 20-yr; NPV / IRR / payback / stochastic bands |
| Portfolio optimisation | ✅ Implemented | Step 5; mean-variance + efficient frontier |
| SiteScout discovery (16 phases) | ✅ Implemented | All sign-offs complete |
| Constitutional critic (TR1–TR4) | ✅ Implemented | Step 8.3 |
| Tribunal ensemble consensus | ✅ Implemented | Step 8.4; opt-in `WTB_TRIBUNAL_ENSEMBLE_RUNS` |
| Due-diligence specialists (4) | ✅ Implemented | Step 8.5 |
| Narrative dossier integration | ✅ Implemented | Step 8.6 |
| Cross-run KG accumulation | ✅ Implemented | Step 8; JSON + Postgres backends |
| pgvector adapter | ✅ Implemented | Step 7; `WTB_VECTOR_STORE=pgvector` |
| Facility verifier (visual + SAR) | ✅ Implemented | Step 9; `WTB_FACILITY_VERIFIER_VISUAL=1` |
| Prompt caching (Anthropic ephemeral) | ✅ Implemented | Per-model floor; coverage test |
| SSE pipeline / jobs / SiteScout stream | ✅ Implemented | Step 16 |
| What-if analysis (deterministic + full-rerun) | ✅ Implemented | TD-012 — `fullRerun: true` queues an Academy job |
| MCP server | ✅ Partial | Tool surface present; some artifact paths stale |
| Academy job queue | ✅ Partial | Local JSON; Redis target |
| Authentication / RBAC | ✅ Partial | Opt-in middleware; production hardening pending |
| **Active learning loop** | ✅ Implemented (2026-05-26) | Roadmap 4.3 — `active_learning_queue` + `reflexion_writeback`; corrections propagate to `_overrides/<ISO2>.yaml` + `entity_capacity_kg` + `lessons_learned.jsonl` |
| **Country Packs (S1)** | ✅ Implemented (2026-05-26) | `config/country_packs/<ISO2>.yaml` + `_overrides/` + `_drafts/` + JSON schema; unknown countries BLOCK |
| **ISIC resolver (S1)** | ✅ Implemented (2026-05-26) | Internal-category ↔ ISIC Rev. 4 |
| **Universal Entity Resolver (S2)** | ✅ Implemented (2026-05-26) | Wikidata → OpenCorporates → GLEIF → ROR; `UniversalIdSet` on every KG entity |
| **SQLite schema migrations (S2)** | ✅ Implemented (2026-05-26) | Idempotent + transactional + pre-migration snapshots |
| **`entity_capacity_kg` (S2)** | ✅ Implemented (2026-05-26) | Sibling SQLite store for per-entity capacity rows |
| **NLLB-200 translator (S3)** | ✅ Implemented (2026-05-26) | `WTB_USE_NLLB=true`; 200-language bulk translation |
| **XLM-RoBERTa NER (S3)** | ✅ Implemented (2026-05-26) | `WTB_USE_XLM_R_NER=true`; non-Latin-script ORG extraction |
| **Transliteration-aware text normalizer (S3)** | ✅ Implemented (2026-05-26) | unidecode / NFKD; pack-driven stopwords |
| **Multilingual unit extractor (S3)** | ✅ Implemented (2026-05-26) | `config/multilingual/unit_synonyms.yaml` |
| **Country-Pack Discovery Agent (S4)** | ✅ Implemented (2026-05-26) | Rule-based ReAct; 5 open-data tools |
| **Bayesian Capacity Model (S4)** | ✅ Implemented (2026-05-26) | Conjugate-normal mixture; 5 evidence components |
| **Reflexion Writeback (S4)** | ✅ Implemented (2026-05-26) | Three-store writeback (_overrides + KG + lessons) |
| **6 per-category Specialists** | ✅ Implemented (2026-05-26) | pome / poultry / food_waste / municipal_organic / agro_industrial / horeca_basin |
| **6 Enrichers (incl H2.A fan-out, H3.A Sentinel-2 size)** | ✅ Implemented (2026-05-26) | Body B / GLEIF / OpenCorporates / Wikidata / Sentinel-2 + fan-out validator |
| **Autonomous Feedstock Swarm (Phase 1-5)** | ✅ Shipped (2026-06-04 → 06-14) | `src/runtime/swarm/`; conductor + per-feedstock desks; shadow-by-default; budget-governed; `python -m src.runtime.swarm` |
| **Global region walk (A1)** | ✅ Shipped (2026-06) | `RegionSampler` H3 continent-by-continent walk; durable visited-set; `country_geo.py` country-focus sizing |
| **Per-region feedstock-type detection (A2/A3)** | ✅ Shipped (2026-06) | `region_feedstock_detector.py`; corpus / LLM / POI tiers; auto-create experts for novel types |
| **Flow-1 multi-agent build (M1-M8)** | ✅ Shipped (2026-06-05/06) | Model Router, telemetry, Region Planner, desk sub-agent DAG, Mission Control, Google geo-enrich, preflight, SE-Asia profiles |
| **Model Router (M1)** | ✅ Shipped (2026-06-05) | `config/model_router.yaml`; tiered route + cascade; DeepSeek extract/reason, Claude Opus 4.8 Tribunal; `WTB_MODEL_ROUTER=1` |
| **DeepSeek discovery provider** | ✅ Shipped (2026-06) | `WTB_SITESCOUT_LLM_PROVIDER=deepseek`; graceful Claude fallback (`sitescout_llm_clients.py`) |
| **Neo4j KG backend (B0)** | ✅ Shipped (2026-06-05) | `WTB_KG_STORE=neo4j` (`Neo4jKGStore`); `make kg-neo4j-import`; cross-run UUID5 MERGE |
| **Cross-run KG writeback (M1)** | ✅ Shipped (2026-06) | `kg_candidate_writeback.py`; `WTB_KG_CROSS_RUN_WRITEBACK`; KG grows by distinct facilities |
| **Mission Control (M5)** | ✅ Shipped (2026-06) | `/api/v1/swarm/telemetry`; spend / model-mix / throughput / agent-tree cockpit views |
| **USD kill-switch (M2)** | ✅ Shipped (2026-06-06) | `BudgetGovernor` real-money ceiling; `SwarmCycleReport.paused`; `WTB_SWARM_DAILY_USD_CEILING` |
| **Google geo-enrichment (M6)** | ✅ Shipped (2026-06-06) | `GoogleGeoEnricher`: elevation / AQI / solar / address-validation onto KG entities; `WTB_SWARM_GEO_ENRICH` |
| **Cost levers (1-6)** | ✅ Shipped (2026-06-14) | ~40-55% cost recovery; market-intel cache, tier schedule, prompt cache, Brave Top-N, reasoning model, DeepSeek |
| **Cockpit swarm surface** | ✅ Shipped (2026-06-14) | `/swarm` page (Map · Insights · Mission Control · Report); `SwarmRunControl` country + provider launcher |
| **Monitor tab (consolidated)** | ✅ Shipped (2026-06-16) | `MonitorPanel.tsx`; unified Live \| History replacing former "Insights" + "Mission Control" tabs; plain-language throughput strip; collapsible Advanced |
| **Run-session ledger** | ✅ Shipped (2026-06-16) | `src/runtime/swarm/sessions.py`; append-only `sessions.jsonl`; `GET /api/v1/swarm/sessions`; derived outcomes (duration, cycles, usdSpent, candidatesDiscovered) |
| **KG Graph tab** | ✅ Shipped (2026-06-16) | `SwarmGraphPanel.tsx`; `react-force-graph-2d` WebGL; server-side filter knobs; degree-ranked node-cap; growth sparkline; node-click detail; Google Maps deep-link |
| **KG read API** | ✅ Shipped (2026-06-16) | `src/api/kg_service.py`; `GET /api/v1/kg/graph` + `GET /api/v1/kg/stats`; `all_edges()` on all three KG backends; `kg_search` helper |
| **Agentic Assistant (cockpit)** | ✅ Shipped (2026-06-17) | Multi-agent: `ConversationOrchestrator` (supervisor → KG/research/financial/report specialists) over `PlatformAssistant` workers; tiered DeepSeek + Claude Opus; tools incl. entities_map/compare_entities/kg_query_artifact/web_search; SSE `agent_start`/`agent_end`; artifacts chart/graph/report/map/table/code/image + export; single-agent fast fallback (`WTB_ASSISTANT_ORCHESTRATOR`) |
| **Assistant conversation persistence** | ✅ Shipped (2026-06-17) | `conversation_store.py` (Redis primary + JSON fallback, `WTB_CONVERSATION_STORE`); CRUD/search API under `/api/v1/assistant/conversations` (+ `/search`, `/{id}`); resumable threads (`?c=`), sidebar rename/delete/pin/search, Markdown/PDF export |
| **BrightData retired** | ✅ Shipped (2026-06-04) | `WTB_BRIGHTDATA_ENABLED=0` default; Google Places + Place Details + Overpass + Brave substitute |
| **Postgres-everywhere scaffolding** | ◑ Opt-in (2026-06) | `docker-compose.yml` + Alembic + `make db-*`; defaults stay JSON/FAISS |
| **LLM cassettes (offline replay)** | ✅ Shipped (2026-06) | `src/runtime/llm_cassette.py`; record/replay discovery → tribunal for deterministic CI |
| **Security + resilience remediation** | ◑ Partial (2026-06) | fail-closed auth, JWKS JWT, TLS-on, circuit breaker, LLM cost telemetry, typed settings; 121 offline tests; Tier-1 prod-hardening ongoing |

---

**Related Reading**

- Current State — Verified implementation details
- [Architecture Overview](../architecture/overview.md) — System topology
- [Backend](backend.md) / [Frontend](frontend.md) — Per-layer details
- [API Reference](../api/api-reference.md) — Endpoint specifications
- [Agents Overview](../agents/overview.md) — LangGraph + SiteScout
- Research Roadmap — Item-by-item status
- Technical Debt Register
- Phase Sign-Offs — dated records in docs-vault
