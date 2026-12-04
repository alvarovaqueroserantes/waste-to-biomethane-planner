# Biomethane Planner — Agentic Intelligence Layer

**Last Updated:** 2026-05-26
**Audience:** AI engineers, LLM application developers, technical architects.

> **2026-05-26 — sprint S1-S4 closure.** Six typed **Specialists** + six **Enrichers** with **H2.A multi-registry fan-out validator** now own per-category tonnage estimation; the **H3.A Sentinel-2 size proxy** adds a deterministic Tier-2.5 enricher; the **Country-Pack Discovery Agent** (S4) bootstraps any new country via 5 free open-data tools; the **Universal Entity Resolver** (S2) cascades Wikidata → OpenCorporates → GLEIF → ROR; the **Multilingual stack** (S3 — NLLB-200 + XLM-RoBERTa + transliteration-aware normalizer) handles non-Latin-script evidence; the **Bayesian Capacity Model** (S4) closes the thin-data gap; the **Active Learning Queue + Reflexion Writeback** (S4) closes research-roadmap item 4.3. See [Specialists & Enrichers](specialists-and-enrichers.md), [Country Packs](country-packs.md), Country Bootstrap Agent, [Multilingual Processing](multilingual-processing.md), [Bayesian Capacity Model](bayesian-capacity-model.md), [Reflexion Writeback](reflexion-writeback.md).

This document is the deep-dive on the agentic stack: SiteScout, the LangGraph V6 Cognitive Board, the constitutional + ensemble tribunal, and the RLAIF learning loop. For higher-level orientation, start with [Agents Overview](../agents/overview.md). For how the agentic stack composes into the end-to-end workflow alongside the math pipeline, see [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md) — the canonical orchestrator that wraps SiteScout (Phase 0) and the LangGraph tribunal (Phase 2) under a single `WorkflowSpec`.

---

## 1. SiteScout Discovery Agent

### Purpose

SiteScout is the autonomous deal-sourcing agent. Given an anchor coordinate and a feedstock plan, it produces a ranked, evidence-bearing candidate registry under `<run>/04_agentic/maps_candidate_registry.json`.

**Source:** [src/agentic_layer/site_scout_agent.py](../../src/agentic_layer/site_scout_agent.py) (~4 200 lines).
**Registry schema:** `SITESCOUT_REGISTRY_SCHEMA_VERSION = "3.0.0"` (Phase 14 freeze).

### Production envelope (Phase 17)

| Tier | Radius | `WTB_SITESCOUT_VERIFY_TOP_N` | Use case |
|---|---|---|---|
| today | 25 km | 20 | Fast discovery for immediate decisions |
| sweet-spot | 50 km | 30 | Standard regional sourcing |
| full-power | 75–100 km | 40 | Exhaustive regional sweep |

Tier schedule is env-driven (`WTB_SITESCOUT_TIER_SCHEDULE_KM=25,50,75`).

### Execution architecture

```
1. Discovery plan
   ├── RAG-driven sector targeting (when WTB_ENABLE_RAG=1/auto)
   ├── Coordinate-scoped LLM plan (Haiku-class)
   └── Deterministic fallback (carbon-rich POME + nitrogen-rich poultry)

2. Sweep tier controller (Phase 4 / G-08)
   ├── Progressive radii (25 → 50 → 75 km)
   ├── Stop conditions: saturation, marginal_rate < ε, max_tier, budget
   └── Tier-batch BrightData cache: one /scrape per tier, all keywords

3. Maps provider sweep (cascading)
   ├── Google Places — structured, primary
   ├── BrightData Dataset — multi-keyword async snapshot + polling
   │   • Phase 17.8-D partial-fetch fallback (600 s threshold)
   ├── BrightData Maps — Google Maps SERP via zone API
   ├── BrightData Places Enrichment — post-trim url_collection (Phase 17.10-C)
   └── Overpass / OSM — zero-cost; 429 → 120 s, 2× 5xx → 60 s circuit breaker

4. Web evidence (Brave Search; DuckDuckGo fallback)
   ├── Polyglot Sourcing: native-language queries for non-English markets
   └── Chunked fetch with per-task timeouts

5. Batch LLM qualification (Phase 5 / G-09 facade)
   ├── 10-candidate batches → Pydantic structured output
   ├── Concurrency: WTB_SITESCOUT_QUALIFY_WORKERS=8 (3 on OpenAI fallback)
   ├── Score clamping validator (Phase 17.9-D)
   └── Constitutional Critic (Phase 6 / G-10)

6. Facility verification (Phase 9 / Step 9)
   ├── Sentinel-2 + Claude Vision optical detection
   └── Sentinel-1 SAR fallback (cloud-independent)

7. GraphRAG triplet extraction (Phase 17.10-G dedicated LLM)
   ├── Subject-Predicate-Object triplets
   └── Merged into persistent KG with UUID5 dedup

8. Entity resolution (Phase 15 / G-22)
   ├── Level 0 — operator override
   ├── Level 1 — deterministic UUID5
   ├── Level 2 — embedding cosine (≥ 0.85)
   ├── Level 3 — LLM disambiguation
   └── Level 4 — fresh

9. Registry assembly + NDJSON streaming sidecar (Phase 9 / G-15)
   └── 04_agentic/maps_candidate_registry.{json,ndjson}
```

