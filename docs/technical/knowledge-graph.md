# Cross-Run Knowledge Graph

**Last Updated:** 2026-06-17 (Graph tab clusters/hulls/expand + read-API ego mode + region/locality fields)
**Roadmap:** Roadmap 4.2 — signed off in phase-09-schema-2.1.2.md, phase-15-entity-resolution.md. Extended 2026-05-26 with Universal IDs (S2), schema migrations, and `entity_capacity_kg`; extended 2026-06 with the **Neo4j backend (B0)** + **swarm cross-run writeback (M1)**.
**Source files:** [src/agentic_layer/schemas/knowledge_graph.py](../../src/agentic_layer/schemas/knowledge_graph.py), [src/agentic_layer/services/kg_store.py](../../src/agentic_layer/services/kg_store.py), [src/agentic_layer/services/kg_store_postgres.py](../../src/agentic_layer/services/kg_store_postgres.py), [src/agentic_layer/services/kg_store_neo4j.py](../../src/agentic_layer/services/kg_store_neo4j.py) 🆕, [src/agentic_layer/services/kg_candidate_writeback.py](../../src/agentic_layer/services/kg_candidate_writeback.py) 🆕, [src/agentic_layer/services/entity_resolver.py](../../src/agentic_layer/services/entity_resolver.py), [src/agentic_layer/services/universal_entity_resolver.py](../../src/agentic_layer/services/universal_entity_resolver.py), [src/agentic_layer/services/entity_capacity_kg.py](../../src/agentic_layer/services/entity_capacity_kg.py), [src/agentic_layer/services/schema_migrations.py](../../src/agentic_layer/services/schema_migrations.py), [src/agentic_layer/services/isic_resolver.py](../../src/agentic_layer/services/isic_resolver.py), [src/agentic_layer/services/graphrag_extractor.py](../../src/agentic_layer/services/graphrag_extractor.py), [scripts/kg_visualize.py](../../scripts/kg_visualize.py), [scripts/migrate_kg_to_neo4j.py](../../scripts/migrate_kg_to_neo4j.py).

## 2026-06 additions — Neo4j backend + swarm writeback

- **Neo4j backend (B0)** — `WTB_KG_STORE=neo4j` selects `Neo4jKGStore` (`kg_store_neo4j.py`), now the **production graph backbone for the Autonomous Feedstock Swarm**. Credentials: `NEO4J_URI` / `NEO4J_USERNAME` / `NEO4J_PASSWORD` (AuraDB uses `neo4j+s://`). Schema: `(:Entity {entity_id UNIQUE, …all KGEntity fields…, location POINT, name_prefix blocking index})` and `(:Entity)-[:<PREDICATE> {edge_id, confidence, evidence_run_refs, last_observed_at}]->(:Entity)`. Same UUID5 MERGE semantics as JSON/Postgres; falls back to JSON when Neo4j is unreachable (offline default stays green). Migrate with `python scripts/migrate_kg_to_neo4j.py [--apply]` (`make kg-neo4j-import`).
- **Cross-run candidate writeback (M1)** — `kg_candidate_writeback.py` upserts approved candidates into the persistent KG after the Approval Gate (`WTB_KG_CROSS_RUN_WRITEBACK`, default off; on for swarm profiles). Re-discovering a facility MERGEs onto the existing node by deterministic UUID5 — the KG grows by *distinct* facilities, not by run count. Optional reverse-geocode (`WTB_KG_REVERSE_GEOCODE`) fills locality/region/address from lat/lon. Fire-and-forget: failures are logged, never break the run.
- **New KGEntity fields** — cockpit/report assessment (`estimated_t_per_month`, `tonnage_citation`, `assessment_summary`, `waste_relevance_score`, `confidence_score`, `website`, `phone`, `evidence_url`, `rating`, `reviews_count`); Phase-3 geocoding canonicalisation (`formatted_address`, `place_id`, `volume_tpd_known`); M6 Google geo-context (`elevation_m`, `air_quality_aqi`, `solar_yearly_kwh`, `validated_address`).
- **KG quality scripts** — `dedup_kg.py` (collapse same-name co-located rows), `complete_and_clean_kg.py` (backfill thin cockpit candidates + prune sub-threshold noise), `requalify_kg_candidates.py` (re-assess without re-discovery), `apply_specialists_post_load.py` (H1/H2/H3 post-load stack).
- **Storage backend factory** — `WTB_KG_STORE` ∈ `json` (default) | `postgres` | `neo4j`; all three honour the same merge contract. See [Postgres Everywhere](../operations/postgres-everywhere.md) and [Swarm Runbook](../operations/swarm-runbook.md).

