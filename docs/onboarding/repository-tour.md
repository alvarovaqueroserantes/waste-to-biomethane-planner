# Repository Tour

**Last Updated:** 2026-05-31
**Reading time:** ~15 minutes.

A one-screen-per-subsystem walkthrough of the Biomethane Planner repository. For the canonical file-level map see [Repository Architecture Map](../architecture/repository-map.md); this tour is the gentle introduction.

## Top-level directory map

```
waste-to-biomethane-planner/
├── README.md                  ← thin pointer to docs/
├── docs/                      ← THIS docs system (single source of truth)
├── src/                       ← Python backend + agentic layer + API + business case
├── frontend/                  ← Next.js 15 dashboard (dev port 3077 by convention)
├── config/                    ← Versioned configuration data (NOT code)
├── data/                      ← Run artefacts + caches + client inputs
├── scripts/                   ← Runners, build scripts, training, replay harness
├── ops/                       ← Cron jobs, SQL, Windows machine-prep
├── tests/                     ← 160+ pytest modules + tests/workflow/ subpackage
├── logs/                      ← Per-deliverable execution logs
├── cache/                     ← Multi-tier caches (vector indexes, KG snapshots)
├── graphify-out/              ← Pre-built code knowledge graph (read FIRST)
├── migrations/                ← SQLite + Postgres schema migrations
├── Dockerfile                 ← python:3.12-slim base
└── pyproject.toml             ← Python package metadata
```

## `src/` — Python backend

```
src/
├── workflow.py                ← CANONICAL ORCHESTRATOR (SpatialIntelligenceWorkflow)
├── phase0_discovery.py        ← Phase 0 wrapper around SiteScoutRunner
├── phase2_tribunal.py         ← Phase 2 wrapper around the LangGraph workflow
├── pipeline_orchestrator.py   ← Phase 1 + CLI argparse + main()
│
├── agentic_layer/             ← LangGraph V6 + SiteScout + RAG (~100 modules)
│   ├── agents/                ← Country-Pack Discovery Agent + 5 open-data tools
│   ├── graph/                 ← LangGraph Cognitive Board state machine
│   ├── mcp/                   ← Model Context Protocol server
│   ├── rag/                   ← Multimodal RAG (chunking, embeddings, parsers, index)
│   ├── schemas/               ← Pydantic models (KG, location, provenance, feedback)
│   ├── services/              ← 46 service modules (specialists, KG, multilingual, …)
│   ├── specialists/           ← Per-category specialists + 6 enrichers (H2.A / H3.A)
│   └── training/              ← MARL self-play + scheduler + synthetic scenarios
│
├── api/                       ← FastAPI control plane (50 routes)
│   ├── app.py                 ← Route definitions
│   ├── service.py             ← start_workflow / start_pipeline / start_agentic
│   ├── portfolio_service.py   ← Mean-variance + efficient frontier
│   ├── site_service.py        ← Site (Global Oracle) surface
│   └── scenario_registry.py
│
├── business_case/             ← DCF, CI, financing, capex tiers, heat consumers
│   ├── projector.py           ← BusinessCaseProjector
│   ├── dcf_calculator.py
│   ├── ci_score.py
│   ├── financing.py
│   ├── capex_resolver.py
│   ├── excel_ground_truth.py
│   ├── heat_consumer_registry.py
│   ├── thermo_oracle.py
│   └── …
│
├── config/                    ← Settings, runtime, performance, deployment-manifest loader
│   ├── settings.py
│   ├── runtime.py             ← RunContext
│   ├── deployment_manifest.py ← Typed YAML loader
│   └── …
│
├── heuristics/                ← ALNS, Monte Carlo, portfolio optimiser, site selector
├── neural_graphs/             ← GATv2 / RGCN / temporal encoder + training
├── runtime/                   ← Academy (job bus), Halo (DAG), Topaz (LLM router),
│                                Graphectory (audit), policy engine, persistence,
│                                security, circuit_breaker, workflow_telemetry
├── spatial_metric/            ← Topology + H3 + OSRM + tensor projection
└── topology/                  ← Ripser + persistence analyzer
```

Deep dive: [Module Map](../architecture/module-map.md), [Backend](../technical/backend.md).

## `frontend/` — Next.js dashboard

```
frontend/
├── src/
│   ├── app/                   ← App Router pages + 26 BFF routes
│   │   ├── api/               ← BFF (Backend-for-Frontend) proxies + chat
│   │   ├── site/              ← Decision Room (canonical)
│   │   ├── runs/              ← Run monitor
│   │   ├── portfolio/         ← Permanent redirect → /site?mode=portfolio
│   │   └── legacy/            ← Pre-refactor parity shell (NEXT_PUBLIC_INFINRG_REFACTOR=0)
│   ├── components/            ← 113 .tsx files across 17 subdirectories
│   │   ├── site-v2/           ← Active Decision Room shell (slots A/B/C/D)
│   │   ├── ui-v2/             ← New design system
│   │   ├── portfolio/         ← Portfolio Cockpit
│   │   ├── map/               ← MapLibre + Deck.gl
│   │   ├── tribunal/          ← Tribunal verdict + debate visualisations
│   │   └── …
│   ├── hooks/                 ← usePipelineStatusStream (SSE), usePortfolioOptimization, …
│   ├── lib/                   ← Transformers, financial recalculator, dashboard adapter
│   └── store/                 ← Zustand global store
├── tests/
│   ├── unit/                  ← Vitest
│   └── e2e/                   ← Playwright (port 3077)
└── package.json
```

Deep dive: [Frontend](../technical/frontend.md), [Streaming Surface](../technical/streaming-surface.md), [Portfolio Optimization](../technical/portfolio-optimization.md).