See [knowledge-graph.md](knowledge-graph.md) for the resolver, [facility-verifier.md](facility-verifier.md) for the satellite layer, and SiteScout Implementation Phases for the full G-01 … G-25 ledger.

### Schema-version timeline

| Version | Phase | Additions |
|---|---|---|
| 2.0.0 | 1 | Baseline |
| 2.0.1 | 1 | `rag_status` + per-query `rag_citations` |
| 2.0.2 | 2 | `provenance_bundle`, `priority_score`, `dedup_cluster_id`, `duplicate_of` |
| 2.0.3 | 3 | `sweep_tiers` + `sweep_final_stop_reason` |
| 2.1.0 | 6 | `qualification_warning`, `sitescout_health` |
| 2.1.1 | 7 | `kg_links` per candidate, `kg_hints` on discovery_plan |
| 2.1.2 | 9 | `streaming_artifact` (NDJSON sidecar) |
| 2.2.0 | 11 | Schema-version enforcement entry |
| 3.0.0 | 14 | Phase 17.13-B operator-grade metadata: industry_code, lat/lon, address, volume_tpd_known, source_ids |

Schema-version drift is policed by [scripts/check-schema-version-changelog.py](../../scripts/check-schema-version-changelog.py) in CI.

### Feedstock heuristics (`feedstock_heuristics.py`)

- Coordinate-bbox → ISO-2 country code (30+ countries, deterministic fallback to `"GLOBAL"`)
- Sector priority table per country (e.g. MY: palm oil, poultry, rubber; ES: olive, dairy, slaughterhouse)
- Sector → query expansion (e.g. "palm oil" → ["palm oil mill", "palm kernel mill"])
- Dynamic override injection (`inject_dynamic_sector_priorities`) for runtime updates
- Two-target co-digestion: `carbon_rich_liquid_equivalent` + `nitrogen_rich_manure_equivalent`

### Cognitive provider error handling

If all LLM providers are unavailable, SiteScout raises `CognitiveProviderError`. The pipeline orchestrator's **Cognitive Circuit Breaker** ([pipeline_orchestrator.py L334–355](../../src/pipeline_orchestrator.py)) catches this on the next pipeline pass and halts before ALNS executes. Principle: **fail loud, never run ALNS on hallucinated data.**

### Candidate qualification schema

```python
class QualifiedDiscoveryCandidate(BaseModel):
    company_name: str
    category: str               # pome | poultry | food_waste | other_waste
    estimated_waste_tons_monthly: float | None  # nullable since Phase 17.4
    tonnage_source: str         # extracted | inferred | no_info_extracted
    waste_relevance_score: float                # 0.0–1.0
    treatability: str           # easy | moderate | difficult
    handling_difficulty: str    # low | medium | high
    contact_priority: str       # immediate | high | medium | low
    confidence_score: float                     # 0.0–1.0
    evidence_strength: float                    # 0.0–1.0 (Phase 17.3 decoupled)
    reasoning: str
```

The score-clamping validator (Phase 17.9-D) detects LLMs that emit `1–10` instead of `0–1` and rescales: `(1,10] / 10`, `(10,100] / 100`, clamp to `[0,1]`.

---

## 2. LangGraph V6 Cognitive Board

The legacy V1 DAG was replaced by a supervisor-routed Plan-and-Solve graph (V6). The supervisor re-evaluates routing at every step, allowing flexible agent chaining and graceful degradation.

### Topology

