# Platform Workflow — End to End

**Last Updated:** 2026-06-04
**Audience:** anyone who wants the whole picture — what the platform does, how the pieces connect, and how it is actually operated.
**Source files:** [`src/workflow.py`](../../src/workflow.py), [`src/pipeline_orchestrator.py`](../../src/pipeline_orchestrator.py), [`src/agentic_layer/site_scout_agent.py`](../../src/agentic_layer/site_scout_agent.py), [`src/agentic_layer/graph/workflow.py`](../../src/agentic_layer/graph/workflow.py), [`src/runtime/swarm/`](../../src/runtime/swarm/), [`src/api/service.py`](../../src/api/service.py).

> **TL;DR** — The platform turns a *place on a map* into an *investment-grade siting decision* for a waste-to-biomethane plant. It does this in three phases (Discover → Pipeline → Tribunal), accumulates everything it learns into a cross-run Knowledge Graph, and can be driven two ways: **(A) an operator runs one site/region on demand**, or **(B) the Autonomous Feedstock Swarm runs it 24/7, one agent per feedstock**. Discovery is **Google Places**; enrichment is **Google Place Details**; web evidence is **Brave**; **Overpass** is the free safety net; **Claude** is the brain. (BrightData is retired.)

---

## 1. What the platform is for

A developer wants to build an anaerobic-digestion plant that converts organic waste (palm-oil mill effluent, chicken manure, food waste, …) into biomethane. The hard question is **where** to build it: close enough to enough feedstock, with the right logistics, economics, and social/regulatory licence. This platform answers that question with evidence, adversarial debate, and a financial model — and shows its work.

## 2. The three phases (one run)

Every analysis — whether an operator clicks "run" or the swarm schedules it — flows through one orchestrator, `SpatialIntelligenceWorkflow` ([src/workflow.py](../../src/workflow.py)):

```
            ┌─────────────────────────────────────────────────────────────┐
            │ PHASE 0 — DISCOVERY  (SiteScoutAgent)                         │
            │   find candidate feedstock sites around an anchor             │
            │   • Google Places (primary)  → Overpass (free safety net)     │
            │   • Brave web evidence per candidate                          │
            │   • LLM qualification (Claude Haiku) + per-feedstock          │
            │     SPECIALIST tonnage estimate (tiered, cited)               │
            │   • [opt-in] Google Place Details: reviews → Tier-1 evidence  │
            │   • seeds from + writes to the cross-run Knowledge Graph      │
            └───────────────┬─────────────────────────────────────────────┘
                            ▼
            ┌─────────────────────────────────────────────────────────────┐
            │ APPROVAL GATE  (auto / manifest / interactive / API)          │
            │   which discovered candidates are promoted into the pipeline  │
            └───────────────┬─────────────────────────────────────────────┘
                            ▼
            ┌─────────────────────────────────────────────────────────────┐
            │ PHASE 1 — PIPELINE  (SpatialIntelligencePipeline)             │
            │   1.1 Topology (OSMnx/Overpass road graph, elevation, OSRM)   │
            │   1.2 TDA (persistent homology of the feedstock field)        │
            │   1.3 GATv2 neural scoring (base / temporal / heterogeneous)  │
            │   1.4 ALNS site optimisation (stochastic risk engine)         │
            │   1.5 Business case / DCF (NPV, IRR, payback)                 │
            │   1.6 Monte Carlo sensitivity (optional)                      │
            └───────────────┬─────────────────────────────────────────────┘
                            ▼
            ┌─────────────────────────────────────────────────────────────┐
            │ COGNITIVE CIRCUIT BREAKER                                      │
            │   5 checks (provider failure rate, RAG defaults, …) — abort   │
            │   before the expensive tribunal if the evidence is too thin   │
            └───────────────┬─────────────────────────────────────────────┘
                            ▼
            ┌─────────────────────────────────────────────────────────────┐
            │ PHASE 2 — TRIBUNAL  (LangGraph V6 Cognitive Board, opt-in)    │
            │   specialists (logistics, chemistry, regulatory, environ-     │
            │   mental, community, contract) → adversarial CFO vs Risk      │
            │   debate → constitutional critic → N-run ensemble consensus   │
            │   → narrative investment memo + verdict (PROCEED/CONDITIONAL/  │
            │   HALT)                                                       │
            └───────────────┬─────────────────────────────────────────────┘
                            ▼
              data/scenarios/<city>/runs/<ref>/  (artifacts + workflow.jsonl)
              + verdict labels → GATv2 retrain ; + entities/edges → KG
```

**What comes out:** a run directory with the scored sites, the DCF, the tribunal verdict + narrative memo, and structured `workflow.jsonl` telemetry. Signed verdicts also emit GATv2 training labels (the model learns), and discovered entities accrue to the Knowledge Graph (the next run starts smarter).

## 3. The Knowledge Graph is the memory

Every run **seeds from** and **writes back to** a persistent cross-run KG ([kg_store.py](../../src/agentic_layer/services/kg_store.py); `WTB_H2_KG_SEED_ON_LOAD` / `WTB_H2_KG_PERSIST`, both on by default). Entities get a deterministic UUID5 id, so the same company resolves to the same node across runs; edges capture competition / supply / logistics relationships. This is what makes the platform get better the more it runs — and it's the substrate the swarm grows.

## 4. The providers (after the 2026-06-04 substitution)

