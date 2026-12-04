# Autonomous Feedstock Swarm

**Last Updated:** 2026-06-14
**Status:** Experimental — **OFF / shadow by default**. Phase 1 (conductor + poultry desk, shadow) and Phase 2 (live discovery via the Academy bus, budget-gated) shipped on `experimental/autonomous-feedstock-swarm`; the cockpit run launcher (§7) + cost levers (§8) followed.
**Audience:** engineers and operators evaluating 24/7 self-supervised discovery.
**Source files:** [`src/runtime/swarm/`](../../src/runtime/swarm/) — `conductor.py`, `feedstock_desk.py`, `discovery.py`, `budget.py`, `config.py`, `region_sampler.py`, `schemas.py`, `__main__.py`. Launcher: [`src/api/swarm_service.py`](../../src/api/swarm_service.py). Seam: [`src/api/service.py`](../../src/api/service.py) `_quota_env_from_overrides`. Tests: [`tests/test_swarm_conductor.py`](../../tests/test_swarm_conductor.py), [`tests/test_swarm_cost_levers.py`](../../tests/test_swarm_cost_levers.py), [`tests/test_swarm_launch_api.py`](../../tests/test_swarm_launch_api.py).

> **TL;DR** — The platform already had every building block for autonomous operation (per-feedstock specialists, a cross-run KG, the Academy job bus + worker, the RLAIF writeback loop, the cron-shaped training scheduler). What it lacked was a **conductor**: something that loops over `(feedstock × region)` territory and runs a *desk* per cell on a cadence. This subsystem adds that conductor plus the desk abstraction. Phase 1 is **shadow-only**: the loop runs end-to-end, reads KG priors, and plans discovery, but spends nothing and submits no jobs until an operator opts into live mode with a budget ceiling.

---

## 1. Concept

A **desk** is one autonomous agent that owns exactly one feedstock vertical — what the product owner described as "an AI agent that focuses only on chicken manure" (`poultry`), another only on `food_waste`, and so on. The **conductor** schedules desks across territory and aggregates what they find.

```
            ┌──────────────────────────────────────────┐
            │  SwarmConductor   (conductor.py)           │
            │  • watchlist: (feedstock × region) cells   │
            │  • runs one desk per cell, priority-first  │
            │  • BudgetGovernor: hard per-day spend cap  │
            │  • swarm.jsonl telemetry sidecar           │
            └───────────────┬────────────────────────────┘
                            │ one FeedstockDesk per feedstock
     ┌──────────────┬───────┴───────┬──────────────┬──────────────┐
     ▼              ▼               ▼              ▼              ▼
 ┌─────────┐  ┌───────────┐  ┌─────────┐   ┌────────────┐ ┌──────────┐
 │ POULTRY │  │ FOOD_WASTE│  │  POME   │…  │ MUNICIPAL  │ │ HORECA   │   FeedstockDesk
 │ (chicken│  │           │  │ (palm)  │   │ ORGANIC    │ │ BASIN    │   (feedstock_desk.py)
 │ manure) │  │           │  │         │   │            │ │          │
 └────┬────┘  └─────┬─────┘  └────┬────┘   └─────┬──────┘ └────┬─────┘
      │  per-cycle: seed-back → plan → gate → (act)            │
      ▼                                                        ▼
 ┌──────────────────────────────────────────────────────────────────┐
 │ Cross-run KGStore — desks READ priors (get_hints_for_geography);   │
 │ live mode will WRITE discovered entities/edges back (later phase). │
 └──────────────────────────────────────────────────────────────────┘
```

## 2. The desk cycle

Each `FeedstockDesk.run_cycle(cell)` runs four steps (see [`feedstock_desk.py`](../../src/runtime/swarm/feedstock_desk.py)):

1. **Seed-back** — reads cross-run KG hints for `(country × feedstock)` via `KGStore.get_hints_for_geography`, so the desk knows which entities prior runs already found. Read-only; a KG failure degrades to zero priors, never halts the desk.
2. **Plan** — expands the desk's discovery keywords from the canonical [`config/discovery_keywords/<feedstock>.yaml`](../../config/discovery_keywords/) corpus across the cell's languages (via `keyword_corpus.get_queries`), de-duplicates, caps at `WTB_SWARM_MAX_QUERIES`, and estimates cost in `CostAwareRouter` units.
3. **Gate** — asks the `BudgetGovernor` whether the plan's estimated spend fits under the day's ceiling.
4. **Act** — the resulting `DeskCycleReport.action`:
   | action | when |
   |---|---|
   | `skipped_disabled` | `WTB_SWARM_ENABLED` is off |
   | `planned` | shadow mode, **or** live mode with no discovery wired — plan built, nothing spent |
   | `skipped_budget` | live mode but the day's budget is exhausted |
   | `enqueued` | live mode, within budget — discovery executed and spend recorded |
   | `error` | the injected discovery callable raised (isolated; the sweep continues) |

