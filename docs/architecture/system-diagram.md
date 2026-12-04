# Biomethane Planner — System Architecture Diagrams

**Last Updated:** 2026-05-21
**Audience:** engineers, architects, technical reviewers.

---

## 1. High-Level System Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                        OPERATOR BROWSER                              │
│                                                                      │
│  ┌────────────┐  ┌──────────────────────┐  ┌─────────────────────┐  │
│  │ Command    │  │   Decision Room       │  │   Run Monitor       │  │
│  │ Center (/) │  │   (/site, site-v2)    │  │   (/runs)           │  │
│  │            │  │   + Portfolio mode    │  │   live SSE          │  │
│  └─────┬──────┘  └──────────┬────────────┘  └──────────┬──────────┘  │
│        │                    │                           │            │
└────────┼────────────────────┼───────────────────────────┼────────────┘
         │                    │  SSE + REST               │
         ▼                    ▼                           ▼
┌──────────────────────────────────────────────────────────────────────┐
│              NEXT.JS BFF LAYER  (dev :3077  prod :3000)              │
│                                                                      │
│  /api/site/runs       /api/runs/*           /api/pipeline/stream     │
│  /api/site/.../what-if /api/site_scout      /api/jobs/*/stream       │
│  /api/portfolio/*     /api/chat             /api/llm-status          │
│  /api/agentic         /api/final-memo       /api/scenarios           │
│  /api/dashboard       /api/logs             /api/site/.../site_scout │
└─────────────────────────────┬────────────────────────────────────────┘
                               │  HTTP REST + SSE pipe
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    FASTAPI CONTROL PLANE  (port 8000)                │
│                                                                      │
│  ┌───────────────┐  ┌──────────────────┐  ┌───────────────────────┐  │
│  │ Scenario      │  │ Run / Job        │  │ Dashboard / Site /    │  │
│  │ Registry      │  │ Control          │  │ Portfolio Assembly    │  │
│  └───────────────┘  └──────────────────┘  └───────────────────────┘  │
│  ┌───────────────┐  ┌──────────────────┐  ┌───────────────────────┐  │
│  │ Academy       │  │ Bounded-Agentic  │  │ Graphectory Semantic  │  │
│  │ Job Bus       │  │ Policy Engine    │  │ Audit                 │  │
│  └───────────────┘  └──────────────────┘  └───────────────────────┘  │
│  ┌───────────────┐  ┌──────────────────┐  ┌───────────────────────┐  │
│  │ SSE Stream    │  │ RBAC Middleware  │  │ Provider Health /     │  │
│  │ pipeline/jobs │  │ (opt-in)         │  │ LLM Status Journal    │  │
│  └───────────────┘  └──────────────────┘  └───────────────────────┘  │
└────────┬─────────────────────┬────────────────────────┬─────────────┘
         │                     │                        │
         ▼                     ▼                        ▼
┌─────────────────┐  ┌────────────────────┐  ┌──────────────────────┐
│ PIPELINE        │  │ SITESCOUT          │  │ LANGGRAPH V6         │
│ ORCHESTRATOR    │  │ DISCOVERY AGENT    │  │ COGNITIVE BOARD      │
│                 │  │                    │  │                      │
│ 1.1A Topology   │  │ Tier schedule      │  │ Supervisor (Plan)    │
│   + Overpass    │  │   today/sweet/full │  │ Data + Pipeline Exec │
│   + OSRM TTL    │  │ Google / BrightData│  │ Logistics, Chemistry │
│   + Elevation   │  │ / Overpass / Brave │  │ Neuro-Logistics      │
│ 1.1B Metric +H3 │  │ + Polyglot Sourcing│  │ Regulatory, Envir.,  │
│ 1.2  TDA        │  │ Batch LLM qualify  │  │ Community, Contract  │
│ 1.3  GATv2 / RGCN│ │ + Constitutional   │  │ + Constitutional     │
│   + Temporal    │  │ Critic + score     │  │   Critic (TR1–TR4)   │
│ 1.4  ALNS       │  │ clamping           │  │ Debate Tribunal      │
│ 1.5  Business   │  │ Facility verifier  │  │ + N-run ensemble     │
│ 1.6  Monte Carlo│  │ (S2 VLM + SAR)     │  │ Narrative Dossier    │
│                 │  │ GraphRAG → KG      │  │ Field Ops Tasks      │
│ Cognitive       │  │ (UUID5)            │  │  → RLAIF NDJSON      │
│ Circuit Breaker │  │ + Streaming NDJSON │  │     labels           │
└────────┬────────┘  └────────┬───────────┘  └──────────┬───────────┘
         │                    │                          │
         ▼                    ▼                          ▼
┌──────────────────────────────────────────────────────────────────────┐
│      PORTFOLIO OPTIMISER — mean-variance / efficient frontier        │
│      POST /api/v1/portfolio/{optimize,efficient-frontier}            │
│      04_agentic/portfolio_optimization.json                          │
└──────────────────────────────────────────────────────────────────────┘
         │
         ▼
┌──────────────────────────────────────────────────────────────────────┐
│              RUN ARTIFACT STORE (file system)                        │
│                                                                      │
│  data/scenarios/<city_slug>/runs/<run_ref>/                          │
│  ├── 01_raw/         raw_topology.graphml, overpass_raw_dump.osm    │
│  ├── 02_interim/     metric_topology, poi_registry, distances, H3   │
│  ├── 03_processed/   master_plan, business_case, financial scores,  │
│  │                    sensitivity_pareto                             │
│  ├── 04_agentic/     candidate_registry{.json,.ndjson},             │
│  │                    investment_verdict, memo, portfolio_opt        │
│  ├── 05_knowledge_graph/ run-scoped KG snapshots                    │
│  ├── logs/           pipeline.log, sitescout.log, tribunal.log      │
│  └── manifests/      run_manifest, run_status, artifact_manifest    │
└──────────────────────────────────────────────────────────────────────┘
         │
         ▼
┌──────────────────────────────────────────────────────────────────────┐
│            PERSISTENT STATE (multi-tenant, opt-in)                   │
│                                                                      │
│   FAISS / pgvector ─── RAG embeddings (multi-tenant)                │
│   JSON / PostgresKGStore ─── cross-run supply-chain KG (UUID5)      │
│   SQLite / Postgres ─── LangGraph checkpoints + agentic memory      │
│   data/.llm_provider_status.json ─── provider routing journal       │
│   data/models/gatv2/  ─── versioned model registry (LATEST pointer) │
│   cache/training/node_labels.ndjson ─── RLAIF labels                │
└──────────────────────────────────────────────────────────────────────┘
         │
         ▼
┌──────────────────────────────────────────────────────────────────────┐
│              MCP SERVER (port 8001) — External Copilots              │
│  Tools: artifact readers, simulation, tribunal intelligence          │
│  Auth + rate-limit middleware                                        │
└──────────────────────────────────────────────────────────────────────┘
```

### Real-time data plane

```
Browser ── EventSource ──► /api/pipeline/stream (BFF)
                            │ pipe (no transform)
                            ▼
                          /api/v1/pipeline/stream (FastAPI)
                            │ poll 1 Hz, dedup (state, stage, progress)
                            ▼
                          get_pipeline_status(CITY_SLUG)
                            │ disk read
                            ▼
                          <run>/manifests/run_status.json

   • event: status      whenever (state, stage, progress) changes
   • event: heartbeat   every 10 polls (~10 s)
   • event: complete    on terminal state, stream closes
   • event: timeout     at 30 min max duration

   Browser hook falls back to /api/v1/pipeline/status polling on SSE failure.
   Same pattern for /api/v1/jobs/{id}/stream and the SiteScout live feed.
```

---

## 2. Pipeline Stage Dependency Graph

```
START
  │
  ▼
[1.1A] Topology Extraction (OSMnx → raw_topology.graphml)
  │     Depends: OSM data, bounding box config
  ▼
[1.1B] Metric Projection (graph → metric distances + POI registry)
  │     Depends: raw_topology.graphml, client inputs, business context
  │     Outputs: metric_topology.graphml, poi_registry.json,
  │              network_distance_bundle.npz
  ▼
[1.2] TDA / Witness Topology (topology → topological insights)
  │     Depends: metric distances, anchor site (if anchored mode)
  │     Outputs: topological_insights.json
  ▼
[1.3] GATv2 Neural Graph Scoring (graph → financial scores)
  │     Depends: metric_topology, poi_registry, topological insights
  │     Outputs: node_financial_scores.pt
  │
  ├── [GATE] Cognitive Circuit Breaker
  │     Checks: maps_candidate_registry.json (SiteScout output)
  │     Blocks: ALNS if cognitive_failure detected
  │
  ▼
[1.4] ALNS Optimization (scores + costs → facility network plan)
  │     Depends: node_financial_scores.pt, poi_registry, business context
  │     Outputs: site_selection_master_plan.json
  ▼
[1.5] Business Case Projection (plan → financial model)
  │     Depends: master_plan, business_context_registry, thermo model
  │     Outputs: business_case_projection.json, dcf_analysis.json
  │
  ├── [OPTIONAL] Monte Carlo Sensitivity (if ENABLE_MONTE_CARLO=1)
  │     Depends: business_case_projection
  │     Outputs: sensitivity_pareto.json
  │
  ▼
END → artifact_manifest.json, run_status.json (complete)
```

---

## 3. Global Oracle Operator Workflow

```
OPERATOR OPENS /site
       │
       ▼
Seed anchor: label / lat / lon / radius
       │
       ▼
POST /api/site/preview
  → Scout/RAG discovery plan generated
  → Provider readiness check
  → Site coverage assessment
       │
       ▼
POST /api/site/runs { action: "maps_sweep" }
  → Draft Run created (manifests/, 04_agentic/)
  → SiteScout starts async background sweep
  → Returns runRef immediately
       │
       ▼
POLL job events OR poll SiteScout status
  → maps_candidate_registry.json: running → completed
       │
       ▼
OPERATOR REVIEWS candidates in Decision Room
  → Approves / Rejects each candidate
  → POST /api/site_scout { action: "update_reviews" }
       │
       ▼
POST /api/site/runs { sourceRunRef: <draft_run_ref> }
  → Math pipeline attaches to existing draft run folder
  → Only APPROVED candidates promoted to optimizer
  → Runs stages 1.1A → 1.6
       │
       ▼
GET /api/site/runs/{runRef}/dashboard
  → Full financial/spatial dashboard available
  → Explainability bullets, facility cards, sensitivity narratives
       │
       ▼
POST /api/agentic { runRef }
  → LangGraph tribunal launches for this run
  → CFO agent vs Risk agent adversarial debate
  → Investment verdict: PROCEED / CONDITIONAL / HALT
  → Field operations tasks (if HALT or CONDITIONAL)
  → Investment memo written
       │
       ▼
ANALYST verifies field tasks
  → POST /api/v1/field-feedback
  → Reward signals computed and stored
  → MARL training improves future calibration
```

---

## 4. SiteScout Discovery Architecture

```
ANCHOR COORDINATE + RADIUS
         │
         ▼
    ┌────────────────────────────┐
    │ Scout / RAG Discovery Plan │
    │  - coordinate-scoped bbox  │
    │  - feedstock target list   │
    │  - priority sectors        │
    └────────────┬───────────────┘
                 │
         ┌───────┴──────────────────────────────────┐
         │                                          │
         ▼                                          ▼
┌─────────────────────┐                  ┌──────────────────────────┐
│ MAPS PROVIDERS      │                  │ WEB EVIDENCE PROVIDERS   │
│                     │                  │                          │
│ 1. Google Places    │                  │ 1. Brave Search          │
│    (primary)        │                  │    (primary)             │
│ 2. Bright Data Maps │                  │ 2. DDGS (fallback)       │
│    (staged review)  │                  │                          │
│ 3. Overpass         │                  └──────────────────────────┘
│    (zero-cost/      │
│     enrichment)     │
│ 4. Client inventory │
│    (last resort)    │
└─────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────────────┐
│ BATCH LLM QUALIFICATION (Claude-first, Pydantic structured output)  │
│                                                                      │
│ Per candidate:                                                       │
│  - company_name, category, estimated_waste_tons_monthly             │
│  - waste_relevance_score, treatability, handling_difficulty         │
│  - contact_priority, confidence_score, reasoning                    │
└────────────────────────────────┬────────────────────────────────────┘
                                  │
         ┌────────────────────────┴──────────────────────┐
         │                                               │
         ▼                                               ▼
┌────────────────────┐                       ┌──────────────────────────┐
│ 02_interim/        │                       │ 04_agentic/              │
│ poi_registry.json  │                       │ maps_candidate_registry  │
│ (optimizer input)  │                       │ (human review staging)   │
│                    │                       │                          │
│ dynamic_poi_       │                       │ thermo_role              │
│ registry.json      │                       │ optimizer_category       │
│ (discovery context)│                       │ matched_target_id        │
└────────────────────┘                       │ GraphRAG triplets        │
                                             └──────────────────────────┘
```

---

## 4b. Unified `SpatialIntelligenceWorkflow` (2026-05-25)

The orchestration boundary now lives in [src/workflow.py](../../src/workflow.py). Every CLI + API caller builds a `WorkflowSpec` and calls `execute()`. The workflow enforces four invariants structurally: SiteScout runs at most once, the Approval Gate always runs, the Circuit Breaker always evaluates, Phase 2 is strictly opt-in. See [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md).

```
WorkflowSpec(spec)
   │
   ▼
SpatialIntelligenceWorkflow.execute()
   │
   ├── workflow.started  →  logs/workflow.jsonl
   │
   ├── ① PHASE 0 — DiscoveryOrchestrator                    (skippable: --use-approved-registry)
   │     │   src/phase0_discovery.py  →  SiteScoutRunner
   │     │   • Polyglot keyword corpus (en/ms/zh)
   │     │   • Progressive tiers (25 → 50 → 75 → 100 km)
   │     │   • BrightData → Google Places → Overpass cascade
   │     │   • Brave Search web evidence
   │     │   • Batch LLM qualification + Constitutional Critic
   │     │   • Top-N Sentinel-2 + SAR verifier (opt-in)
   │     │   • KG persistence (UUID5 entity resolution)
   │     └── DiscoveryResult{registry_path, cognitive_failure, total_candidates}
   │         → 04_agentic/maps_candidate_registry.json (+ .ndjson sidecar)
   │
   ├── ② APPROVAL GATE — ApprovalGate.apply(ApprovalSpec)
   │     │   src/agentic_layer/approval_gate.py
   │     │   ┌───────────────────────────────────────────────────────────┐
   │     │   │  Modes: auto_approve_all (default) | manifest             │
   │     │   │         interactive_cli | api_callback                    │
   │     │   │  refuse_on_cognitive_failure = True (safe default)        │
   │     │   │  minimum_approved threshold                                │
   │     │   └───────────────────────────────────────────────────────────┘
   │     └── ApprovalResult{approved_count, rejected_count, …}
   │         → 04_agentic/approved_candidate_registry.json
   │         → exports WTB_MAPS_CANDIDATE_REGISTRY for Phase 1
   │
   ├── IF spec.dry_run: return                                ← cost-estimation flow exits here
   │
   ├── ③ PHASE 1 — SpatialIntelligencePipeline.run_pipeline()
   │     │   src/pipeline_orchestrator.py
   │     │   1.1A Topology Extraction       (Overpass + OSRM + elevation)
   │     │   1.1B Metric Projection          (+ H3 hierarchical screening)
   │     │   1.2  TDA / Witness Topology
   │     │   1.3  GATv2 / RGCN / Temporal GNN Scoring
   │     │
   │     │       ┌────────────────────────────────────────┐
   │     │       │ ④ COGNITIVE CIRCUIT BREAKER            │
   │     │       │ src/runtime/circuit_breaker.py         │
   │     │       │ Checks: cognitive_failure / status     │
   │     │       │   • RAG-defaults > threshold           │
   │     │       │   • legacy POI parsing errors          │
   │     │       │   • dual LLM provider failure rate     │
   │     │       │ abort? → halt; reasons → manifest      │
   │     │       └────────────────────────────────────────┘
   │     │
   │     │   1.4  ALNS Optimization
   │     │   1.5  Business Case / DCF
   │     │   1.6  Monte Carlo (optional)
   │     └── 03_processed/{master_plan, business_case, dcf, sensitivity_pareto}.json
   │
   ├── ⑤ PHASE 2 (opt-in) — TribunalOrchestrator.execute()
   │     │   src/phase2_tribunal.py  →  agentic_layer/graph/workflow
   │     │   • Regulatory + Environmental + Community + Contract specialists
   │     │   • Constitutional Critic (TR1–TR4)
   │     │   • Tribunal Ensemble (N runs, sticky-HALT)
   │     │   • Narrative Dossier (executive_dossier_v2)
   │     └── 05_deliberation/{tribunal_verdict.json, narrative_dossier.md}
   │
   └── workflow.completed  →  logs/workflow.jsonl  →  SSE /api/v1/workflows/{ref}/stream
```

### Telemetry plane

```
workflow.started ──┐
phase.started     ─┤
phase.completed   ─┼─► <run_dir>/logs/workflow.jsonl  (append-only JSON Lines)
phase.failed      ─┤    │
workflow.completed ┘    ▼
workflow.failed       jq / Loki / SSE consumers
                      tests assert event sequences deterministically
```

---

## 5. LangGraph V6 Cognitive Board

```
INPUT: selected run artifacts (03_processed/, 04_agentic/)
         │
         ▼
    SUPERVISOR (Plan-and-Solve, MAX_ITERATIONS=10)
    Routes based on 7 rules: data_agent first, pipeline_execution before
    analytics, specialists before tribunal, narrative last.
         │
    ┌────┴──────────────────────────────────────────────────────────────┐
    │      │            │             │             │              │
    ▼      ▼            ▼             ▼             ▼              ▼
  DATA  PIPELINE   LOGISTICS    NEURO-       CHEMISTRY        (base specialists)
  AGENT EXECUTION  AGENT        LOGISTICS    AGENT
        (attach/                AGENT
         launch run)
    │      │            │             │             │              │
    ├──────┴────────────┴─────────────┴─────────────┴──────────────┤
    │                                                                │
    ▼                                                                ▼
  REGULATORY     ENVIRONMENTAL    COMMUNITY      CONTRACT     (due-diligence specialists)
  AGENT          AGENT            AGENT          AGENT         Roadmap 3.3 / Step 8.5
    │              │                │              │
    └──────────────┴────────────────┴──────────────┘
                         │
                         ▼
        ┌─────────────────────────────────────────────────────┐
        │       DEBATE TRIBUNAL                               │
        │                                                     │
        │  ┌───────────┐                                      │
        │  │ CFO Agent │──── PRO-INVESTMENT (NPV, IRR,        │
        │  └───────────┘     uncertainty bounds — TR1)        │
        │       │                                             │
        │       ▼ multi-round adversarial exchange            │
        │  ┌────────────┐                                     │
        │  │ Risk Agent │──── HALT/CONDITIONAL grounded in    │
        │  └────────────┘     data citations + risk_flags (TR2)│
        │       │                                             │
        │       ▼                                             │
        │  CONSTITUTIONAL CRITIC (TR1–TR4)                    │
        │   one-shot revision or pass-through audit tag       │
        │       │                                             │
        │       ▼                                             │
        │  Single-run verdict: PROCEED / CONDITIONAL / HALT   │
        └─────────────────────────────────────────────────────┘
                         │
                         │  (when WTB_TRIBUNAL_ENSEMBLE_RUNS ≥ 2)
                         ▼
        ┌─────────────────────────────────────────────────────┐
        │  ENSEMBLE CONSENSUS — Roadmap 3.2 / Step 8.4        │
        │                                                     │
        │  N independent debates with varied temperatures     │
        │      (0.10 → 1.00 step 0.15)                        │
        │  Weighted majority: 1.0 + 0.25 if internal consensus│
        │  Sticky-HALT tie-break on P10_ROI_NEGATIVE /        │
        │      P10_LOSS_POSSIBLE                              │
        │  CONSENSUS_DISAGREEMENT_HIGH flag on high variance  │
        └─────────────────────────────────────────────────────┘
                         │
                         ▼
                 NARRATIVE AGENT
                  Investment memo + narrative dossier
                  (executive summary, due-diligence findings,
                   risk register with disagreement annotation,
                   field-operations action plan, appendices)
                         │
                         ▼
              OUTPUT to <run>/04_agentic/:
                  investment_verdict.json
                  debate_transcript.json    (one per ensemble run)
                  final_investment_memo.md
                  agent_reports.json
                  field_operations_tasks.json
                  → cache/training/node_labels.ndjson  (verdict labels for GATv2)
```

---

## 6. Portfolio Optimisation Flow

```
ANCHOR RUNS  (one per anchor; can be the same scenario across cities)
  │
  ├── 20260504T091913Z  (Region A Example Site)        ROI 14.2%, σ 4.1%, CAPEX €12.5M
  ├── 20260511T133008Z  (Region C Example Region)     ROI 12.0%, σ 3.6%, CAPEX €11.0M
  └── 20260511T162007Z  (Region B)   ROI 10.4%, σ 5.0%, CAPEX €13.2M
       │
       │  user assembles projections in the Portfolio Cockpit
       ▼
POST /api/v1/portfolio/optimize
  budget_eur: 50_000_000
  risk_aversion: 0.5
  correlation_rho: 0.2
  solver: mean_variance | binary_greedy
  allow_partial: true
  persist_to_run: {city_slug, run_ref}
       │
       ▼
┌──────────────────────────────────────────────┐
│  Mean-Variance Solver (SLSQP)                │
│    maximise  Σ wᵢ μᵢ - λ wᵀ Σ w              │
│    subject to budget + nonneg + (≤1)         │
│                                              │
│  Fallback: Binary Greedy                     │
│    sort by (μ - market) / σ                  │
│    walk list, take if budget allows          │
└──────────────────────────────────────────────┘
       │
       ▼
POST /api/v1/portfolio/efficient-frontier
  λ ∈ log-spaced grid
  → one point per λ with its own solver_used
       │
       ▼
<run>/04_agentic/portfolio_optimization.json
       │
       ▼
Decision Room — Portfolio Cockpit (/site?mode=portfolio)
   • PortfolioConfigPanel
   • EfficientFrontier chart (per-point solver badge)
   • AllocationChart (pie + bar)
```

---

## 7. Persistence & Memory Plane

```
LOCAL DEFAULT                       POSTGRES / PGVECTOR (opt-in)
────────────────                    ────────────────────────────
FAISS in-process       ◄── WTB_VECTOR_STORE=pgvector ──►  pgvector
cache/faiss_index/                  HNSW + cosine, 384-dim
                                    rag_passages table

cache/kg_store/v1.json ◄── WTB_KG_STORE=postgres ──►     PostgresKGStore
JSON store (PoC)                    kg_entities + kg_edges
                                    tenant-scoped, blocking indexes

SQLite checkpoints     ◄── WTB_MEMORY_BACKEND=postgres ─► PostgresAgenticMemory
langgraph-checkpoint-                agentic_episodes table
sqlite                              (tenant, workspace, project)

Tenancy keys propagate across all three:
  WTB_TENANT_ID  /  WTB_WORKSPACE_ID  /  WTB_PROJECT_ID
```

---

---

## 6. SaaS Transition Layer (Runtime Modules)

```
CURRENT (local PoC mode)           PRODUCTION TARGET
         │                                  │
         ▼                                  ▼
┌─────────────────────┐      ┌──────────────────────────────┐
│ Local subprocess    │ ──►  │ Academy Redis Streams        │
│ execution           │      │ + distributed worker fleet   │
└─────────────────────┘      └──────────────────────────────┘

┌─────────────────────┐      ┌──────────────────────────────┐
│ data/scenarios/     │ ──►  │ S3-compatible object store   │
│ file-based artifacts│      │ + LocalArtifactStore adapter │
└─────────────────────┘      └──────────────────────────────┘

┌─────────────────────┐      ┌──────────────────────────────┐
│ JSON manifests      │ ──►  │ Postgres read models         │
│ run_status.json     │      │ + RunRepository adapter      │
└─────────────────────┘      └──────────────────────────────┘

┌─────────────────────┐      ┌──────────────────────────────┐
│ No auth             │ ──►  │ OIDC + RBAC enforcement      │
│                     │      │ + tenant isolation           │
└─────────────────────┘      └──────────────────────────────┘

┌─────────────────────┐      ┌──────────────────────────────┐
│ Single-model LLM    │ ──►  │ Topaz cost/latency-aware     │
│ calls               │      │ model router with budgets    │
└─────────────────────┘      └──────────────────────────────┘
```

All transition seams are implemented as adapter interfaces in `src/runtime/`. The default execution path remains local subprocess execution until each adapter is bound to its production infrastructure. This is a compatibility-first migration strategy.

---

## References

- [Architecture Overview](overview.md)
- [Runtime SaaS Layer](runtime-saas-layer.md)
- [Module Map](module-map.md)
