# Biomethane Planner — Module Map

**Last Updated:** 2026-05-25
**Audience:** engineers, architects.

This document maps every Python module in `src/` to its responsibility, key classes/functions, inputs, and outputs. It is the definitive navigation reference for the backend codebase.

---

## Top-Level Entry Points

| Module | Entry Point | Purpose |
|---|---|---|
| `src/workflow.py` 🆕 | (imported by `pipeline_orchestrator.main`) | Canonical `SpatialIntelligenceWorkflow` orchestrator + `WorkflowSpec` + `build_workflow_spec_from_cli` |
| `src/phase0_discovery.py` 🆕 | (imported by `SpatialIntelligenceWorkflow`) | `DiscoveryOrchestrator` — Phase 0 wrapper around `SiteScoutRunner` |
| `src/phase2_tribunal.py` 🆕 | (imported by `SpatialIntelligenceWorkflow`) | `TribunalOrchestrator` — Phase 2 wrapper around the LangGraph workflow |
| `src/pipeline_orchestrator.py` | `python -m src.pipeline_orchestrator` | CLI argparse + `SpatialIntelligencePipeline` (Phase 1) + `main()` |
| `src/api/app.py` | `uvicorn src.api.app:app` | FastAPI control plane (50 routes) |
| `src/agentic_layer/graph/workflow.py` | (imported by `TribunalOrchestrator`) | LangGraph V6 Cognitive Board state machine |
| `src/agentic_layer/mcp/server.py` | `fastmcp run …` | MCP server for external AI copilots |
| `src/runtime/academy/worker.py` | `python -m src.runtime.academy.worker` | Academy job worker process |

---

## `src/config/` — Configuration & Runtime Context

| File | Key Classes/Functions | Role |
|---|---|---|
| `settings.py` | `config`, `build_anchor_bbox()` | Global configuration singleton; environment variable parsing |
| `runtime.py` | `RunContext`, `build_run_context()`, `materialize_legacy_outputs()` | Run directory creation; scenario-aware path resolution |
| `cache_manager.py` | `StageCacheManager`, `write_artifact_manifest()` | Stage-level content-hash caching; artifact manifest writer |
| `logger.py` | `get_logger()`, `RunStatusTracker`, `initialize_run_logging()` | Structured logging; run status JSON writer |
| `performance.py` | `PipelineProgressEstimator`, `StageTelemetryRecorder`, `TerminalProgressRenderer`, `collect_machine_preflight()` | Stage timing; ETA estimation; machine capability audit |
| `acceleration.py` | `get_acceleration_profile()` | CUDA/MPS/CPU detection and configuration |
| `deployment_manifest.py` 🆕 | `DeploymentManifest`, `AnchorPoi`, `LanguageProfile`, `DiscoverySettings`, `FinancingSettings`, `parse_manifest()`, `load_manifest()`, `load_manifest_cached()`, `validate_manifest_against_schema()` | Typed deployment manifest loader + JSON-schema validator |

**Dependency direction:** `settings.py` → all other config modules → all `src/` modules. `deployment_manifest.py` is only imported when `--deployment-manifest` is passed.

---

## `src/spatial_metric/` — Spatial Graph Extraction & Projection

| File | Key Classes | Role |
|---|---|---|
| `graph_extractor.py` | `TopologyExtractor` | Downloads OSM road network via osmnx; writes `raw_topology.graphml` |
| `tensor_projector.py` | `SpatialTensorProjector` | Computes metric distances (MSSP sparse or dense APSP); generates POI registry |
| `poi_registry.py` | POI registry generation functions | Constructs `poi_registry.json` from client inputs and business context |
| `distance_bundle.py` | `DistanceBundle` | Sparse network distance bundle reader/writer (`.npz` format) |
| `feedstock_inventory.py` | `load_feedstock_inventory()`, `resolve_feedstock_inventory_path()` | Loads packaged reference inventory for Region A-Country C scenario |

**Stage 1.1A:** `TopologyExtractor.execute()` → `01_raw/raw_topology.graphml`  
**Stage 1.1B:** `SpatialTensorProjector.execute()` → `02_interim/metric_topology.graphml`, `network_distance_bundle.npz`, `poi_registry.json`

---

## `src/topology/` — Topological Data Analysis

| File | Key Classes | Role |
|---|---|---|
| `filtration_engine.py` | `WitnessTopologyEngine` | Witness complex construction; persistent homology via Ripser |
| `persistence_analyzer.py` | Persistence diagram analysis | Betti numbers, void radii, cycle detection |

**Stage 1.2:** `WitnessTopologyEngine.execute()` → `03_processed/topological_insights.json`

Key algorithms:
- Landmark-witness complex construction (sparse TDA mode)
- Ripser persistent homology computation
- Topological feature extraction: connected components (β₀), 1-cycles (β₁)
- Anchor recommendation from topological prominence features

