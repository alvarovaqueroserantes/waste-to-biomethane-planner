# API & Provider Strategy

**Last Updated:** 2026-06-14
**Audience:** operators and engineers wiring or budgeting external APIs.
**Source files:** `.env.example`, `config/feature_flags.yaml`, `src/agentic_layer/maps_provider.py` (`brightdata_retired`), `src/agentic_layer/services/maps_provider_router.py` (`candidate_chain`), `src/agentic_layer/services/place_evidence.py`, `src/agentic_layer/claude_provider.py`, `src/runtime/circuit_breaker.py`, `scripts/preflight_check.py`.

> **TL;DR** — Claude is the primary LLM (7 task-scoped model roles). **Google Places (New) is the primary discovery provider**, and as of 2026-06-04 **BrightData is retired** (`WTB_BRIGHTDATA_ENABLED=0` by default — every BrightData provider reports `degraded`, dropping it from discovery, enrichment, and geocoding). The Google substitutes are **Google Place Details** for Top-N enrichment (reviews/photos/hours) and Google as the primary geocoder; **Overpass/OSM** is the free safety net and **Brave** is kept for web evidence (it works well). Everything else (OSRM, Sentinel-2, HuggingFace, Postgres/pgvector) is optional and flag- or key-gated.

---

## 1. Current external-API inventory

| Provider | Role | Config (env) | Required? | Status |
|---|---|---|---|---|
| **Anthropic Claude** | Primary LLM — discovery qualify, tribunal, narrative, VLM | `CLAUDE_API_KEY` + 7 roles `WTB_CLAUDE_{MODEL,REASONING,SUPERVISOR,DEBATE,VLM,NARRATIVE,UTILITY,FAST}_MODEL` | **Yes** (fail-closed) | Live |
| **OpenAI** | Opt-in LLM fallback | `OPENAI_API_KEY`, `WTB_LLM_FALLBACK_ENABLED` | No | Off by default |
| **Google Places (New)** | **Primary** POI discovery | `GOOGLE_PLACES_API_KEY` (preferred) or `GOOGLE_MAPS_API_KEY`, `WTB_GOOGLE_PLACES_TIMEOUT_SECONDS` | **Yes (BAU)** | Primary |
| **Google Place Details** | Top-N enrichment (reviews→Tier-1 evidence, photos, hours, rating) | `GOOGLE_PLACES_API_KEY`, `WTB_GOOGLE_PLACE_DETAILS_ENABLED` | No (opt-in) | Substitutes BrightData enrichment (P3) |
| **BrightData (Maps + Dataset + Enrichment)** | — | `WTB_BRIGHTDATA_ENABLED=1` to re-enable | No | **Retired (2026-06-04)** — degraded by default |
| **Brave Search** | Market/web evidence for candidates | `BRAVE_SEARCH_API_KEY`, `WTB_BRAVE_SEARCH_*` | No (recommended) | **Live — kept (works well); DDGS fallback** |
| **Overpass / OpenStreetMap** | Free road network + POI safety net | `WTB_OVERPASS_ENDPOINT` (+ fallback mirrors, retry/backoff) | Yes (zero-cost) | Live; 429 breaker |
| **OSRM** | Road distance/time for routing & elevation costing | embedded; `WTB_ROAD_NETWORK_REFRESH_DAYS` | No (cache fallback) | Live |
| **Sentinel-2** | Satellite footprint for visual facility verify | cassette/cache; `WTB_FACILITY_VERIFIER_FETCHER`, `WTB_FACILITY_VERIFIER_VISUAL=1` | No (opt-in) | Off by default |
| **HuggingFace Hub** | Embedding model download (RAG) | `HF_TOKEN`, `WTB_EMBEDDING_MODEL`, `WTB_ENABLE_RAG` | No (cached) | Live |
| **Universal resolvers** (Wikidata / OpenCorporates / GLEIF / ROR) | Cross-run entity identity | cascade in services; 7-day cache | No | Live (`WTB_USE_UNIVERSAL_IDS=1`) |
| **PostgreSQL + pgvector** | Persistent KG / vector / memory | `WTB_POSTGRES_DSN`, `WTB_PGVECTOR_DSN`, `WTB_KG_STORE=postgres`, `WTB_VECTOR_STORE=pgvector` | No (JSON/FAISS default) | Opt-in |
| **FAISS** | Local vector store (RAG default) | `WTB_VECTOR_STORE=faiss` | Default for RAG | Live |
| **Redis** | Distributed job bus (Academy) | `WTB_REDIS_URL`, `WTB_ACADEMY_BUS=redis` | No | Opt-in |

## 2. Discovery provider cascade

Selection lives in `maps_provider_router.py::candidate_chain`, driven by `WTB_SITESCOUT_MAPS_PROVIDER`. Default (`auto`) effective order (BrightData retired):

