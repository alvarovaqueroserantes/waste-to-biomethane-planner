# Agents Overview

**Last Updated:** 2026-05-25

For the technical deep dive: [Agentic Intelligence](../technical/agentic-intelligence.md). For the multi-run consensus algorithm: [Tribunal Ensemble](../technical/tribunal-ensemble.md). For the RLAIF loop: [Learning Loop](learning-loop.md). For how the agents fit into the broader workflow: [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md).

> **2026-05-25 update.** Both the SiteScout agent (Phase 0) and the LangGraph V6 Cognitive Board (Phase 2) are now invoked exclusively through `SpatialIntelligenceWorkflow`. The wrapping orchestrators (`DiscoveryOrchestrator` and `TribunalOrchestrator`) add telemetry, START/END logging, and typed-spec inputs without touching the underlying agent code. Cross-cutting agentic services that landed since the prior refresh:
>
> - `entity_capacity_kg.py` — entity-capacity-aware KG enrichment.
> - `escalation_router.py` — operator-escalation routing.
> - `evidence_enrichment.py` — second-pass evidence aggregation for under-resolved candidates.
> - `horeca_basin_builder.py` — basin-clustering for HORECA collection routes.
> - `input_validator.py` — structural validation of operator inputs / scenarios.
> - `name_category_sanity.py` — name vs. inferred-category sanity rule (Example Industrial Park Peer D Cocoa case).
> - `retrieval_evaluator.py` — RAG retrieval-quality scoring.
> - `auditors.py` — additional state-graph auditors invoked by the supervisor.