The desk binds its feedstock's specialist (`get_specialist_for`, e.g. `PoultrySpecialist`) so it carries the tonnage-estimation brain; qualifying discovered candidates with that specialist is wired in a later phase. Discovery execution is **injected** (`discovery_fn`), never imported, so shadow runs and tests make zero external calls.

## 3. Safety model

- **Off by default.** `WTB_SWARM_ENABLED=0` → every cell reports `skipped_disabled`.
- **Shadow by default.** `WTB_SWARM_MODE=shadow` → plan + read priors only; no spend, no jobs.
- **Hard budget ceiling.** `BudgetGovernor` ([`budget.py`](../../src/runtime/swarm/budget.py)) tracks cost units spent **per UTC day** in a durable ledger and refuses spend past `WTB_SWARM_DAILY_BUDGET_UNITS` (default `0` = no spend ever authorised). A corrupt ledger is treated as fully spent (fail-closed).
- **Resilience.** A desk failure on one cell is caught and recorded as `error`; the conductor continues the sweep.
- **No experimental default flipped.** Consistent with the repo's "experimental flags OFF in `main`" rule.

## 4. Configuration

All flags are documented in [`config/feature_flags.yaml`](../../config/feature_flags.yaml) and templated in [`.env.example`](../../.env.example). The swarm reads its environment in exactly one place ([`config.py::SwarmConfig.from_env`](../../src/runtime/swarm/config.py)).

| Env var | Default | Meaning |
|---|---|---|
| `WTB_SWARM_ENABLED` | `0` | Master switch |
| `WTB_SWARM_MODE` | `shadow` | `shadow` \| `live` |
| `WTB_SWARM_FEEDSTOCKS` | `poultry` | CSV of specialist categories (one desk each) |
| `WTB_SWARM_COUNTRY` | `MY` | ISO-2 country |
| `WTB_SWARM_LANGUAGES` | `en,ms,zh` | Languages for keyword expansion |
| `WTB_SWARM_DAILY_BUDGET_UNITS` | `0` | Hard per-day spend ceiling (CostAwareRouter units) |
| `WTB_SWARM_MAX_QUERIES` | `24` | Query cap per desk cycle |
| `WTB_SWARM_DEFAULT_REGION` / `_LAT` / `_LON` / `_RADIUS_KM` | `Region A` / `1.4927` / `103.7414` / `50` | Default territory anchor |

`WTB_SWARM_FEEDSTOCKS` values must match a registered specialist category (`pome`, `poultry`, `food_waste`, `municipal_organic`, `agro_industrial`, `horeca_basin`); unknown values are dropped with a warning.

## 5. Running it

Run one cycle, or run continuously as a daemon (P5). Both are safe by default (shadow, zero spend).

```bash
# One shadow cycle, human summary (safe: spends nothing)
python -m src.runtime.swarm

# + machine-readable report
python -m src.runtime.swarm --json

# P5 — run continuously every WTB_SWARM_INTERVAL_SECONDS (Ctrl-C to stop)
python -m src.runtime.swarm --daemon --interval-seconds 60

# Opt into the live path (still budget-gated; needs WTB_SWARM_DAILY_BUDGET_UNITS > 0)
WTB_SWARM_ENABLED=1 WTB_SWARM_MODE=live WTB_SWARM_DAILY_BUDGET_UNITS=200 python -m src.runtime.swarm
```

**Scheduling in production (P5).** The single-cycle CLI is cron-shaped (like [`training/scheduler.py`](../../src/agentic_layer/training/scheduler.py)); the `--daemon` flag is the in-process equivalent for hosts that prefer a long-lived worker.

```cron
# crontab — one shadow cycle every 30 min
*/30 * * * * cd /srv/wtb && /srv/wtb/.venv/bin/python -m src.runtime.swarm >> /var/log/wtb-swarm.log 2>&1
```

```yaml
# Google Cloud Scheduler → Cloud Run job (HTTP or job trigger), every 30 min
schedule: "*/30 * * * *"
timeZone: "UTC"
# target: a Cloud Run Job whose container entrypoint is
#   python -m src.runtime.swarm   (env: WTB_SWARM_* )
```