```
START
  ▼
supervisor ─► data_agent ─┐
            │              │
            ├─► pipeline_execution
            │              │
            ├─► logistics_agent
            ├─► neuro_logistics_agent
            ├─► chemistry_agent
            ├─► regulatory_agent          (Step 8.5)
            ├─► environmental_agent       (Step 8.5)
            ├─► community_agent           (Step 8.5)
            ├─► contract_agent            (Step 8.5)
            ├─► debate_tribunal           (CFO vs Risk, constitutional critic)
            └─► narrative_agent ──► END
```

Source: [src/agentic_layer/graph/workflow.py](../../src/agentic_layer/graph/workflow.py).

### Safety guarantees

- `MAX_ITERATIONS = 10` in the supervisor prevents infinite loops.
- Deterministic fallback (V1 pipeline) when no LLM is available.
- All routing decisions logged to the audit trail.

### Supervisor routing rules

The supervisor (`graph/agents/supervisor.py`) follows 7 rules:

1. **ALWAYS data_agent first** (if not yet completed) — guarantees readiness audit.
2. **ALWAYS pipeline_execution before analytics** — no debate without numbers.
3. **NEVER debate before logistics + chemistry** — base specialists first.
4. **Due-diligence specialists** (regulatory / environmental / community / contract) before tribunal.
5. **ALWAYS narrative last**.
6. **Force narrative + FINISH at iteration ≥ 10**.
7. **On blocked/failed**: narrative (memo describes blockage), then FINISH.

### State schema (`graph/state.py`)

```python
class GraphState(TypedDict):
    user_prompt: str
    scenario_city: str
    pipeline_request: PipelineRequest
    goal_profile: dict
    missing_data_flags: MissingDataFlags
    audits: dict
    agent_reports: dict[str, AgentReport]
    debate_transcript: list[DebateMessage]
    tool_execution_log: list
    errors: list[str]
    warnings: list[str]
    enrichment_actions: list[str]
    investment_verdict: InvestmentVerdict | None
    memo: str | None
```

Merge reducers (lines 22–42 of `state.py`):

- `merge_dicts()` — update semantics for `audits`, `agent_reports`.
- `merge_string_lists()` — append-only for `errors`, `warnings`, `enrichment_actions`.
- `merge_message_lists()` — append-only for `debate_transcript`, `tool_execution_log`.

### Specialist nodes

| Node | Role | Key outputs |
|---|---|---|
| `data_agent` (~410 LOC) | RAG audit, missing-data detection, enrichment planning | `audits`, enrichment recommendations |
| `pipeline_execution` (~159 LOC) | Subprocess driver for the math backend (~66 s typical) | `PipelineRunResult` |
| `logistics_agent` (~229 LOC) | TDA cocycles, pipeline routing, void geometry | Logistics findings + risk flags |
| `neuro_logistics_agent` (~294 LOC) | Constraint-Aware Retrieval Module (CARM) | Spatial-symbolic critique |
| `chemistry_agent` (~311 LOC) | C:N, Haldane toxicity, methane yield bounds | Blend suitability score |
| `regulatory_agent` (~319 LOC) | Permits, FIT rates, compliance risk | Regulatory findings |
| `environmental_agent` (~374 LOC) | EIA-style review | Land-use / odour / effluent risk |
| `community_agent` (~410 LOC) | Social-license-to-operate | Stakeholder engagement plan |
| `contract_agent` (~543 LOC) | Supply / off-take agreements, volume floors, counterparty concentration | Contract risk findings |
| `debate_tribunal` | Adversarial CFO vs Risk, constitutional critic, ensemble consensus | `investment_verdict` |
| `narrative_agent` (~856 LOC) | Investment memo + narrative dossier | `memo`, full audit appendices |

### Constitutional Critic (TR1–TR4)

[tribunal_critic.py](../../src/agentic_layer/services/tribunal_critic.py) enforces:

- **TR1** — CFO arguments cite ≥ 1 financial metric with uncertainty bounds.
- **TR2** — Risk HALT grounded in ≥ 1 `data_citations` + ≥ 1 `risk_flags`.
- **TR3** — Competitor claims cite `regional_intelligence_context`.
- **TR4** — Numeric figures traceable to structured data (advisory).

On violation: one-shot LLM revision; if still violated, pass-through with an audit tag.

A parallel `constitutional_critic.py` enforces analogous hard rules on **SiteScout candidates** (Phase 6).

### Ensemble consensus

When `WTB_TRIBUNAL_ENSEMBLE_RUNS=N` (N ≥ 2):