> **2026-05-26 update — multi-country generalisation (S1-S4 sprints).**
>
> - **Specialists** ([specialists-and-enrichers.md](../technical/specialists-and-enrichers.md)) — six typed specialist agents (`pome_specialist`, `poultry_specialist`, `food_waste_specialist`, `municipal_organic_specialist`, `agro_industrial_specialist`, `horeca_basin_specialist`) replace the generic LLM rubric for their categories. Each runs a deterministic tier-resolution ladder (web evidence → registry lookup → corpus default).
> - **Enrichers** — six parallel registry-specific fetchers (`body_b_enricher`, `gleif_enricher`, `opencorporates_enricher`, `wikidata_enricher`, `sentinel2_size_enricher` H3.A) plus the `registry_fanout` validator (H2.A). The fan-out flags `disagreement=True` when registries diverge > 15 %, feeding the active-learning queue.
> - **Country-Pack Discovery Agent (S4)** (country-bootstrap-agent.md) — rule-based ReAct loop that drafts `config/country_packs/_drafts/<ISO2>.yaml` for unknown countries using 5 free / open-data tools (ISIC sub-tree, EU Open Data, World Bank, FAOSTAT, national portals).
> - **Universal Entity Resolver (S2)** ([multilingual-processing.md §Universal IDs](../technical/multilingual-processing.md#universal-ids-s2--works-with-s3-normalisation)) — cascades canonical name + country across Wikidata → OpenCorporates → GLEIF → ROR; resulting `UniversalIdSet` is persisted on every KG entity for cross-country clustering.
> - **Multilingual stack (S3)** — NLLB-200 translator wrapper, XLM-RoBERTa cross-lingual NER, transliteration-aware text normalizer, multilingual unit extractor (regex over a per-language YAML).
> - **Bayesian Capacity Model (S4)** ([bayesian-capacity-model.md](../technical/bayesian-capacity-model.md)) — conjugate-normal mixture posterior over `t_per_month` that combines Sentinel-2 footprint, OSM building counts, transport-hub distance, UNIDO INDSTAT, and Wikidata parent priors. Fires when no higher-tier evidence exists; output drives the operator's review queue.
> - **Active Learning Queue + Reflexion Writeback (S4)** ([reflexion-writeback.md](../technical/reflexion-writeback.md)) — closes research-roadmap item 4.3. Operator corrections propagate to `_overrides/<ISO2>.yaml`, `entity_capacity_kg`, and `lessons_learned.jsonl` so future runs read them back.
> - **Schema migrations (S2)** — idempotent SQLite migrator with pre-migration snapshots and transactional safety for `entity_capacity_kg.sqlite3`.

## Active agentic subsystems

- **LangGraph V6 Cognitive Board** — supervisor-routed Plan-and-Solve graph with 12 specialist nodes.
- **SiteScout Discovery Agent** — multi-provider sourcing + LLM qualification + cross-run KG; 16 phases shipped (G-01 → G-25).
- **Tribunal** — CFO vs. Risk adversarial debate with Constitutional Critic (TR1–TR4) and N-run ensemble consensus.
- **Cross-run Knowledge Graph** — persistent supply-chain entities + edges with deterministic UUID5 identity.
- **FAISS / pgvector RAG** — multimodal corporate knowledge base (PDF + Claude Vision page extraction, PPTX, CSV).
- **MARL debate training** — offline self-play trajectories.
- **GATv2 fine-tuning** — weekly cron over NDJSON verdict labels (`ops/cron/finetune_gatv2.cron`).

The runtime contract is **Claude-first, fail-closed**. OpenAI fallback is opt-in (`WTB_LLM_FALLBACK_ENABLED=1`); Ollama is the deterministic test mode.

---

## LangGraph V6 Topology

`src/agentic_layer/graph/workflow.py` — supervisor-routed graph. The supervisor re-evaluates routing at every step; safety cap `MAX_ITERATIONS=10`.

```text
START
  │
  ▼
supervisor ── data_agent ──────────────┐
            │                            │
            ├── pipeline_execution       │
            │                            │
            ├── logistics_agent          │
            ├── neuro_logistics_agent    │  base specialists
            ├── chemistry_agent          │
            │                            │
            ├── regulatory_agent         │
            ├── environmental_agent      │  due-diligence specialists
            ├── community_agent          │  (Roadmap 3.3 / Step 8.5)
            ├── contract_agent           │
            │                            │
            ├── debate_tribunal          │  CFO vs Risk + critic + ensemble
            │                            │
            └── narrative_agent ─────────┴── END
```

The supervisor follows 7 routing rules — full list in [Agentic Intelligence §2](../technical/agentic-intelligence.md#2-langgraph-v6-cognitive-board).

### Specialist roles

| Node | Role |
|---|---|
| `supervisor` | Plan-and-Solve orchestrator; routes the next node. |
| `data_agent` | RAG audit, missing-data detection, enrichment planning. |
| `pipeline_execution` | Launches / attaches to the math pipeline subprocess. |
| `logistics_agent` | TDA cocycles, void geometry, pipeline routing feasibility. |
| `neuro_logistics_agent` | Constraint-Aware Retrieval Module (CARM). |
| `chemistry_agent` | C:N ratio, Haldane toxicity, methane yield bounds. |
| `regulatory_agent` | Permits, FIT rates, compliance risk. |
| `environmental_agent` | EIA-style review: land use, protected areas, odour, effluent. |
| `community_agent` | Social-license-to-operate; stakeholder engagement. |
| `contract_agent` | Supply / off-take agreements, volume floors, counterparty risk. |
| `debate_tribunal` | Adversarial CFO vs. Risk + Constitutional Critic + ensemble consensus. |
| `narrative_agent` | Investment memo + narrative dossier synthesis. |

### Tribunal consensus

- Single-run by default.
- N-run ensemble via `WTB_TRIBUNAL_ENSEMBLE_RUNS` (varied temperatures 0.10 → 1.00 step 0.15).
- Weighted majority with sticky-HALT tie-break on `P10_ROI_NEGATIVE` / `P10_LOSS_POSSIBLE`.
- `CONSENSUS_DISAGREEMENT_HIGH` flag when verdict variance is high.
- See [Tribunal Ensemble](../technical/tribunal-ensemble.md).

### Constitutional Critic (TR1–TR4)

Hard rules enforced on every CFO / Risk message before it enters the transcript:

- **TR1** — CFO arguments cite ≥ 1 financial metric with uncertainty bounds.
- **TR2** — Risk HALT grounded in ≥ 1 `data_citations` + ≥ 1 `risk_flags`.
- **TR3** — Competitor claims cite `regional_intelligence_context`.
- **TR4** — Numeric figures traceable to structured data (advisory).

A parallel `constitutional_critic.py` enforces analogous hard rules on **SiteScout candidates** (Phase 6).

---

## SiteScout Discovery

`src/agentic_layer/site_scout_agent.py` — autonomous, multi-provider, LLM-qualified discovery.

### Tier schedule (Phase 17 production envelope)

| Tier | Radius | `WTB_SITESCOUT_VERIFY_TOP_N` |
|---|---|---|
| today | 25 km | 20 |
| sweet-spot | 50 km | 30 |
| full-power | 75–100 km | 40 |

Override: `WTB_SITESCOUT_TIER_SCHEDULE_KM=25,50,75`.

### Multi-provider cascade

- **Google Places** — structured, primary.
- **BrightData Dataset** — multi-keyword async snapshot + polling; partial-fetch fallback (Phase 17.8-D, 600 s threshold).
- **BrightData Maps** — Google Maps SERP via zone API.
- **BrightData Enrichment** — post-trim url_collection: phone, website, hours, rating (Phase 17.10-C).
- **Overpass / OSM** — zero-cost; 429 → 120 s cooldown, 2× 5xx → 60 s cooldown.
- **Brave Search** — web evidence; DuckDuckGo fallback.

### Qualification

- **Batch LLM scoring** (Phase 5 / G-09 facade): 10-candidate batches via Pydantic structured output. Concurrency `WTB_SITESCOUT_QUALIFY_WORKERS=8` (drops to `3` on OpenAI fallback to respect TPM limits).
- **Score-clamping validator** (Phase 17.9-D): handles LLMs that emit 1–10 instead of 0–1.
- **Polyglot Sourcing**: native-language queries for non-English markets.
- **Facility verifier** (Phase 9 / Step 9; `WTB_FACILITY_VERIFIER_VISUAL=1`): Sentinel-2 + Claude Vision optical + Sentinel-1 SAR fallback. See [Facility Verifier](../technical/facility-verifier.md).

### Persistent supply-chain KG

SiteScout writes back to a persistent supply-chain Knowledge Graph at the end of each run:

- Default JSON store at `cache/kg_store/v1.json`.
- Optional `PostgresKGStore` (multi-tenant) via `WTB_KG_STORE=postgres`.
- Deterministic UUID5 entity identity from `(country_iso2, normalised_canonical_name)`.
- Five-level entity resolution: operator override → deterministic → embedding → LLM → fresh.
- Phase 17.13-B operator-grade metadata (industry_code, lat/lon, address, volume_tpd_known, source_ids).
- Visualisation via `scripts/kg_visualize.py`.
- See [Knowledge Graph](../technical/knowledge-graph.md).

### Outputs

- `<run>/04_agentic/maps_candidate_registry.json` — canonical staged registry (schema 3.0.0).
- `<run>/04_agentic/maps_candidate_registry.ndjson` — Phase 9 / G-15 streaming sidecar.
- `<run>/02_interim/poi_registry.json` — unified POI registry.
- `<run>/02_interim/dynamic_poi_registry.json` — discovery context for the run.
- Updates to `cache/kg_store/v1.json` (or Postgres backend).

---

## RAG Knowledge Base

`src/agentic_layer/rag_knowledge_base.py` — multimodal corporate RAG.

- Ingests CSV / XLSX / PDF (text + Claude Vision page extraction) / PPTX.
- Default backend: FAISS in-process (`cache/faiss_index/`).
- Optional pgvector backend (`WTB_VECTOR_STORE=pgvector`); multi-tenant via tenancy keys.
- Activation: `WTB_ENABLE_RAG=auto` (default, graceful degradation), `=1`, `=0`.
- See [Persistence Layer](../technical/persistence-layer.md).

---

## Memory & Training

- **Agentic memory** — LangGraph checkpoint store; SQLite default, Postgres adapter optional.
- **MARL debate training** — `src/agentic_layer/training/marl_debater.py`; offline self-play trajectories at `cache/marl_trajectories.db`.
- **GATv2 fine-tuning** — weekly cron over NDJSON verdict labels; see [GNN Training Pipeline](../technical/gnn-training.md) and [Learning Loop](learning-loop.md).
- **Field feedback** — `POST /api/v1/field-feedback` writes operator-curated outcomes to the `field_feedback` table; labels propagate to NDJSON for GATv2 + into the KG as edge confidence updates.

---

## Current Status

### Implemented

- Run-attached tribunal launch from FastAPI (`POST /api/v1/agentic`).
- Run-attached SiteScout maps sweep with NDJSON streaming sidecar and SSE feed.
- Provider fallback visibility through dashboard and trace/log surfaces.
- Scenario-aware anchored PoC workflow with policy-gated launches.
- Coordinate-scoped Scout / RAG feedstock discovery plans.
- Cross-run Knowledge Graph (JSON + Postgres backends; five-level entity resolution).
- Tribunal ensemble consensus with sticky-HALT conservatism.
- Constitutional Critic (TR1–TR4) on tribunal + SiteScout messages.
- Due-diligence specialists (regulatory, environmental, community, contract).
- Facility verifier (Sentinel-2 + Claude Vision + SAR) opt-in via `WTB_FACILITY_VERIFIER_VISUAL=1`.
- GATv2 fine-tuning cron with NDJSON verdict labels and versioned model registry.
- Prompt-caching coverage across every long-running agent path.
- Polyglot Sourcing (native-language queries).

### Partial

- MCP server tool surface — most tools functional; some artifact paths reference older locations.
- Active-learning closed loop — research-roadmap item 4.3 not yet started (only outstanding item).
- Multi-tenant deployment hardening — adapters complete; full production wiring (Redis, S3, RBAC) pending.

### Not Confirmed

- Stable generic operation for arbitrary global regions beyond the MY / SG / ID / TH / VN / PH / IN / ES sector-priority table. Geographies outside the table fall back to the `"GLOBAL"` profile.
- Tribunal ensemble cost / latency under N ≥ 5 at portfolio scale (works; cost grows linearly with N modulo prompt caching).

---

## References

- [Agentic Intelligence — Deep Dive](../technical/agentic-intelligence.md)
- [Tribunal Ensemble](../technical/tribunal-ensemble.md)
- [Knowledge Graph](../technical/knowledge-graph.md)
- [Facility Verifier](../technical/facility-verifier.md)
- [Prompt Caching](../technical/prompt-caching.md)
- [Persistence Layer](../technical/persistence-layer.md)
- [GNN Training Pipeline](../technical/gnn-training.md)
- [Learning Loop (RLAIF)](learning-loop.md)
- SiteScout Implementation Phases
- Research Roadmap