## 2026-05-26 additions

- **Universal entity IDs (S2)** — every KG entity now carries an optional `UniversalIdSet { qid, lei, opencorporates_id, ror_id }` produced by the cascade in [universal_entity_resolver.py](../../src/agentic_layer/services/universal_entity_resolver.py). See [Multilingual Processing §Universal IDs](multilingual-processing.md#universal-ids-s2--works-with-s3-normalisation).
- **`entity_capacity_kg.py`** — sibling SQLite store dedicated to per-entity capacity rows (FFB t/hr, daily manure, etc.). Specialists upsert here at tier `web_evidence_cited`; the Active Learning Queue lives in a sibling table inside the same file.
- **Schema migrations (S2)** — `services/schema_migrations.py` provides idempotent SQLite migrations with pre-migration snapshots (`<db>.pre-v<N>.sqlite3`) and transactional `BEGIN…COMMIT` wrappers. Versions tracked in `_kg_schema_version` table.
- **ISIC codes** — every entity now carries an optional `isic_code` (Rev. 4) resolved via [isic_resolver.py](../../src/agentic_layer/services/isic_resolver.py). The S4 bootstrap agent uses ISIC to look up sub-trees per category when drafting a new country pack.
- **Cross-country clustering** — operators that appear in multiple countries (Peer E, Peer F, Peer G, Peer H, Peer C) collapse onto one Wikidata Q-number across runs. The operator-dossier builder (H3.C) uses this for cross-country aggregation.

## What the KG models

The cross-run KG represents the *supply chain world that SiteScout has discovered so far*. Nodes are real-world entities; edges are observed relationships. Both accumulate evidence across runs.

**Node types**

- `company` — a legal entity (e.g. "Peer C Plantation Berhad")
- `facility` — a physical site (e.g. "Example Site POME mill")
- `region` — an administrative or geographic area
- `feedstock_type` — an abstract category (POME, poultry, food_waste)
- `technology` — a process or system

**Edge predicates (sample)**

- `sources_feedstock` (facility → feedstock_type)
- `operates_in` (company → region)
- `operates` (company → facility)
- `co_locates_with` (facility ↔ facility)
- `supplies` (facility → company)

The full predicate dictionary lives in [schemas/provenance.py](../../src/agentic_layer/schemas/provenance.py) (`GRAPHRAG_PREDICATES`).

## Deterministic entity identity

Every entity has a stable, deterministic ID:

```python
entity_id = uuid5(
    namespace=KG_NAMESPACE,
    name=f"{country_iso2.upper()}::{normalize_canonical_name(canonical_name)}"
)
```

`normalize_canonical_name` strips legal suffixes (Berhad, Ltd, Ltd, Inc, LLC, …), lowercases, and collapses whitespace. So `"Peer C Plantation Berhad"`, `"Peer C Plantation"`, and `"PEER C PLANTATION  Berhad"` all collapse to the same `entity_id` — **without a central registry**.

Edges follow the same pattern:

```python
edge_id = uuid5(KG_NAMESPACE, f"{subject_id}::{predicate}::{object_id}")
```

This guarantees idempotency: re-observing the same `(subject, predicate, object)` triple just bumps `last_observed_at` and appends to `evidence_run_refs`.

## Five-level entity resolution

When SiteScout encounters a candidate, the [entity_resolver](../../src/agentic_layer/services/entity_resolver.py) walks five levels in order:

| Level | Mechanism | Notes |
|---|---|---|
| 0 — Override | Operator mapping via `POST /api/v1/site_scout/entity-override` | Highest priority; survives all algorithms |
| 1 — Deterministic | UUID5 match on `(country_iso2, normalised_name)` | O(1); catches exact and near-exact names |
| 2 — Embedding cosine | sentence-transformer similarity ≥ 0.85 within the same `(country, feedstock_category)` block | First-two-token prefix prefilter to cut search space |
| 3 — LLM disambiguation | Haiku-class LLM resolves remaining ambiguity | Bounded by `WTB_SITESCOUT_LLM_SCORE_LIMIT` |
| 4 — Fresh | New entity created with the supplied `(country, canonical_name)` | Default outcome for new discoveries |

Each resolution level emits a telemetry event so operators can see *why* a candidate was merged with an existing entity (or kept fresh). The audit trail lives in the entity's `aliases` and `source_ids` fields.

## Operator override surface

Operators correct mismatches via three endpoints:

- `POST /api/v1/site_scout/entity-override` — upsert a mapping `(country_iso2, raw_name) → canonical_entity_id`.
- `GET /api/v1/site_scout/entity-overrides` — list current overrides.
- `DELETE /api/v1/site_scout/entity-override` — remove a mapping.

Overrides take effect on the next SiteScout sweep.

## Phase 17.13-B operator-grade metadata

Beyond `canonical_name` / `country_iso2`, every entity carries operator-grade metadata:

```text
industry_code        e.g. "01262"  — NACE / NAICS
industry_label       e.g. "Palm oil milling"
latitude, longitude
address_line, locality, region
volume_tpd_known     tons per day (when verified)
source_ids           list of evidence source identifiers
```

This makes the KG directly consumable for downstream portfolio + market-research workflows without re-joining external data.

## Provenance

Every entity tracks `first_seen_run_ref` and `last_seen_run_ref`. Every edge tracks an `evidence_run_refs` array. Re-observing an edge in a new run appends to that array and bumps `last_observed_at`. So:

- "How confident are we in this supply-chain link?" → count `evidence_run_refs`.
- "When did we last see this entity?" → `last_seen_run_ref`.
- "What runs contributed to this part of the graph?" → join `evidence_run_refs` across edges.

## Storage backends

Three interchangeable backends behind the `KGStoreInterface` Protocol
(`kg_store.py`), selected by `WTB_KG_STORE` via `get_default_kg_store()` (see
[technical/persistence-layer.md](persistence-layer.md)). Each falls back to JSON
when its credentials are absent, so the offline default path always works:

- `KGStore` (JSON file at `cache/kg_store/v1.json`) — default; PoC / single-analyst.
- `PostgresKGStore` (multi-tenant) — opt-in via `WTB_KG_STORE=postgres` (+ `WTB_POSTGRES_DSN`).
- `Neo4jKGStore` (native graph DB) — opt-in via `WTB_KG_STORE=neo4j` (+ `NEO4J_URI`/`NEO4J_USERNAME`/`NEO4J_PASSWORD`). The recommended backbone for the autonomous swarm: `MERGE` gives lock-per-node concurrent writes for the parallel Region Planners, first-class relationship queries for cross-run hints, and a native visual surface (Neo4j Browser/Bloom). Managed cloud = Neo4j AuraDB (`neo4j+s://…` URI; TLS in the scheme). Entities map to `(:Entity {entity_id UNIQUE, …})` nodes; the four `GRAPHRAG_PREDICATES` become typed relationships carrying `{edge_id, confidence, evidence_run_refs}`. Source: [src/agentic_layer/services/kg_store_neo4j.py](../../src/agentic_layer/services/kg_store_neo4j.py).

Migrate the JSON KG into Neo4j with `python scripts/migrate_kg_to_neo4j.py --apply`
(dry-run by default; idempotent `MERGE`; `make kg-neo4j-import [APPLY=1]`).

Tenancy keys (`WTB_TENANT_ID`, `WTB_WORKSPACE_ID`, `WTB_PROJECT_ID`) scope every Postgres row.

## KG Read API (cockpit Graph tab)

`src/api/kg_service.py` exposes two read-only FastAPI endpoints that turn the persistent KG into the payloads the cockpit Graph tab consumes. Both are safe on an empty KG (return empty collections). Authentication: `RBAC_ANALYST`.

**`GET /api/v1/kg/graph`** — returns `{nodes, links, total, truncated}`:

- `nodes` — one entry per entity: `id`, `label`, `feedstock`, `country`, `region`, `locality`, `entityType`, `degree`, `lat/lon`, `relevance`, `confidence`, `industryLabel`, `volumeTpd`, `firstSeenRun`, `lastSeenRun`. (`region`/`locality` let the cockpit cluster + draw hull territories by region.)
- `links` — one entry per edge in the filtered + capped set: `source`, `target`, `predicate`, `confidence`, `evidenceRunRefs`.
- `total` — `{nodes, edges, matchedNodes}` where `nodes`/`edges` are the full store counts and `matchedNodes` is the pre-cap filter count.
- `truncated` — true when the filter matched more nodes than `limit`; nodes are ranked by degree before truncation so the most-connected survive.

Server-side filters: `country`, `feedstock`, `predicates` (comma-separated), `min_confidence`, `since_run`, `limit` (default 1500, max 20000).

**Ego / expand mode** — `focus=<entity_id>&depth=N` (`depth` 1–3, default 1) switches `kg_graph` to neighbourhood mode: it returns the focus node + every node within `depth` hops + their interconnecting edges, **unfiltered and uncapped** (the other knobs are ignored), with `focus` echoed in the response. An unknown id resolves to empty nodes. This powers the Graph tab's click-to-expand (`fetchKgNeighbors`), so an expanded node always has its neighbours present even under the global degree cap.

**`GET /api/v1/kg/stats`** — returns `{entityCount, edgeCount, byFeedstock, byCountry, byPredicate, byEntityType, growth}`:

- `byFeedstock`, `byCountry`, `byPredicate`, `byEntityType` — descending-sorted count maps.
- `growth` — `[{runRef, cumulativeNodes}]` sorted ascending by `first_seen_run_ref`; drives the Graph tab's SVG sparkline.

**`all_edges()` on `KGStoreInterface`** — a new method added to all three backends (JSON, Postgres, Neo4j) and used by the service layer to collect every edge in a single call. The `kg_service._collect_edges` helper falls back to walking `all_entities()` + `get_edges_for_entity()` for any backend that predates it, de-duplicating by `edge_id`.

**`kg_search(query, country, feedstock, limit)`** — not a FastAPI route; a helper called internally by `AssistantTools.kg_search` when the Platform Assistant needs to look up entities. Returns compact rows ranked by degree then waste-relevance.

The BFF routes `app/api/kg-graph` and `app/api/kg-stats` proxy these endpoints for the cockpit.

## Cockpit Graph tab visualisation

`frontend/src/components/swarm/SwarmGraphPanel.tsx` renders the live force-directed view of the KG in the `/swarm` Graph tab using `react-force-graph-2d` (WebGL canvas, `ssr: false`). See [Frontend — Swarm Surface](frontend.md#swarm-surface-swarm) for the full interaction model.

The node shape `{nodes, links}` returned by `/api/v1/kg/graph` is identical to the format produced by `scripts/kg_visualize.py`, so both surfaces read the same proven layout.

## Visualisation (offline script)

`scripts/kg_visualize.py` renders the persistent KG to interactive HTML + static SVG.

```bash
python scripts/kg_visualize.py \
  --kg cache/kg_store/v1.json \
  --country MY \
  --feedstock pome \
  --min-degree 2 \
  --html cache/kg_store/kg_visualization.html \
  --svg cache/kg_store/kg_visualization.svg
```

Options:

- `--country MY|SG|ID|TH|VN|PH|IN|ES|...` — filter by ISO-2 country code
- `--feedstock pome|poultry|food_waste` — filter by category
- `--min-degree N` — include only nodes with at least N edges (declutter view)
- `--stats-only` — print stats, skip rendering
- `--quiet` — suppress per-entity summary table

Predefined colour palettes for countries and predicates make scans across regions visually distinct.

## Pipeline integration

SiteScout:

1. Discovers candidates per provider.
2. Runs the entity resolver against the KG.
3. Annotates each candidate with `kg_links` (matched entities + relation).
4. Emits `kg_hints` on the discovery plan (e.g. "We've previously seen 3 palm mills around this anchor").
5. After tribunal sign-off, persists new entities + edges back to the KG.

This makes the KG a true *cross-run* state — the second run benefits from the first run's discoveries without re-scraping.

## GraphRAG triplet extraction

[graphrag_extractor.py](../../src/agentic_layer/services/graphrag_extractor.py) drives a dedicated triplet-extraction LLM (`WTB_SITESCOUT_GRAPHRAG_MODEL`, default `claude-haiku-4-5-20251001`; fallback `WTB_SITESCOUT_GRAPHRAG_FALLBACK_MODEL`, default `gpt-4.1-nano`). It reads rich candidate context (web evidence, RAG hits, structured POI data) and emits `(subject, predicate, object, confidence)` triplets that are deduplicated and merged into the KG via `derive_edge_id`.

## Tests

- [tests/test_kg_store.py](../../tests/test_kg_store.py) — JSON store CRUD.
- [tests/test_kg_cross_run.py](../../tests/test_kg_cross_run.py) — cross-run accumulation, deterministic UUID5, blocking.
- [tests/test_entity_resolver.py](../../tests/test_entity_resolver.py) — five-level resolution.
- [tests/test_phase_17_13_kg_enrichment.py](../../tests/test_phase_17_13_kg_enrichment.py) — Phase 17.13-B operator-grade metadata.
- [tests/test_rlaif_to_kg.py](../../tests/test_rlaif_to_kg.py) — RLAIF labels propagating into KG nodes.

## See Also

- [Persistence Layer](persistence-layer.md) — DDL, multi-tenant scope, migration
- [Agentic Intelligence](agentic-intelligence.md) — GraphRAG triplet extractor in the agent fabric
- SiteScout Implementation Phases — Phase 7, Phase 15
- Research Roadmap — Item 4.2