## `config/` — Versioned configuration data

```
config/
├── business_case_assumptions.json     ← Country A-default WACC / FIT / gate fees
├── financing_scenarios.json           ← Named financing bundles
├── capex_supplier_tiers.json          ← CAPEX by supplier tier
├── dcf_defaults.json                  ← DCF lifespan / depreciation / inflation
├── gnn_node_types.yaml + gnn_edge_relations.yaml   ← Heterogeneous GNN type map
├── deployments/
│   └── region_a.yaml                     ← Per-region deployment manifest
├── discovery_keywords/
│   ├── pome.yaml / poultry.yaml / food_waste.yaml / municipal_organic.yaml
│   ├── agro_industrial.yaml / horeca_basin.yaml / heat_consumer.yaml / other_waste.yaml
├── country_packs/
│   ├── MY.yaml                        ← Approved Country A pack (the seed)
│   ├── schema.json                    ← JSON Schema validator
│   ├── _template.yaml                 ← Copy when bootstrapping a new country
│   ├── _isic_taxonomy.yaml            ← ISIC Rev. 4 ↔ internal-category resolver
│   ├── _overrides/<ISO2>.yaml         ← Reflexion Writeback overlays
│   └── _drafts/<ISO2>.yaml            ← Bootstrap-agent output awaiting approval
├── multilingual/
│   └── unit_synonyms.yaml             ← Per-language tonnage / volume units
└── schemas/                            ← JSON Schemas
```

Deep dive: Configuration, [Country Packs](../technical/country-packs.md), [Business-Case Overlays](../technical/business-case-overlays.md), [Discovery Keywords](../technical/discovery-keywords.md).

## `data/` — Runtime data

```
data/
├── 00_client_inputs/          ← Client-provided documents (RAG seed, regional dossiers)
├── 01_raw/                    ← Raw topology dumps per run
├── 02_interim/                ← Metric projection, POI registries, distance bundles
├── 03_processed/              ← Master plan, business case, DCF, sensitivity Pareto
├── 04_external/               ← Optional external datasets
├── eval/                      ← Eval reports + benchmarks
├── models/                    ← Versioned GATv2 weights (with LATEST pointer)
├── runtime/                   ← Academy job bus + Graphectory audits + Topaz routing
└── scenarios/<city_slug>/runs/<TIMESTAMP>Z/    ← The canonical per-run artefact layout
```

## `scripts/` — Operator scripts

```
scripts/
├── run-pipeline.ps1 / run-tests.ps1 / run-agentic-workflow.ps1   ← Windows wrappers
├── deliverable4_runner.sh / deliverable4_resume.sh               ← Deliverable batch runner
├── build_deliverable4_reports.py + build_deliverable4_candidate_csvs.py
├── finetune_gatv2.py                                              ← Weekly cron entrypoint
├── train_gatv2.py                                                 ← Manual training CLI
├── kg_visualize.py                                                ← Interactive HTML + SVG KG render
├── replay-sitescout.py                                            ← Phase-0 characterization harness
├── approve_country_pack.py                                        ← S4 operator approval CLI
├── ci_check_no_my_hardcodes.py                                    ← CI guard against MY hardcodes
└── …
```

Deep dive: [Runbook](../operations/runbook.md), [GNN Training Pipeline](../technical/gnn-training.md), [Country Packs](../technical/country-packs.md).

## `ops/` — Operations (Cron + SQL + Windows)

```
ops/
├── cron/finetune_gatv2.cron       ← Weekly GATv2 fine-tune (Sun 02:30 local)
├── sql/
│   ├── pgvector_init.sql          ← pgvector + rag_passages bootstrap
│   └── kg_init.sql                ← PostgresKGStore bootstrap (kg_entities + kg_edges)
└── windows/                       ← 6 PowerShell machine-prep scripts
```

Deep dive: Deployment, [Persistence Layer](../technical/persistence-layer.md), [Windows Machine Prep](../operations/windows-machine-prep.md).

## `tests/` — Test suite (160+ modules)

```
tests/
├── workflow/                  ← S1-S4 + H2.A coverage (Phase 0, Approval Gate, Circuit Breaker, …)
├── fixtures/                  ← OSRM / Sentinel-2 / VLM cassettes
├── test_*.py                  ← Per-module tests (140+ files at the root)
└── conftest.py
```

Deep dive: [Testing](../operations/testing.md).

## `docs/` — Documentation (this directory)

```
docs/
├── README.md                  ← Master index
├── onboarding/                ← THIS section
├── architecture/              ← System topology + module map + repo map
├── technical/                 ← 20+ topic-specific deep dives (workflow, KG, GNN, …)
├── agents/                    ← Agentic stack (overview + learning loop)
├── api/                       ← API reference + MCP tools
├── workflows/                 ← Operator workflows
├── operations/                ← Runbook + environment variables + observability + testing + …
├── improvements/baselines/    ← Phase-0 characterization baseline (a test fixture)
└── contributing/              ← AI-assistant instructions + documentation standards
```

Deep dive: [Master Documentation Index](../README.md).

## `graphify-out/` — local code knowledge graph (not tracked)

`graphify update .` builds a knowledge graph of the codebase under `graphify-out/`, which is gitignored. When it exists, read `graphify-out/GRAPH_REPORT.md` **before** grepping the source for broad questions. See [AI-Assistant Instructions §2](../contributing/ai-assistant-instructions.md#2-knowledge-graph-graphify-out).

## See Also

- [Quickstart](quickstart.md) — actually run the platform once.
- [Architecture Overview](../architecture/overview.md) — high-level shape.
- [Repository Architecture Map](../architecture/repository-map.md) — file-level map.
- [Master Documentation Index](../README.md) — everything else.