---

## `src/neural_graphs/` — Graph Neural Network Scoring

| File | Key Classes | Role |
|---|---|---|
| `gat_encoder.py` | `SpatialFinancialEncoder` | Orchestrates dataset building and GATv2 inference |
| `dataset_builder.py` | `GraphDatasetBuilder` | Constructs PyTorch Geometric graph from run artifacts |

**Stage 1.3:** `SpatialFinancialEncoder.execute()` → `03_processed/node_financial_scores.pt`

Key architecture:
- GATv2 (Graph Attention Network v2) for financial suitability scoring
- Node features: network centrality, distance tiers, feedstock compatibility, sector encoding
- Attention weights exposed for explainability
- CPU/GPU/MPS execution via acceleration profile

---

## `src/heuristics/` — Optimization & Risk Modeling

| File | Key Classes | Role |
|---|---|---|
| `site_selector.py` | `ALNSSiteSelector` | ALNS meta-heuristic for hub-satellite facility selection |
| `alns_solver.py` | `ALNSSolver` | Core ALNS algorithm: destroy/repair operators, Simulated Annealing acceptance |
| `monte_carlo_engine.py` | `MonteCarloSensitivityEngine` | Monte Carlo sensitivity analysis; Pareto frontier computation |

**Stage 1.4:** `ALNSSiteSelector.execute()` → `03_processed/site_selection_master_plan.json`  
**Stage 1.6 (optional):** `MonteCarloSensitivityEngine.execute()` → `03_processed/sensitivity_pareto.json`

ALNS configuration:
- Hub placement: geographic centroid of feasible facilities
- Satellite constraint: configurable count (default 9) and coverage radius (default 25 km)
- Objective: minimize collection cost + infrastructure cost subject to feedstock constraints
- Stochastic risk modeling with capacity uncertainty and market volatility

---

## `src/business_case/` — Financial Modeling

| File | Key Classes | Role |
|---|---|---|
| `projector.py` | `BusinessCaseProjector` | Orchestrates full business case computation |
| `dcf_calculator.py` | `DCFCalculator` | 20-year DCF model; NPV, IRR, payback, cash-flow series |
| `assumptions.py` | `BusinessAssumptions` | Versioned market assumptions (CAPEX, OPEX, pricing) |
| `thermo_oracle.py` | `ThermoOracle` | Thermodynamic simulation; co-digestion balance; methane yield |
| `ci_score.py` | `CIScoreCalculator` | Carbon Intensity score computation (gCO₂e/MJ) |
| `registry_builder.py` | `BusinessRegistryBuilder` | Constructs `business_context_registry.json` from client inputs |
| `infrastructure_context.py` | Infrastructure cost modeling | Trenching, hub/satellite CAPEX models |
| `sez.py` | SEZ/Free Zone modeling | Special Economic Zone financial adjustments |
| `pipeline_router.py` | `PipelineRouter` | Routes business case computation based on available inputs |

**Stage 1.5:** `BusinessCaseProjector.execute()` → `03_processed/business_case_projection.json`

Financial model parameters:
- 20-year projection with phases: 2026, 2028, 2030
- CAPEX: hub €12M, satellite €1.5M, trenching €80k/km
- Revenue streams: biomethane, carbon credits, heat recovery
- Risk-adjusted discount rate from Monte Carlo
- Country A market defaults (SEDA FiT, Bursa Carbon Exchange)

---

## `src/agentic_layer/` — AI Discovery & Tribunal

### Core Discovery

| File | Key Classes | Role |
|---|---|---|
| `site_scout_agent.py` | `SiteScoutAgent` | Autonomous feedstock discovery orchestrator |
| `maps_provider.py` | `GooglePlacesProvider`, `BraveSearchProvider`, `BrightDataMapsProvider`, `OverpassMapsProvider`, `BrightDataDatasetProvider` | POI and web evidence provider adapters |
| `feedstock_heuristics.py` | `normalize_feedstock_plan()`, `queries_from_feedstock_plan()`, `target_for_query()` | NACE-code heuristics for feedstock search query generation |
| `claude_provider.py` | `build_reasoning_model()`, `has_llm_provider_keys()`, `read_provider_status()` | Claude-first LLM provider factory with fail-closed policy |
| `rag_knowledge_base.py` | `RAGKnowledgeBase` | FAISS-backed vector knowledge base for client document ingestion |

### LangGraph Workflow

| File | Role |
|---|---|
| `graph/workflow.py` | Main tribunal LangGraph graph definition |
| `graph/state.py` | Shared graph state type definitions |
| `graph/memory.py` | AgenticMemoryManager (SQLite); RLAIF feedback storage |
| `graph/callbacks.py` | LangGraph callback hooks |
| `graph/rag_sourcing.py` | RAG query execution for workflow nodes |