- N independent tribunal runs with varied temperatures (0.10 → 1.00, step 0.15).
- Weighted majority: base 1.0 + 0.25 per internal-consensus run.
- Sticky-HALT tie-break when any run carries `P10_ROI_NEGATIVE` or `P10_LOSS_POSSIBLE`.
- `CONSENSUS_DISAGREEMENT_HIGH` flag for high inter-run variance.

See [tribunal-ensemble.md](tribunal-ensemble.md) for the full algorithm and flag set.

### Verdict resolution

```python
def _resolve_verdict(rounds, risk_flags, conditions):
    if any(flag in ("P10_ROI_NEGATIVE", "HALDANE_INHIBITION_RISK") for flag in risk_flags):
        return "HALT"
    if "ROI_SPREAD_EXCESSIVE" in risk_flags:
        return "CONDITIONAL"
    if len(risk_flags) >= 2:
        return "CONDITIONAL"
    return "PROCEED"
```

### Narrative agent + dossier

The narrative agent (`graph/agents/synthesizer.py`, ~856 LOC) synthesises the final Investment Memo. Sections:

- Executive Summary
- Business Case Snapshot
- Due-Diligence Findings (per specialist)
- Risk Register (with consensus-disagreement annotation if applicable)
- Field Operations Action Plan
- Appendices: tribunal transcript(s), audit trails, full agent reports
- RAG dossier integration (memo templates per geography)

---

## 3. LLM Provider Strategy

All agents use the shared factory in [claude_provider.py](../../src/agentic_layer/claude_provider.py) (~990 LOC).

### Role-specific models

| Factory | Env knob | Default |
|---|---|---|
| `build_claude_chat_model()` | `WTB_CLAUDE_MODEL` | `claude-sonnet-4-6` |
| `build_reasoning_model()` | `WTB_CLAUDE_REASONING_MODEL` | inherits Claude model |
| `build_supervisor_model()` | `WTB_CLAUDE_SUPERVISOR_MODEL` | inherits |
| `build_debate_model()` | `WTB_CLAUDE_DEBATE_MODEL` | inherits |
| `build_narrative_model()` | `WTB_CLAUDE_NARRATIVE_MODEL` | inherits |
| `build_vlm_model()` | `WTB_CLAUDE_VLM_MODEL` | inherits |
| `build_utility_model()` | `WTB_CLAUDE_UTILITY_MODEL` | `claude-haiku-4-5` |

### Fallback ladder

1. **Claude (Anthropic)** — primary, fail-closed by default.
2. **OpenAI** — opt-in (`WTB_LLM_FALLBACK_ENABLED=1`). Fallback adapter strips Anthropic-specific features (cache control, beta headers).
3. **Ollama** — deterministic local; auto-started when `WTB_TESTING_MODE=1`.

Every transition is logged to `data/.llm_provider_status.json` (active provider, fallback status, last error). The status is surfaced via `GET /api/v1/llm-status`.

### Prompt caching

`cached_system_message()` and `cached_text_block()` wrap prompts in `cache_control: {"type":"ephemeral"}`. Floor varies by model (1024 tokens for Sonnet/Opus, 2048 for Haiku). See [prompt-caching.md](prompt-caching.md).

### Cost-aware routing

- Haiku for triage / qualification / triplet extraction.
- Sonnet for reasoning, debate, narrative.
- Opus reserved for highest-stakes decisions when explicitly configured.
- Routing decisions logged via the `topaz` router (`src/runtime/topaz/router.py`).

---

## 4. Persistent Memory & Knowledge

### Agentic memory (LangGraph checkpoints)

- Default: SQLite (`langgraph-checkpoint-sqlite`).
- Optional Postgres adapter (`PostgresAgenticMemory`); see [persistence-layer.md](persistence-layer.md).
- API: `store_episode(state, verdict, memo)`, `recall_similar(city, keyword, top_k)`.

### Cross-run Knowledge Graph

- Default: JSON file at `cache/kg_store/v1.json`.
- Optional Postgres backend (`PostgresKGStore`).
- Deterministic UUID5 entity identity, 5-level entity resolution, Phase 17.13-B operator-grade metadata.
- Triplet extraction via dedicated GraphRAG LLM (Phase 17.10-G).
- Visualisation: `scripts/kg_visualize.py`.

See [knowledge-graph.md](knowledge-graph.md).

### Vector store (RAG)