| Job | Provider | Notes |
|---|---|---|
| Discovery (find sites) | **Google Places (New)** → **Overpass/OSM** | Google primary; Overpass free safety net. BrightData **retired** (`WTB_BRIGHTDATA_ENABLED=0`). |
| Enrichment (Top-N detail) | **Google Place Details** (opt-in) | reviews/photos/hours; a review citing tonnage becomes Tier-1 evidence. |
| Web evidence | **Brave Search** | kept — works well; DDGS fallback. |
| Geocoding | **Google** (primary) → Overpass | captures `formattedAddress` for KG dedup. |
| Reasoning / debate / narrative / vision | **Anthropic Claude** | 7 task-scoped model roles. |
| Routing / elevation | OSRM / Open-Topo (Google Routes/Elevation planned) | |

See [api-strategy.md](../operations/api-strategy.md) for the full inventory + the Google Cloud roadmap.

## 5. How it is used in reality — two modes

### Mode A — Operator-driven (one site or region, on demand)

The day-to-day product. An operator uses the Next.js cockpit (or the CLI):

1. **Pick a target** — drop an anchor (lat/lon) + radius in the Decision Room, or pass `--anchor-site` to `python -m src.pipeline_orchestrator`.
2. **Discover** — SiteScout finds + qualifies candidates; the operator reviews them at the Approval Gate and promotes the good ones.
3. **Run the pipeline** — topology → GNN → ALNS → DCF produce ranked sites with economics.
4. **Convene the tribunal** (optional) — the Cognitive Board debates the top site and issues a verdict + investment memo.
5. **Read the decision** — the cockpit shows the map, the scores, the DCF, the debate, and the memo. Export the deliverable.

This is the path behind the FastAPI control plane (`src/api/service.py`) and the cockpit on port 3077; jobs can run inline or via the Academy worker.

### Mode B — Autonomous Feedstock Swarm (24/7, one agent per feedstock)

The same engine, driven by a scheduler instead of a human ([autonomous-feedstock-swarm.md](autonomous-feedstock-swarm.md)). A **conductor** loops over `(feedstock × region)` territory; each **desk** is an agent that owns one feedstock vertical (poultry = chicken manure, food_waste, pome, …). On each cycle a desk:

1. **Seeds from the KG** — reads what prior runs already found for its feedstock + country.
2. **Plans** — expands its discovery keywords for the territory; estimates cost.
3. **Checks budget** — a hard per-day ceiling fences spend.
4. **Acts** — in **shadow mode** it stops here (plans only, zero spend); in **live mode** within budget it enqueues a **real Phase-0→Phase-2 run** (scoped to its one feedstock) on the Academy job bus. The existing worker runs it, the KG grows, and the next cycle is smarter.

Crucially, the swarm is a **scheduler on top of the real engine**, not a parallel copy — a live desk produces exactly the same artifacts as an operator run. It is **OFF and shadow-by-default**; nothing runs or spends until an operator sets `WTB_SWARM_ENABLED=1`, `WTB_SWARM_MODE=live`, and a budget. Run one cycle with `python -m src.runtime.swarm`.

```
Cloud Scheduler / cron ─► SwarmConductor ─► FeedstockDesk(poultry) ─┐
                                          ─► FeedstockDesk(food_waste)─┤ enqueue real
                                          ─► …                         ┘ pipeline jobs
                                                                         │
                              Academy JobBus ─► worker ─► SpatialIntelligenceWorkflow (§2)
                                                                         │
                                              cross-run Knowledge Graph ◄┘  (grows every cycle)
```

## 6. How the learning loop closes

1. A run discovers + scores sites → writes entities/edges to the **KG**.
2. The tribunal signs a verdict → emits **GATv2 training labels** (NDJSON).
3. An operator corrects a tonnage/verdict → **reflexion writeback** updates `_overrides/<ISO2>.yaml` + the KG + `lessons_learned.jsonl`.
4. A weekly cron retrains GATv2 on accumulated labels; country `_overrides` apply automatically on the next run.
5. The swarm's next cycle seeds from the richer KG → better discovery → repeat.

## 7. Where each piece lives

| Concern | Entry point |
|---|---|
| Unified run | `python -m src.pipeline_orchestrator` → `SpatialIntelligenceWorkflow` |
| Discovery | `SiteScoutAgent.build_maps_candidate_registry` |
| Providers | `src/agentic_layer/maps_provider.py` + `services/maps_provider_router.py` |
| Enrichment evidence | `src/agentic_layer/services/place_evidence.py` |
| Tribunal | `src/agentic_layer/graph/workflow.py` |
| Knowledge Graph | `src/agentic_layer/services/kg_store.py` |
| Autonomous swarm | `src/runtime/swarm/` (`python -m src.runtime.swarm`) |
| API / cockpit | `src/api/service.py` (FastAPI :8000) · `frontend/` (Next.js :3077) |

## See Also

- [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md) — the orchestrator in depth.
- [Autonomous Feedstock Swarm](autonomous-feedstock-swarm.md) — Mode B in depth.
- [Agentic Intelligence](agentic-intelligence.md) — the tribunal + specialists.
- [Knowledge Graph](knowledge-graph.md) — cross-run accumulation.
- [API & Provider Strategy](../operations/api-strategy.md) — providers + Google roadmap.
- [Capabilities](capabilities.md) — the full feature matrix.