```
1. Google Places (New)     ← primary: structured, loud 4xx on failure, preflight-validated
2. Overpass / OSM          ← free safety net (always available)
   (BrightData Dataset/Maps are in the static ordering but report `degraded`
    while retired, so the availability gate filters them out.)
```

**Why BrightData is retired:** it failed *silently* (run `20260602T160535Z` returned zero records despite 590× HTTP 200, burning ~1.5h). Google returns actionable HTTP 4xx, so `scripts/preflight_check.py` can validate the key with a canary query before a sweep starts. **Enrichment** (phone/hours/rating + reviews) is now done by **Google Place Details** ([place_evidence.py](../../src/agentic_layer/services/place_evidence.py) turns review text into Tier-1 evidence). A single switch — `maps_provider.brightdata_retired()` reading `WTB_BRIGHTDATA_ENABLED` (default `0`) — removes BrightData from discovery, enrichment, and geocoding at once; set it to `1` to opt back in.

## 3. Google Cloud expansion roadmap (Console is BAU)

All enable on the **existing key** with a single Console toggle (enable API + set quota). Prioritized by ROI for this platform:

| Google API | Platform need it serves | Hook point | Effort | Status |
|---|---|---|---|---|
| **Place Details (reviews)** | reviews citing tonnage → Tier-1 evidence; phone/hours/rating backfill | `GooglePlaceDetailsProvider` + `_apply_google_place_details_enrichment` | Low | ✅ Shipped (P3, opt-in `WTB_GOOGLE_PLACE_DETAILS_ENABLED`) |
| **Geocoding API** | lat/lon ⇄ address canonicalization; **reverse-geocode land + per-region country for the autonomous swarm** | `services` geocode tier + `google_geocode.GoogleReverseGeocoder` | Low | ◑ P3 foundation (`formattedAddress` + `KGEntity.{formatted_address,place_id}`) **+ ✅ A4 reverse geocoder** (`WTB_SWARM_LAND_FILTER=google`); blocking-key dedup pending (P3b) |
| **Address Validation API** | canonical `formattedAddress` → KG `validated_address` (dedup blocking key, P3b) | `google_apis.GoogleAddressValidationProvider` → `GoogleGeoEnricher` | Low | ✅ Shipped + **wired** (swarm geo-enrich, `WTB_GOOGLE_ADDRESS_VALIDATION_ENABLED`) |
| **Elevation API** | real DEM metres → KG `elevation_m` (gradient costing input) | `google_apis.GoogleElevationProvider` → `GoogleGeoEnricher` | Medium | ✅ Shipped + **wired** (swarm geo-enrich, `WTB_GOOGLE_ELEVATION_ENABLED`) |
| **Air Quality API** | ambient AQI → KG `air_quality_aqi` (ESG / Environmental rule) | `google_apis.GoogleAirQualityProvider` → `GoogleGeoEnricher` | Low | ✅ Shipped + **wired** (swarm geo-enrich, `WTB_GOOGLE_AIR_QUALITY_ENABLED`) |
| **Solar API** | rooftop solar potential → KG `solar_yearly_kwh` (ESG optionality) | `google_apis.GoogleSolarProvider` → `GoogleGeoEnricher` | Low–Med | ✅ Shipped + **wired** (swarm geo-enrich, `WTB_GOOGLE_SOLAR_ENABLED`) |
| **Routes API** | real distance/time matrix for portfolio multi-site routing (replace/augment OSRM) | `google_apis.GoogleRoutesProvider` → `business_case/pipeline_router.py` | Medium | ✅ Provider shipped (M6, opt-in `WTB_GOOGLE_ROUTES_ENABLED`); portfolio wiring pending (point-to-point, not per-entity) |

Sequence: **Place Details ✅ + Geocoding ✅ (P3)** → **five provider classes ✅ (M6)** → **four per-coordinate APIs ✅ wired into the live loop** via `GoogleGeoEnricher` (the swarm geo-enrich pass persists `elevation_m` / `air_quality_aqi` / `solar_yearly_kwh` / `validated_address` onto each geocoded KG entity, budget-gated, `WTB_SWARM_GEO_ENRICH`). Routes stays provider-only until the portfolio router consumes it.

## 4. Quotas, rate-limits, caching, breakers