- Default: FAISS in-process.
- Optional pgvector adapter; HNSW + cosine over 384-dim sentence-transformer embeddings.
- Multi-tenant via `WTB_TENANT_ID` / `WTB_WORKSPACE_ID` / `WTB_PROJECT_ID`.

### RAG knowledge base

- Multimodal: PDF (text + Claude Vision page extraction), PPTX, CSV.
- Scope inference: domain / feedstock / geography from file path tokens.
- Activation: `WTB_ENABLE_RAG=auto` (graceful degradation), `=1` (mandatory), `=0` (disabled).
- Poppler dependency for PDF rendering: `WTB_POPPLER_PATH`.

---

## 5. RLAIF Learning Loop

See [Learning Loop](../agents/learning-loop.md) for the full specification.

### Summary

1. Risk Agent emits `field_operations_tasks` when voting HALT / CONDITIONAL.
2. Field analysts submit outcomes via `POST /api/v1/field-feedback`.
3. Reward signals: +1.0 (confirmed), −0.8 (rejected), −0.4 (tonnage overestimate), …
4. Stored in the `field_feedback` SQLite table (Postgres adapter available).
5. Verdict-driven NDJSON labels are emitted at memo-sign time (idempotent).
6. Weekly cron (`ops/cron/finetune_gatv2.cron`) refits GATv2 when ≥ `MIN_LABELS` labels are present.
7. `scripts/finetune_gatv2.py` and `scripts/train_gatv2.py` orchestrate the training; `WTB_GATV2_LOAD_LATEST=1` deploys the latest version at pipeline time.

See [gnn-training.md](gnn-training.md) for the training-pipeline details.

---

## 6. Synthetic Business Context

When SiteScout discovers a new geography with no reference market data, it generates a `SyntheticBusinessContext` via the LLM:

```python
class SyntheticBusinessContext(BaseModel):
    country: str
    district: str
    electricity_tariff_eur_mwh: float
    corporate_tax_rate_pct: float
    poultry_gate_fee_eur_ton: float
    pome_gate_fee_eur_ton: float
    subsidies_available: bool
    fit_rate_myr_kwh: float
    land_price_myr_acre: float
    carbon_credit_price_myr_tco2: float
    eur_myr_exchange_rate: float
    market_insights: str
```

The LLM uses web search tools to research gate fees, subsidies, tax rates, and energy tariffs for the target country / district. This enables financial projections for any geography without pre-loaded market assumptions.

---

## 7. MCP Server

`src/agentic_layer/mcp/server.py` exposes the WTB platform as Model Context Protocol tools (FastMCP, SSE + stdio). See [api/mcp-tools.md](../api/mcp-tools.md) for the tool catalogue.

Auth + rate-limit middleware on MCP routes (`src/api/app.py` L96).

---

## 8. Phase Index

| Phase | Topic | Sign-off |
|---|---|---|
| 00 | Characterization + replay harness | phase-00 |
| 01 | Schema 2.0.0 | phase-01 |
| 02 | Schema 2.0.1 (`rag_status`) | phase-02 |
| 03 | Schema 2.0.2 (provenance + dedup) | phase-03 |
| 04 | Schema 2.0.3 (sweep tiers) | phase-04 |
| 05 | TD-006 modularisation | phase-05 |
| 06 | Schema 2.1.0 (qualification warning + health) | phase-06 |
| 07 | Schema 2.1.1 (KG links + hints) | phase-07 |
| 08 | Active learning + ensemble consensus | phase-08 |
| 09 | Schema 2.1.2 (streaming sidecar) | phase-09 |
| 10 | Operational hardening | phase-10 |
| 11 | Schema 2.2.0 | phase-11 |
| 12 | Cost-aware routing + policy gate | phase-12 |
| 13 | Schema-version enforcement | phase-13 |
| 14 | Schema 3.0.0 | phase-14 |
| 15 | Entity resolution (Phase 15) | phase-15 |
| 16 | Feedstock seasonality | phase-16 |

---

## References

- [Agents Overview](../agents/overview.md)
- [Tribunal Ensemble](tribunal-ensemble.md)
- [Knowledge Graph](knowledge-graph.md)
- [Persistence Layer](persistence-layer.md)
- [Prompt Caching](prompt-caching.md)
- [Facility Verifier](facility-verifier.md)
- [GNN Training Pipeline](gnn-training.md)
- [Learning Loop (RLAIF)](../agents/learning-loop.md)
- [MCP Tools Reference](../api/mcp-tools.md)
- SiteScout Implementation Phases
- Research Roadmap
