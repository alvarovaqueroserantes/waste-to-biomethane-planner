# Biomethane Planner — Documentation

**Last Updated:** 2026-09-13
**Branches:** only `main` and `dev` — see [Branching Model](contributing/branching-model.md).

Technical documentation for this repository. Since 2026-09-13 `docs/` keeps only the documents the doc-reference gate can verify (the file paths, environment variables and relative links they quote). Plans, reports, sign-offs, deliverables, dossiers and superseded write-ups are dated records in `alvarovaqueroserantes/docs-vault` — see the WTB records index. Before adding or changing a doc, read [Documentation Standards](contributing/documentation-standards.md).

> **Documentation contract.** Code is the source of truth for behaviour. A doc here is trusted only while the gate passes; a claim that cannot be verified against the code is removed, not guessed.

---

## New here? Read this first

| Time | What |
|---|---|
| 5 min | [Onboarding overview](onboarding/README.md) |
| 10 min | [Quickstart](onboarding/quickstart.md) — install + run one workflow end-to-end |
| 15 min | [Repository Tour](onboarding/repository-tour.md) — one-screen-per-subsystem walkthrough |

For AI assistants (Codex / Claude Code / Cursor / …): **[AI-Assistant Instructions](contributing/ai-assistant-instructions.md)** is the canonical operating contract.

## Where to Start (by goal)