```ini
# systemd timer (alternative): wtb-swarm.service + wtb-swarm.timer
# ExecStart=/srv/wtb/.venv/bin/python -m src.runtime.swarm
# OnUnitActiveSec=30min
```

Each cycle appends a `SwarmCycleReport` to `data/runtime/swarm/swarm.jsonl`, surfaced by the API + cockpit (next section).

## 5b. Cockpit "Swarm Insights" panel (P4)

The cockpit reads the swarm telemetry so you can *watch* what the desks do:

- **API:** `GET /api/v1/swarm/insights?limit=50` ([app.py](../../src/api/app.py)) → `{enabled, mode, feedstocks, dailyBudgetUnits, intervalSeconds, cycleCount, latest, cycles[]}` via [insights.py](../../src/runtime/swarm/insights.py). Safe when the swarm has never run (`cycles: []`).
- **Page:** `/swarm` in the Next.js cockpit (BFF route `app/api/swarm-insights` → the hook `useSwarmInsights` polls every ~5s → `SwarmInsightsPanel`). It shows the OFF/shadow posture banner, per-cycle cards, and each desk's action/queries/KG-priors/lessons/GATv2 version.

Each cycle appends one JSON line to `data/runtime/swarm/swarm.jsonl` (the `SwarmCycleReport`), structured for a future cockpit "Swarm Insights" panel and SSE surface.

## 6. Live discovery (Phase 2)

In LIVE mode and within budget, a desk hands its plan to `JobBusDiscovery` ([`discovery.py`](../../src/runtime/swarm/discovery.py)), which **does not reimplement discovery** — it enqueues a real `pipeline`/`macro_discovery` `RunJob` onto the Academy `JobBus`, exactly like the cockpit. The existing `worker` → `executor.execute_job` → `service._start_pipeline_local` → `src.pipeline_orchestrator` then run:

- the real provider cascade (Google Places → BrightData → Overpass + `CostAwareRouter`),
- the real per-feedstock specialists in the qualify path,
- **automatic** KG seed-back (`WTB_H2_KG_SEED_ON_LOAD`, default on) and write-back (`WTB_H2_KG_PERSIST`, default on),
- **automatic** `_overrides/<ISO2>.yaml` application (`load_country_pack` precedence).

The run is constrained to the desk's single feedstock through `providerOverrides.perCategoryQuotas` + `quotaStrategy="strict"` — the existing **W5 quota mechanism** (`_categories_to_emit`), bridged into the run env by `service._quota_env_from_overrides` (the one ~25-line seam P2 added to the existing codebase). So a poultry desk runs **poultry-only**.

The swarm is therefore a **scheduler feeding the existing execution substrate**, not a parallel engine. Nothing runs until an operator sets `WTB_SWARM_ENABLED=1`, `WTB_SWARM_MODE=live`, and `WTB_SWARM_DAILY_BUDGET_UNITS>0`; the `BudgetGovernor` fences every enqueue (LIVE + budget-0 → `skipped_budget`, zero jobs submitted).

## 7. What exists vs. what's next

**Shipped (Phase 1 + 2):** the conductor loop, the `FeedstockDesk` abstraction, the poultry desk, KG seed-back (read) + automatic write-back (via the real run), the budget governor, the telemetry sidecar, the CLI, the live `JobBusDiscovery` executor + the single-feedstock quota seam, and a hermetic test suite.

**Shipped (Phase 3 — Google enrichment):** an opt-in `GooglePlaceDetailsProvider` ([maps_provider.py](../../src/agentic_layer/maps_provider.py)) that, when `WTB_GOOGLE_PLACE_DETAILS_ENABLED=1`, enriches the Top-N with reviews/photos/hours/rating. A pure adapter ([place_evidence.py](../../src/agentic_layer/services/place_evidence.py)) turns reviews into evidence items and runs the specialists' **own** Tier-1 scanner — a review citing "40 t/day" becomes a `1200 t/month` `WEB_EVIDENCE_CITED` signal. Wired as a default-OFF, **non-destructive** hook (`_apply_google_place_details_enrichment`) after the BrightData enrichment pass: it attaches `google_review_evidence` + the volume signal and backfills missing contact/address fields, but never overwrites authoritative tonnage. Geocoding foundation: `GeocodeResult.address_line` now captures Google `formattedAddress`, and `KGEntity` gained optional `formatted_address` + `place_id` fields for dedup.