- **Circuit breakers:** the cognitive breaker (`src/runtime/circuit_breaker.py`) aborts before ALNS if any provider (Brave/BrightData/Overpass/Sentinel) exceeds `WTB_CIRCUIT_BREAKER_MAX_PROVIDER_FAILURE_RATE` (0.5) or RAG-defaults exceed the cap; per-role LLM breaker in `llm_circuit_breaker.py`. Escape hatch: `WTB_CIRCUIT_BREAKER_DISABLE=1` (flags outputs).
- **Rate limits / backoff:** Overpass 1 req/s + exponential backoff + mirror pool; BrightData polling backoff (5s→30s, ×1.5); Google Places timeout + 429→breaker; Brave timeout→DDGS fallback.
- **Caching:** content-addressed stage cache (`WTB_CACHE_POLICY=reuse|refresh|off`); Overpass graph + last-good mirror; OSMnx network; FAISS index; 7-day universal-ID cache.
- **Cost controls:** tier scheduler ramps discovery radii (25/50/75/100 km); `WTB_SITESCOUT_LLM_SCORE_LIMIT`, `WTB_SITESCOUT_MAX_CANDIDATES`, `WTB_QUOTA_STRATEGY`.

**Known gaps** (as recorded in the 2026-06-16 production-readiness record, docs-vault): `WTB_LLM_MAX_TOKENS` was unwired (D-029 — addressed); no per-call LLM token/cost telemetry (D-021); MCP rate limit is in-process and unbounded (D-008).

## 5. Recommendations

1. Keep Google Places primary; keep the preflight canary mandatory before sweeps.
2. Enable **Geocoding + Routes + Elevation** in the Console and wire them behind the existing provider/factory pattern (use the shared `HttpClientFactory`).
3. Add LLM token/cost telemetry (D-021) so provider spend is observable before scaling.
4. Treat OpenAI fallback as deliberate, not default; keep `WTB_LLM_FALLBACK_ENABLED=0` unless an incident warrants it.

## 6. Cost optimization (swarm runs)

The 6-hour SE-Asia run cost ~$40 Claude (Sonnet $26 + Haiku $14, **0% cached**), €299.77 gross Google, 14,432 Brave calls. Six levers recover ~40–55% with **no functionality loss**; all are env-gated and default-off globally, and turned on in the swarm profiles (`config/swarm_profiles/se_asia*.yaml`).

| # | Lever | Flag (default) | Mechanism | Source |
|---|---|---|---|---|
| 1 | Reuse regional market intel | `WTB_SITESCOUT_MARKET_INTEL_CACHE` (`1`) | Cross-process disk cache keyed by (locality, country) — the per-feedstock pipeline subprocesses of one region share a single Sonnet extraction (≈6× fewer market-intel passes) | `site_scout_agent.py::_fetch_regional_industry_profile` |
| 2 | Drop the 75/100 km tiers | `WTB_SITESCOUT_TIER_SCHEDULE_KM` (`""`→25,50,75) | Profiles set `25,50` → ~⅓ fewer Google Places calls | `services/sweep_tier_controller.py::resolve_tier_schedule` |
| 3 | Prompt caching | `WTB_ANTHROPIC_PROMPT_CACHE_BETA` (`0`) | Anthropic ephemeral cache (`cache_read>0`); machinery already present | `claude_provider.py` |
| 4 | Brave Top-N + dedupe | `WTB_SITESCOUT_WEB_EVIDENCE_TOP_N` (`0`=all), `WTB_SITESCOUT_WEB_EVIDENCE_CACHE` (`1`) | Paid web evidence only for the Top-N priority candidates (tail uses the regional baseline); short-TTL in-process query cache dedupes identical queries | `site_scout_agent.py::_fetch_all_candidates_web_evidence`, `services/web_evidence_collector.py` |
| 5 | Reasoning-model knob | `WTB_SITESCOUT_REASONING_MODEL` (`""`) | Override the market-intel reasoning model (set a Haiku id to push savings further); Lever 1 already cuts its frequency ~6× | `services/sitescout_llm_clients.py::build_reasoning_llm` |
| 6 | DeepSeek provider switch | `WTB_SITESCOUT_LLM_PROVIDER` (`claude`) | Route discovery LLM tiers to DeepSeek; a missing `DEEPSEEK_API_KEY` degrades gracefully back to Claude. Google/Brave unaffected | `services/sitescout_llm_clients.py` |

**Concurrency safety (companion fixes):** `RegionSampler` now serialises the visited-set read-modify-persist cycle and `BudgetGovernor.try_spend` is an atomic check-and-record, so `WTB_SWARM_REGION_CONCURRENCY`/`WTB_SWARM_DESK_CONCURRENCY` > 1 can't double-hand a region or overrun the daily ceiling. `SwarmConfig.from_env` now **errors at startup** if `WTB_SWARM_COUNTRY_ALLOWLIST` is set without `WTB_SWARM_LAND_FILTER=google` (otherwise the allowlist silently no-ops and the whole continent is walked).

## See Also

- [docs/operations/environment-variables.md](environment-variables.md) — full env reference.
- docs/reports/production-readiness.md — readiness + API-related risks.
- [docs/technical/facility-verifier.md](../technical/facility-verifier.md), [docs/technical/spatial-intelligence-workflow.md](../technical/spatial-intelligence-workflow.md).