| Goal | Start here |
|---|---|
| I'm new to the codebase | [Onboarding](onboarding/README.md) → [Repository Tour](onboarding/repository-tour.md) |
| I want to understand the system architecture | [Architecture Overview](architecture/overview.md) + [System Diagrams](architecture/system-diagram.md) |
| I want to run the system | [Runbook](operations/runbook.md) + [Quickstart](onboarding/quickstart.md) |
| I want the whole system end-to-end | [Platform Workflow — End to End](technical/platform-workflow.md) ⭐ |
| I want to understand all capabilities in one place | [Technical & Visual Capabilities](technical/capabilities.md) ⭐ |
| I want to understand the AI agents | [Agents Overview](agents/overview.md) + [Agentic Intelligence Deep Dive](technical/agentic-intelligence.md) |
| I want to understand the algorithms | [Spatial Algorithms](technical/spatial-algorithms.md) + [Pipeline Stages](technical/pipeline-stages.md) |
| I want to configure environment variables | [Environment Variables](operations/environment-variables.md) ⭐ |
| I want to understand the API | [API Reference](api/api-reference.md) |
| I want to understand the RLAIF + active-learning loops | [Learning Loop](agents/learning-loop.md) + [Reflexion Writeback](technical/reflexion-writeback.md) |
| I want to run the platform 24/7 with per-feedstock agents | [Autonomous Feedstock Swarm](technical/autonomous-feedstock-swarm.md) |
| I want to launch a budget-capped autonomous run (keys → preflight → run) | [Swarm Runbook](operations/swarm-runbook.md) |
| I want to understand the `/swarm` cockpit (Map · Monitor · Graph · Report · Assistant) | [Frontend — Swarm Surface](technical/frontend.md#swarm-surface-swarm) + [Flow-1 Architecture §8](technical/swarm-multiagent-architecture.md) |
| I want to query the cross-run KG via API or the cockpit Graph tab | [Knowledge Graph — KG Read API](technical/knowledge-graph.md#kg-read-api-cockpit-graph-tab) + [API Reference §10c](api/api-reference.md) |
| I want to use the agentic swarm assistant | [API Reference §10d](api/api-reference.md) + [Frontend — Assistant tab](technical/frontend.md#assistant-tab-swarmasssistantpaneltsx) |
| I want to integrate via Model Context Protocol | [MCP Tools Reference](api/mcp-tools.md) |
| I want to understand streaming dashboards (SSE) | [Streaming Surface](technical/streaming-surface.md) |
| I want to understand persistence (Postgres / pgvector) | [Persistence Layer](technical/persistence-layer.md) + [Postgres Everywhere](operations/postgres-everywhere.md) |
| I want to understand the cross-run Knowledge Graph | [Knowledge Graph](technical/knowledge-graph.md) |
| I want to understand portfolio optimisation | [Portfolio Optimization](technical/portfolio-optimization.md) |
| I want to understand the multi-run Tribunal consensus | [Tribunal Ensemble](technical/tribunal-ensemble.md) |
| I want to understand GNN training (GATv2 / RGCN / temporal) | [GNN Training Pipeline](technical/gnn-training.md) |
| I want to understand H3 indexing | [H3 Spatial Screening](technical/h3-indexing.md) |
| I want to understand visual facility verification | [Facility Verifier](technical/facility-verifier.md) |
| I want to understand prompt caching | [Prompt Caching](technical/prompt-caching.md) |
| I want to route LLM calls by cost/tier (DeepSeek↔Claude) | [Model Router](technical/model-router.md) |
| I want to understand the unified Phase 0 / 1 / 2 orchestrator | [SpatialIntelligenceWorkflow](technical/spatial-intelligence-workflow.md) ⭐ |
| I want to add support for a new country | [Country Packs](technical/country-packs.md) |
| I want to understand specialists + enrichers | [Specialists & Enrichers](technical/specialists-and-enrichers.md) |
| I want to understand the multilingual stack | [Multilingual Processing](technical/multilingual-processing.md) |
| I'm an AI assistant (Codex / Claude Code) | [AI-Assistant Instructions](contributing/ai-assistant-instructions.md) |
| I'm looking for a plan, report, sign-off, deliverable or dossier | WTB records index in docs-vault |

---

## Documentation Map

### Architecture

| Document | Purpose |
|---|---|
| [Architecture Overview](architecture/overview.md) | System topology, module boundaries, data flows, execution modes |
| [System Overview](architecture/system-overview.md) | High-level purpose, implemented surfaces, core capabilities, runtime modes, constraints |
| [System Diagrams](architecture/system-diagram.md) | Textual architecture diagrams: system, pipeline DAG, Global Oracle workflow, SiteScout, tribunal, portfolio, SSE |
| [Module Map](architecture/module-map.md) | Every Python module: responsibility, key classes, inputs, outputs, dependency direction |
| [Runtime & SaaS Transition Layer](architecture/runtime-saas-layer.md) | Academy, Halo, Topaz, Graphectory, policy engine; migration path to production |
| [Repository Architecture Map](architecture/repository-map.md) | File-level architecture mapping (analysis snapshot of 2026-05-25) |
| [Registry Schema Changelog](architecture/registry-schema-changelog.md) | One row per registry `schema_version`; the contract `scripts/check-schema-version-changelog.py` enforces |

### Technical Deep Dives

| Document | Purpose |
|---|---|
| [Platform Workflow — End to End](technical/platform-workflow.md) ⭐ | How discovery → pipeline → tribunal → KG fit together, the provider stack, and the two ways the system is operated (operator-driven vs the 24/7 swarm) |
| [Technical & Visual Capabilities](technical/capabilities.md) ⭐ | Reference of technical features, visual components, and integrations |
| [SpatialIntelligenceWorkflow](technical/spatial-intelligence-workflow.md) ⭐ | Phase 0 + Approval Gate + Phase 1 + Cognitive Circuit Breaker + Phase 2; the single entry point for CLI + API |
| [Backend](technical/backend.md) | Python pipeline, agentic layer, runtime services, stage descriptions, entry points |
| [Frontend](technical/frontend.md) | Next.js app, pages, BFF routes, shared state, UI composition (dev port 3077 by convention) |
| [Pipeline Stages Deep Dive](technical/pipeline-stages.md) | Each pipeline sub-phase: algorithms, configuration, inputs, outputs, timing |
| [Spatial Algorithms](technical/spatial-algorithms.md) | Non-Euclidean distances, TDA, GATv2, ALNS, thermodynamics — algorithm-level descriptions |
| [Agentic Intelligence](technical/agentic-intelligence.md) | LangGraph Cognitive Board, SiteScout, tribunal, due-diligence specialists, RLAIF |
| [Streaming Surface (SSE)](technical/streaming-surface.md) | `/api/v1/pipeline/stream`, job streams, SiteScout live feed, polling fallback |
| [Persistence Layer (Postgres / pgvector)](technical/persistence-layer.md) | pgvector + Postgres KG + agentic memory; opt-in DDL; tenancy keys |
| [Knowledge Graph](technical/knowledge-graph.md) | Cross-run entity accumulation, deterministic UUID5, entity resolution levels |
| [Portfolio Optimization](technical/portfolio-optimization.md) | Mean-variance solver, efficient frontier, anchor projections, cockpit integration |
| [Tribunal Ensemble Consensus](technical/tribunal-ensemble.md) | N-run aggregator, weighted majority, sticky-HALT, due-diligence specialists |
| [GNN Training Pipeline](technical/gnn-training.md) | GATv2 base + temporal + heterogeneous (RGCN); NDJSON verdict labels |
| [H3 Spatial Screening](technical/h3-indexing.md) | Uber H3 cell attach; multi-resolution screening |
| [Facility Verifier](technical/facility-verifier.md) | Sentinel-2 optical + Sentinel-1 SAR + Claude Vision; opt-in (`WTB_FACILITY_VERIFIER_VISUAL` defaults to `0`) |
| [Prompt Caching](technical/prompt-caching.md) | Anthropic prompt cache; per-model floor; coverage tests |
| [Autonomous Feedstock Swarm](technical/autonomous-feedstock-swarm.md) | Conductor + per-feedstock desks for 24/7 self-supervised discovery; shadow-by-default; budget-governed |
| [Flow-1 Multi-Agent Architecture](technical/swarm-multiagent-architecture.md) | As-built tree (Swarm Master → Region Planners → Specialist Desks → sub-agents), model routing, per-agent token isolation, Mission Control, Graph and Assistant tabs |
| [Model Router](technical/model-router.md) | Provider-agnostic tiered route + cascade (`config/model_router.yaml`); opt-in via `WTB_MODEL_ROUTER`; assistant model tiers |
| [Agent Platform](technical/agent-platform.md) | The `/swarm` Assistant on the layered agent stack: provider streaming + AG-UI events, durable LangGraph runtime + checkpointer, MCP host + skills registry |

### Platform Configuration & Region Rollout

| Document | Purpose |
|---|---|
| [Deployment Manifests](technical/deployment-manifests.md) | `config/deployments/<region>.yaml` — typed loader, JSON schema, operator workflow |
| [Discovery Keywords](technical/discovery-keywords.md) | Polyglot keyword YAMLs at `config/discovery_keywords/` |
| [Business-Case Overlays](technical/business-case-overlays.md) | Financing scenarios + CAPEX supplier tiers + DCF defaults + Excel ground-truth interface (stub) |
| [Heat-First Objective Mode](technical/heat-first-objective.md) | `--objective-mode heat_first` (W11): heat-consumer registry and anchor score; not yet read by the site selector |

### Multi-Country Generalisation (S1-S4 / H2.A / H3.A)

| Document | Purpose |
|---|---|
| [Country Packs](technical/country-packs.md) | `config/country_packs/<ISO2>.yaml` — country-specific registries, languages, regulators, ISIC codes, capacity factors, currency, border pairs |
| [Specialists & Enrichers](technical/specialists-and-enrichers.md) | Six per-category specialists (POME / poultry / food_waste / municipal_organic / agro_industrial / horeca_basin), registry enrichers (Body B, Body A, Body C, Body D, Agency S, GLEIF, OpenCorporates, Wikidata), the H2.A fan-out validator and the H3.A Sentinel-2 size proxy |
| [Multilingual Processing](technical/multilingual-processing.md) | NLLB-200 translator + XLM-RoBERTa cross-lingual NER + text normalizer + multilingual unit extractor + Universal Entity Resolver (S2) |
| [Bayesian Capacity Model](technical/bayesian-capacity-model.md) | Conjugate-normal posterior over `t_per_month` for thin-data countries |
| [Reflexion Writeback & Active Learning Queue](technical/reflexion-writeback.md) | Operator-correction durable stores (`_overrides/<ISO2>.yaml` + `entity_capacity_kg` + `lessons_learned.jsonl`) |

### Agents & Learning

| Document | Purpose |
|---|---|
| [Agents Overview](agents/overview.md) | LangGraph board, SiteScout, specialist agents (logistics, chemistry, regulatory, environmental, community, contract), CFO/Risk debate |
| [Learning Loop](agents/learning-loop.md) | RLAIF technical specification: task generation → field verification → reward → training |

### API & Tools

| Document | Purpose |
|---|---|
| [API Reference](api/api-reference.md) | FastAPI and Next.js BFF routes (pipeline, site, portfolio, SSE, SiteScout, tribunal, chat) |
| [MCP Tools Reference](api/mcp-tools.md) | MCP tools, authentication, environment variables |

### Workflows

| Document | Purpose |
|---|---|
| [Operator Workflows](workflows/operator-workflows.md) | End-to-end operator workflows: Global Oracle, tribunal, SiteScout, runs, portfolio |

### Operations

| Document | Purpose |
|---|---|
| [Environment Variables](operations/environment-variables.md) ⭐ | Environment-variable reference, grouped by feature |
| [Runbook](operations/runbook.md) | Quick operator command reference for common tasks |
| [Observability](operations/observability.md) | Logging, manifests, telemetry, provider health, status surfaces |
| [Testing](operations/testing.md) | Python test inventory, coverage, Phase-0 CI gate, characterization harness |
| [API & Provider Strategy](operations/api-strategy.md) | External-API inventory, provider cascade (Google Places-first), quotas/caching/circuit breakers, cost levers |
| [Swarm Runbook](operations/swarm-runbook.md) | Keys → preflight → KG migration → shadow dry-run → live budget-capped / full-power parallel run → Mission Control → safe-pause |
| [Postgres Everywhere](operations/postgres-everywhere.md) | One Postgres + pgvector; `docker-compose` + Alembic; opt-in cutover |
| [LLM Cassettes](operations/llm-cassettes.md) | Deterministic record/replay of the agent path for offline CI |
| [Frontend Testing](operations/frontend-testing.md) | Vitest unit + Playwright e2e conventions for the cockpit |
| [Windows Machine Prep](operations/windows-machine-prep.md) | Page-file / Defender / power-profile prep for sustained Windows runs |
| Phase-0 baseline | Committed SiteScout telemetry baseline read by `tests/test_sitescout_characterization.py` (a test fixture, not a document) |

### Onboarding & Contributing

| Document | Purpose |
|---|---|
| [Onboarding overview](onboarding/README.md) | First-time-reader path (30-minute walkthrough) |
| [Quickstart](onboarding/quickstart.md) | Install + run one workflow end-to-end |
| [Repository Tour](onboarding/repository-tour.md) | One-screen-per-subsystem walkthrough |
| [AI-Assistant Instructions](contributing/ai-assistant-instructions.md) | Codex / Claude Code / Cursor operating contract (the root CLAUDE.md points here) |
| [Documentation Standards](contributing/documentation-standards.md) | What may live in `docs/`, the gate, Markdown style, when to update which doc |
| [Contributing index](contributing/README.md) | One-screen rules for engineers + AI assistants |
| [Branching Model](contributing/branching-model.md) | Only `main` and `dev`; `feature/*` / `fix/*` → PR into `dev`; fast-forward promotion to `main` |

## Checking this folder

Run the gate before committing a doc change (`make docs-check` runs the same command; CI runs it as a blocking step of the backend job):

```bash
python scripts/check_doc_references.py
```

---

> Business context, decisions, audits and roadmap for this product live in\
> alvarovaqueroserantes/docs-vault → docs/04-products/WTB_SITESCOUT.md.\
> Do not add them here: this folder holds only what the doc-reference gate can verify.\
> Development records go there as dated records (docs/08-knowledge or docs/05-audits).