**Shipped (Phase 4 — cockpit):** `GET /api/v1/swarm/insights` + the `/swarm` cockpit page (panel + per-cycle cards + posture banner + empty state).

**Shipped (Phase 5 — autonomy + learning telemetry):** the `--daemon` loop (`run_daemon`, `WTB_SWARM_INTERVAL_SECONDS`) + cron / Cloud Scheduler / systemd recipes; per-cycle **lessons ingestion** (`lessonsIngested`, `WTB_SWARM_INGEST_LESSONS`) reading operator corrections; and **GATv2 model surfacing** (`activeGatv2Version` from the registry's `latest` pointer, which live runs warm-start from).

**Shipped (A1 — global region walk, Flow 1):** [`region_sampler.py`](../../src/runtime/swarm/region_sampler.py) tiles the planet with **Uber H3** equal-area cells, groups them by continent, filters to land (coarse bbox by default; precise via optional `global-land-mask` or the Google reverse-geocode filter), and `next_regions(n)` walks them **continent-by-continent, never repeating**, with a durable resumable visited-set. `WTB_SWARM_REGION_SOURCE=global` switches the conductor watchlist from the single anchor to these regions (each region × configured feedstock). This is the "no location given — analyse random regions across the world" core; per-region feedstock-type detection (A2) + dynamic expert creation (A3) build on it.

**Shipped (A2 — region feedstock-type detector):** [`region_feedstock_detector.py`](../../src/runtime/swarm/region_feedstock_detector.py) ranks the feedstock types that matter for a region — a free **corpus tier** (country-adjusted `priority_weight`), an opt-in region-aware **LLM tier** (`WTB_SWARM_TYPE_DETECTION_LLM`, cached per country, surfaces feedstocks *not* in the corpus), and an injectable **Places-Aggregate** seam. With `WTB_SWARM_TYPE_DETECTION=1` the conductor runs each region's detected *supported* types and records the rest in the cycle report's `unsupportedTypes` — the work queue for A3. Types with a specialist run now; novel types (e.g. `cattle_manure`, `sugarcane_vinasse` for Brazil) await an expert.

**Shipped (A3 — dynamic expert creation):** the platform **creates its own expert** for any detected type with no specialist. Because a specialist is data-driven, the [`ExpertFactory`](../../src/agentic_layer/specialists/dynamic_factory.py) drafts a guardrailed generated discovery-keyword pack (template tier = free; opt-in LLM tier = region-aware keywords/OSM-tags/tonnage band) to `config/discovery_keywords/_generated/`, and [`GenericFeedstockSpecialist`](../../src/agentic_layer/specialists/_generic_specialist.py) is the config-driven body that estimates tonnage for it — **no codegen, no hardcoded region/country**. `keyword_corpus` now loads `_generated/`, and `get_specialist_for` + `supported_feedstock_categories()` resolve generated experts. With `WTB_SWARM_AUTO_CREATE_EXPERTS=1` the conductor consumes the cycle's `unsupportedTypes` (capped by `WTB_SWARM_MAX_NEW_EXPERTS`), creates experts (`createdExperts`), and the **next cycle runs them** — verified end-to-end: a region surfacing `sugarcane_vinasse` → expert created → next cycle the swarm discovers it.

**Shipped (A4 — land/country precision):** [`GoogleReverseGeocoder`](../../src/agentic_layer/services/google_geocode.py) (reverse geocode lat/lon → country ISO-2, key-gated, disk-cached one call/cell, `tls_verify` HTTP). `WTB_SWARM_LAND_FILTER=google` injects it as the sampler's land filter (offshore cells drop precisely) **and** `country_resolver` (each `Region.country_iso2` is real), so A2's per-region type detection + KG seeding use the actual country. Falls back to the offline bbox filter with no key.

**Shipped (B — Flow-1 world map):** `GET /api/v1/swarm/candidates` ([candidate_map.py](../../src/runtime/swarm/candidate_map.py)) serves every geocoded KG entity as a GeoJSON `FeatureCollection` (+ facet `summary`), filterable by feedstock/country. The cockpit `/swarm` page is now a **tabbed surface** (`SwarmSurface` → **Map** + Insights): a clustered MapLibre world map (`SwarmMap`, lazy-loaded to stay under the route JS budget) with a feedstock legend, feedstock + country filters (server-side), and a click popup — the operator watches the knowledge graph fill continent-by-continent. The earlier `/swarm` posture-strip bug was an operational stale-backend condition (BFF → 500 when the running backend predates the route); the panel was hardened (skeletons + an `UNAVAILABLE` state + a teaching error). A shared-`Button` `React.Fragment className` console warning (Radix `Slot` + `asChild`) was root-caused and fixed (with a regression test), clearing it across the whole cockpit.

**Flow 1 is functionally complete** (A1 walk → A2 detect → A3 create experts → A4 precise land/country → B visualize). Remaining polish:

**Other backlog:**

- **P3b** — use `KGEntity.place_id` / `formatted_address` as an additional blocking key in `iter_entities_for_blocking`; promote the review volume signal into the authoritative tonnage tier.
- **P5+** — push lessons into the discovery-plan *weights*; managed Cloud Run Job + Pub/Sub job bus.

## 8. Testing it yourself

All steps are **safe by default** (shadow, zero spend). Two backend test suites cover the logic:

```bash
# 1. Automated — the swarm's own hermetic suites (no network, no spend)
.venv/bin/python -m pytest tests/test_swarm_conductor.py tests/test_swarm_daemon_insights.py \
  tests/test_place_details_enrichment.py tests/test_brightdata_retired.py -q

# 2. One shadow cycle — should read real KG priors, plan, and spend nothing
WTB_SWARM_ENABLED=1 WTB_SWARM_FEEDSTOCKS="poultry,food_waste" python -m src.runtime.swarm --json
#   expect: action=planned, spendAllowed=false, kgPriorCount > 0

# 3. Daemon — 3 quick cycles, then it writes 3 lines to the telemetry sidecar
WTB_SWARM_ENABLED=1 python -m src.runtime.swarm --daemon --interval-seconds 2 --max-cycles 3
wc -l data/runtime/swarm/swarm.jsonl        # → 3 (plus any prior runs)

# 4. The cockpit panel
uvicorn src.api.app:app --port 8000 &        # backend
cd frontend && npm run dev -- --port 3077    # cockpit → open http://localhost:3077/swarm
#   expect: OFF/shadow banner + the cycle cards from step 2/3 (empty state if none yet)

# 5. BrightData is gone, Google is primary (no spend — just provider availability)
python -m pytest tests/test_brightdata_retired.py -q   # cascade == [google_places, overpass]
```

To go **live** (real discovery, real Google spend): set `WTB_SWARM_ENABLED=1`, `WTB_SWARM_MODE=live`, `WTB_SWARM_DAILY_BUDGET_UNITS=200`, a `GOOGLE_PLACES_API_KEY`, and (for review evidence) `WTB_GOOGLE_PLACE_DETAILS_ENABLED=1`; start an Academy worker (`python -m src.runtime.academy.worker`) so the enqueued pipeline jobs execute. The budget governor still caps the day.

## 6. Cockpit surfaces (`/swarm`)

The cockpit reads the cross-run KG via `GET /api/v1/swarm/candidates`
([`candidate_map.py`](../../src/runtime/swarm/candidate_map.py)) and renders four tabs
([`SwarmSurface.tsx`](../../frontend/src/components/swarm/SwarmSurface.tsx)): **Map**,
**Insights**, **Mission Control**, and **Report**.

- **Enriched candidate cards** — the map popup shows a **Google-Maps-linked name**,
  coordinates, a real **locality/region/address**, capacity (t/month), relevance &
  confidence, contact (website/phone), a one-line assessment, and an evidence link.
- **Report tab** ([`SwarmReportPanel.tsx`](../../frontend/src/components/swarm/SwarmReportPanel.tsx))
  — a sortable, selectable `DataTable` of every KG candidate with cascading
  **Country → Region → Feedstock** filters and **CSV export**
  ([`lib/exportCsv.ts`](../../frontend/src/lib/exportCsv.ts)) of the filtered/selected rows.

Powered by curated assessment fields on `KGEntity` (capacity, citation, website, phone,
evidence_url, relevance/confidence, assessment_summary, rating) filled by the cross-run
write-back ([`kg_candidate_writeback.py`](../../src/agentic_layer/services/kg_candidate_writeback.py),
`WTB_KG_CROSS_RUN_WRITEBACK`), plus a real locality/region/address from reverse geocoding
([`GoogleReverseGeocoder.resolve`](../../src/agentic_layer/services/google_geocode.py),
`WTB_KG_REVERSE_GEOCODE`). Repair the existing graph with
[`scripts/backfill_kg_enrichment.py`](../../scripts/backfill_kg_enrichment.py) (`--apply`).

## 7. Cockpit run launcher (country focus + model choice)

The operator can launch a scoped run from the `/swarm` **Map** tab — a top control row
([`SwarmRunControl.tsx`](../../frontend/src/components/swarm/SwarmRunControl.tsx)) with two
pre-run choices; everything else on the tab (the map, the other tabs) is unchanged:

- **Country focus** — a searchable checklist (SE-Asia first, with live discovered-count
  badges from `GET /api/v1/swarm/candidates`) backed by a curated ISO-3166 list, so
  undiscovered countries are selectable. The chosen ISO-2 codes become
  `WTB_SWARM_COUNTRY_ALLOWLIST` and the launcher forces `WTB_SWARM_LAND_FILTER=google`
  (the allowlist needs the reverse-geocoder for per-cell country).
- **Discovery model** — a Claude | DeepSeek toggle → `WTB_SITESCOUT_LLM_PROVIDER`
  (Google Places / Brave unaffected; a missing DeepSeek key degrades back to Claude).

**Focus-aware region sizing** ([`country_geo.py`](../../src/runtime/swarm/country_geo.py)).
The global walk tiles the planet at one resolution (res-2 ≈ 365 km) and keeps a cell only
if its *center* reverse-geocodes to an allowlisted country — which fails for a country
outside the profile's `continent_order` (Australia is `oceania`, not `asia`) **and** for a
country smaller than one cell (Country C ≈ 50 km). When a country focus is set and the codes
are known, the conductor instead generates cells **bounded to each country's bounding box at
a per-country resolution + search radius scaled to its size** (Country C → res-5 / ~15 km,
Australia → res-2 / 100 km), reverse-geocode-confirmed, grouped by continent, and injected
into the `RegionSampler`. The walk order is derived from the cells actually produced. This
makes any country (incl. city-states) yield regions, and bounds geocoding to the focus set
instead of the whole globe.

Start is confirmed (a live run spends) and disabled while a run is active; Stop halts the
daemon + worker. The three BFF routes
(`frontend/src/app/api/swarm-{run,stop,run-status}`) proxy FastAPI:

| Route | Service | Purpose |
|---|---|---|
| `POST /api/v1/swarm/run` | [`swarm_service.start_swarm_run`](../../src/api/swarm_service.py) | Compose env (`load_profile("se_asia_full")` + country/provider/mode/hours overrides via `_shared_env`), reset the region visited-set, spawn the daemon + worker detached, write `logs/swarm.pid` + `logs/worker.pids` |
| `POST /api/v1/swarm/stop` | `swarm_service.stop_swarm_run` | SIGTERM the daemon + worker by PID; budget + KG persist |
| `GET /api/v1/swarm/run-status` | `swarm_service.swarm_run_status` | Daemon/worker liveness + latest cycle posture |

The spawned processes read the composed env via `SwarmConfig.from_env()` / the LLM-client
factory, so the UI choices fully determine the run. PID files mirror
[`scripts/run_live_12h.sh`](../../scripts/run_live_12h.sh) /
[`scripts/stop_live.sh`](../../scripts/stop_live.sh), so the cockpit and CLI agree.

## 8. Cost levers + parallel-run safety

Swarm profiles enable six cost levers (~40–55% recovery, no functionality loss) — full
table in [API & Provider Strategy §6](../operations/api-strategy.md). The load-bearing
parallel-run fixes live here:

- **Atomic budget** — `BudgetGovernor.try_spend` ([`budget.py`](../../src/runtime/swarm/budget.py))
  gates **and** records under one lock; the desk's live spend routes through it, so
  concurrent desks can't both pass `can_spend` then overrun the daily ceiling.
- **Region visited-set lock** — `RegionSampler` ([`region_sampler.py`](../../src/runtime/swarm/region_sampler.py))
  serialises the check-add-persist cycle, so concurrent regions never hand out the same cell.
- **Allowlist guard** — `SwarmConfig.from_env` errors at startup if
  `WTB_SWARM_COUNTRY_ALLOWLIST` is set without `WTB_SWARM_LAND_FILTER=google` (it would
  otherwise silently no-op and walk the whole continent).

## See Also

- [Specialists & Enrichers](specialists-and-enrichers.md) — the per-feedstock tonnage brains each desk binds.
- [Knowledge Graph](knowledge-graph.md) — the cross-run KG the desks seed from.
- [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md) — the per-run orchestrator a live desk will drive.
- [API & Provider Strategy](../operations/api-strategy.md) — Google Cloud expansion (Place Details / Geocoding) + §6 cost levers.