### Specialist Agents

| File | Agent | Role |
|---|---|---|
| `agents/supervisor.py` | Supervisor | Chooses next workflow node |
| `agents/data_agent.py` | Data Agent | Audits run inputs and planning |
| `agents/pre_flight.py` | Pre-flight Agent | Machine and data readiness checks |
| `agents/logistics_agent.py` | Logistics Agent | Reviews logistics and supply chain |
| `agents/neuro_logistics.py` | Neuro-Logistics Agent | Neural-symbolic logistics review |
| `agents/chemistry_agent.py` | Chemistry Agent | Feedstock chemistry and treatment review |
| `agents/cfo_agent.py` | CFO Agent | Pro-investment financial argument |
| `agents/risk_agent.py` | Risk Agent | Counter-argument + uncertainty flags + field tasks |
| `agents/debate_orchestrator.py` | Debate Orchestrator | Multi-round adversarial debate management |
| `agents/synthesizer.py` | Narrative/Memo Agent | Final investment memo synthesis |
| `agents/auditors.py` | Audit Agents | Quality review agents |

### Training

| File | Role |
|---|---|
| `training/marl_debater.py` | Offline MARL self-play training with real feedback injection |
| `training/synthetic_scenarios.py` | Ground-truth verdict label generation for training scenarios |

### MCP Server

| File | Role |
|---|---|
| `mcp/server.py` | FastMCP server exposing 15 tools to external AI copilots |

### Meta-Tools

| File | Role |
|---|---|
| `meta_tools/registry.py` | Meta-tool registration for Academy job types |
| `meta_tools/bundles.py` | Tool bundle definitions |

---

## `src/api/` — FastAPI Control Plane

| File | Key Classes | Role |
|---|---|---|
| `app.py` | FastAPI app | Route definitions; middleware; CORS; rate limiting |
| `service.py` | Service functions | Pipeline launch; dashboard assembly; run management |
| `site_service.py` | Site service functions | Site-scoped dashboard; tribunal output; what-if simulation |
| `scenario_registry.py` | `ScenarioRegistry` | Scenario catalog; `single_site_demo` preset |

---

## `src/runtime/` — SaaS Transition Seams

| Subdirectory | Module | Current Impl | Production Target |
|---|---|---|---|
| `academy/` | `job_bus.py`, `worker.py`, `executor.py`, `schemas.py`, `events.py`, `mailbox.py`, `locks.py` | Local JSON job bus; single-process worker | Redis Streams + distributed workers |
| `artifacts/` | `store.py`, s3_store.py | `LocalArtifactStore` over file system | S3-compatible object store |
| `runs/` | repository.py | `RunRepository` over `data/scenarios` | Postgres read models |
| `halo/` | `dag.py`, `scheduler.py`, `executor.py`, `resource_model.py`, `cache_keys.py` | DAG manifest generation | Scheduler-backed CPU/GPU execution |
| `topaz/` | `router.py` | Decision logging to JSONL | Cost/latency-aware model router |
| `policy/` | `engine.py`, `rules.py`, `schemas.py`, `decision_log.py` | Hard/soft launch checks | Full Bounded-Agentic RBAC |
| `graphectory/` | `state_graph_auditor.py`, `semantic_checks.py`, `consensus_detector.py`, `evidence_coverage.py` | Semantic audit scorer | Complete graph-state evaluator |
| `persistence/` | `postgres.py` | Schema definition + adapter | Default production read model |
| `security/` | `auth.py` | API-key + OIDC-compatible extraction | Route-level RBAC + tenant isolation |

---

## Dependency Direction (Canonical)

```
src/config/settings.py
    │
    ▼
src/config/runtime.py  →  src/config/cache_manager.py
    │                         │
    ▼                         ▼
src/spatial_metric/    →  src/topology/   →  src/neural_graphs/
    │                         │                    │
    └─────────────────────────┴────────────────────┘
                              │
                              ▼
                    src/heuristics/    →  src/business_case/
                              │
                              ▼
                    src/agentic_layer/   (reads 03_processed/ artifacts)
                              │
                              ▼
                    src/api/             (assembles dashboard bundles)
                              │
                              ▼
                    frontend/            (consumes HTTP API)
```

**Known deviations from this canonical direction:**
- `src/api/service.py` imports from `src/agentic_layer/` directly for provider status
- `src/agentic_layer/graph/tools/pipeline_runner.py` can launch `src/pipeline_orchestrator` as a subprocess
- Some `src/business_case/` modules import from `src/config/settings.py` bypassing `src/config/runtime.py`

---

## References

- [Architecture Overview](overview.md)
- [System Diagrams](system-diagram.md)
- [Backend Documentation](../technical/backend.md)
- [Pipeline Deep Dive](../technical/pipeline-stages.md)
