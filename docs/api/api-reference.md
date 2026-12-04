# API Reference

**Last Updated:** 2026-06-17
**Verified Against:** [src/api/app.py](../../src/api/app.py) (54 routes), [src/api/kg_service.py](../../src/api/kg_service.py), [src/api/assistant_service.py](../../src/api/assistant_service.py), [src/api/conversation_service.py](../../src/api/conversation_service.py), [src/agentic_layer/assistant/conversation_store.py](../../src/agentic_layer/assistant/conversation_store.py), [src/api/site_service.py](../../src/api/site_service.py), [src/api/portfolio_service.py](../../src/api/portfolio_service.py), [src/api/service.py](../../src/api/service.py).

## Overview

There are two HTTP layers:

- **FastAPI control plane** at `src/api/app.py` — the authoritative surface (all `/api/v1/*` routes).
- **Next.js BFF routes** at `frontend/src/app/api/*` — thin proxies + chat-tool orchestration.

The Next.js BFF passes through to FastAPI for almost every route. The chat surface (`/api/chat`) is the one exception: it implements its own Claude / OpenAI fallover with tool-use streaming.

**Conventions**

- Mutating routes are gated by `RBAC_OPERATOR` or `RBAC_ANALYST` dependencies (`src/runtime/security/auth.py`). Authentication is opt-in: when disabled, every caller is treated as OPERATOR.
- All scenario routes are scoped by `CITY_SLUG` (loaded from `src/api/service.py`).
- Pipeline-launch routes go through the Bounded-Agentic policy engine (`src/runtime/policy/engine.py`) and return `policyDecisions` in the response.
- **The canonical launch surface is `POST /api/v1/workflows`** ([§1 below](#1-pipeline--real-time-status)). It composes Phase 0 + Approval Gate + Phase 1 + Phase 2 (opt-in). The legacy `POST /api/v1/pipeline` / `POST /api/v1/site/runs` routes remain available during the v1.x deprecation window for older integrations.

---

## 1. Pipeline & Real-Time Status

### `POST /api/v1/workflows` 🆕 (canonical)

Run the full `SpatialIntelligenceWorkflow` (Phase 0 → 1 → 2) in a single call. Successor to the manual chain of `POST /api/v1/jobs jobType=sitescout` → `PUT /api/v1/runs/{ref}/candidates` → `POST /api/v1/pipeline` → `POST /api/v1/jobs jobType=tribunal`. See [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md) for the full lifecycle.

**Request body (`WorkflowRequest`):**

```json
{
  "citySlug": "example_operator_example_example_site",
  "scenarioId": null,
  "anchorSite": {"lat": 10.02976, "lon": 20.85758, "label": "Example Operator Example Site"},
  "discovery": {
    "radiusKm": 100.0,
    "tierScheduleKm": [25.0, 50.0, 75.0, 100.0],
    "polyglotLanguages": ["en", "ms", "zh"],
    "maxCandidates": 200,
    "allowInventoryFallback": false,
    "allowLlmScoring": true,
    "countryCode": "MY"
  },
  "useExistingRegistry": null,
  "approval": {
    "mode": "auto_approve_all",
    "manifestPath": null,
    "callbackTimeoutSeconds": 1800,
    "minimumApproved": 1
  },
  "tribunal": {
    "specialists": ["regulatory", "environmental", "community", "contract"],
    "ensembleRuns": 5,
    "allowWebEnrichment": false
  },
  "pipelineMode": "anchored_single_site",
  "pipelineRadiusKm": 100.0,
  "skipMonteCarlo": false,
  "dryRun": false,
  "providerOverrides": {}
}
```

**Approval modes** (matches `ApprovalMode` enum):

- `auto_approve_all` (default) — promote every Phase 0 candidate.
- `manifest` — read approve/reject decisions from `manifestPath` JSON (`{"approved_ids":[...], "rejected_ids":[...]}`).
- `interactive_cli` — terminal prompts (CLI only).
- `api_callback` — wait (up to `callbackTimeoutSeconds`) for the cockpit to call `PUT /api/v1/runs/{ref}/candidates/finalize`.

**Optional sections:**

- `discovery` omitted **and** `useExistingRegistry` omitted → workflow refuses (need a Phase 0 source).
- `discovery` omitted **and** `useExistingRegistry: "path/to/approved_candidate_registry.json"` → resume mode, skip Phase 0.
- `tribunal` omitted → Phase 2 is skipped (default).
- `dryRun: true` → exit after Approval Gate; no Phase 1 or Phase 2 cost incurred.

**Response (synchronous, JSON):**

```json
{
  "runRef": "20260522T120000Z",
  "runDir": "data/scenarios/example_operator_example_example_site/runs/20260522T120000Z",
  "success": true,
  "dryRun": false,
  "totalSeconds": 1834.21,
  "discovery": {"totalCandidates": 200, "cognitiveFailure": false, "cacheHit": false, "...": "..."},
  "approval": {"approvedCount": 200, "rejectedCount": 0, "mode": "auto_approve_all", "...": "..."},
  "circuitBreaker": {"abort": false, "severity": "warning", "reasons": [], "detail": {}},
  "pipelineCompleted": true,
  "pipelineSummary": {"masterPlan": "...", "businessCaseProjection": "...", "...": "..."},
  "tribunal": null,
  "error": null,
  "policyDecisions": [{"rule": "anchor_coordinates_valid", "decision": "ALLOW", "...": "..."}]
}
```

Authentication: `RBAC_OPERATOR`. Policy engine: `evaluate_pipeline_launch` (anchor + radius validity, scenario whitelist).

### `PUT /api/v1/runs/{run_ref}/candidates/finalize` 🆕

Releases an `api_callback` Approval Gate. Drops a finalize marker that the gate's poll loop watches for. Idempotent.

**Body (optional):** `?notes=<free-form-text>` query param.

**Response:**

```json
{"finalised": true, "runRef": "20260522T120000Z", "markerPath": "data/.../approval_finalised.txt"}
```

### `POST /api/v1/pipeline` (legacy — preserved during v1.x)

Launches the spatial pipeline with the canonical `ScenarioRequest`.

```json
{
  "mode": "anchored_single_site",
  "scenarioId": "single_site_demo",
  "sourceRunRef": "20260420T171514Z",
  "anchorSite": {"lat": 10.16001, "lon": 20.55711, "label": "Example Site reference site"},
  "searchRadiusKm": 50,
  "providerOverrides": {}
}
```

Supported `mode` values: `macro_discovery`, `anchored_single_site`.

Behaviour:

- Defaults to `versioned` storage and `reuse` cache policy.
- Falls back to `DEFAULT_ANCHOR_SITE` when no anchor supplied in `anchored_single_site` mode.
- Promotes approved staged candidates when `sourceRunRef` points to a reviewed candidate registry.
- Returns `policyDecisions` (anchor coordinates, radius validity).
- **New integrations should adopt `POST /api/v1/workflows`** which supersedes the manual job chain.

### `GET /api/v1/pipeline/status`

Returns the active pipeline snapshot:

```json
{"state": "running" | "idle" | "completed" | "failed" | "cancelled" | "error", "stage": "...", "progress": 0..100}
```

### `GET /api/v1/pipeline/stream` 🆕

Roadmap 5.1 / Step 16 — **Server-Sent Events** for pipeline status. Replaces the 3 s polling loop the dashboard previously ran against `/api/v1/pipeline/status`.

**Event contract**

- `event: status` — emitted immediately on connect, then whenever the `(state, stage, progress)` triple changes. `data` is the same JSON shape as the polling endpoint.
- `event: heartbeat` — emitted once every 10 polls (~10 s) so reverse proxies don't drop idle connections. `data: {"ts": <monotonic_time>}`.
- `event: complete` — final snapshot when state ∈ {`idle`, `completed`, `failed`, `cancelled`}; the stream then closes.
- `event: timeout` — emitted if the stream stays open longer than 30 min (`_PIPELINE_STREAM_MAX_DURATION_SECONDS`).

**Client guidance**

- The Next.js hook `usePipelineStatusStream` connects to `/api/pipeline/stream` (the BFF proxy) and automatically falls back to polling `/api/pipeline/status` on `EventSource` failure.
- See [technical/streaming-surface.md](../technical/streaming-surface.md) for the full contract and client patterns.

---

## 2. Site (Global Oracle) Surface

### `POST /api/v1/site/preview`

Returns a backend-native `SitePreviewResponse` before launching a real run. Useful to surface degradation warnings up-front.

Key sections returned: `site`, `coverage` (supportTier, physicalCoverage, discoveryCoverage, knowledgeCoverage, commercialCoverage, degradationCodes, warnings, operatingProfile), `discoveryPlan`, `providers`, `presetOptions`.

### `POST /api/v1/site/runs`

Canonical anchored-launch route. Requires the strict site contract:

```json
{
  "mode": "anchored_single_site",
  "scenarioId": "single_site_demo",
  "site": {
    "label": "Arbitrary European Site",
    "lat": 44.0,
    "lon": 3.3,
    "source_type": "manual_coordinates",
    "source_value": "44.0,3.3"
  },
  "searchRadiusKm": 50,
  "providers": {"maps": true, "web": true, "rag": true, "llm": true},
  "options": {"runSiteScout": true, "runThermo": true, "runTribunal": true, "runMonteCarlo": true}
}
```

FastAPI persists `site`, `coverageAssessment`, `operatingProfile`, `discoveryPlan`, `source_type`, `source_value` on the run, runs the policy engine, and returns `policyDecisions`.

For a new site **without** `sourceRunRef`, this route starts a **discovery-preflight** run and does **not** launch the math pipeline. After candidate approval, call the same route with `sourceRunRef` to promote approved candidates.

### `GET /api/v1/site/runs/{run_ref}/dashboard`

Returns the backend-native `SiteDashboardResponse` consumed by `/site`. Sections include `site`, `coverage`, `providers`, `provenance` (with `externalMapsProvider`, `inventoryFallbackUsed`, `artifacts`, `knownDegradations`), `discovery` (with provider/qualification details), `map`, `optimizer`, `thermo`, `businessCase`, `tribunal`, `explainability` (executiveSummary, whyThisNetwork.{headline,bullets,facilityCards}, sensitivityNarratives, nextBestActions), `runTrace`, `whatIfCapabilities`.

Draft discovery runs are supported. Optimizer/business-case sections are empty until the math pipeline runs.

### `GET /api/v1/site/runs/{run_ref}`, `…/trace`, `…/logs`

Site-scoped aliases of the run summary/trace/log endpoints.

### `GET /api/v1/site/runs/{run_ref}/artifacts`

Returns the artifact catalog. Response now includes `catalog`, a `LocalArtifactStore` catalog (artifact ids, file URIs, media types, byte sizes, SHA-256 checksums).

### `POST /api/v1/site/runs/{run_ref}/what-if`

Runs a fast micro-simulation against the current anchored dashboard.

Supported deltas: `gate_fee_delta_eur_ton`, `capex_delta_pct`, `electricity_price_delta_eur_mwh`, `carbon_price_delta_eur_ton`, `feedstock_availability_delta_pct`, free-form `prompt`.

**Deterministic** partial rerun over the current business-case state. It does **not** rebuild SiteScout, the graph, or ALNS.

### `GET /api/v1/site/runs/{run_ref}/site_scout/stream` 🆕

Server-Sent Events feed for live SiteScout candidate discovery. Emits candidates as they land in the NDJSON sidecar (`<run>/04_agentic/maps_candidate_registry.ndjson`).

---

## 3. Portfolio Optimisation 🆕

Roadmap 5.3 / Step 5. See [technical/portfolio-optimization.md](../technical/portfolio-optimization.md) for the full deep dive.

### `POST /api/v1/portfolio/optimize`

Body (`PortfolioOptimizationRequest`):

```json
{
  "anchor_projections": [
    {"run_ref": "20260504T091913Z", "expected_roi_pct": 14.2, "roi_sigma_pct": 4.1, "capex_eur": 12500000, "label": "Region A Example Site"}
  ],
  "budget_eur": 50000000,
  "risk_aversion": 0.5,
  "correlation_rho": 0.2,
  "solver": "mean_variance",
  "allow_partial": true,
  "persist_to_run": {"city_slug": "global_coordinate_anchor", "run_ref": "20260504T091913Z"}
}
```

Notes:

- Exactly one of `sweep_payload` (a full `site_scout_agent.sweep_multi_anchor` envelope) or `anchor_projections` must be supplied.
- `solver` ∈ {`mean_variance`, `binary_greedy`}. Default mean-variance uses scipy SLSQP under the hood; failure paths fall back to greedy and report `solver_used` accordingly.
- `persist_to_run` writes the result to `<run_dir>/04_agentic/portfolio_optimization.json`.

Response includes the chosen weights, expected return, variance, `solver_used`, and (when persisted) the artifact URI.

### `POST /api/v1/portfolio/efficient-frontier`

Sweep over a log-spaced grid of `risk_aversion` values. Each point includes its own `solver_used` (so frontiers built from a mixed SLSQP / greedy run remain auditable).

---

## 4. Runs, Artifacts & Trace

### `GET /api/v1/runs`

Returns the run-list metadata (`runRef`, `status`, `createdAt`, `isLatest`, `scenarioId`, `mode`, `anchorLabel`, `anchorRadiusKm`).

### `GET /api/v1/runs/{run_ref}`

Single-run summary.

### `GET /api/v1/runs/{run_ref}/trace`

Structured trace: current state, current stage, progress, stage telemetry, tribunal status, candidate counts, resolved log paths.

### `GET /api/v1/runs/{run_ref}/logs?type=pipeline|sitescout|tribunal&lines=200`

Tail output for any of the three log channels.

### `GET /api/v1/runs/{run_ref}/mailbox`

Mailbox messages for the run (currently local JSON under `data/runtime/academy/mailboxes`).

### `POST /api/v1/runs/{run_ref}/cancel`

Appends a cancellation request to the mailbox. Cancellation is cooperative; in-flight subprocesses are not forcibly killed yet.

### `GET /api/v1/runs/{run_ref}/semantic-audit`

Returns persisted Graphectory audit output when present. Otherwise FastAPI computes a best-effort audit from the run's tribunal artifacts.

### `DELETE /api/v1/runs?runRef=<run>`

Deletes the run directory and rewrites `city_manifest.json`.

### `GET /api/v1/runs/stage-history?limit=5`

Paginated stage execution history for the active scenario.

---

## 5. Academy Jobs

### `POST /api/v1/jobs`

Queues a job on the local JSON job bus (the Academy production-target shim).

```json
{
  "jobType": "pipeline" | "sitescout" | "tribunal" | "what_if" | "meta_tool",
  "scenarioId": "single_site_demo",
  "runRef": null,
  "sourceRunRef": null,
  "payload": {},
  "priority": "normal",
  "idempotencyKey": "site:lat:lon:radius:options"
}
```

Returns the queued job and its initial events.

### `GET /api/v1/jobs/{job_id}`

Job snapshot.

### `GET /api/v1/jobs/{job_id}/events`

`queued | running | completed | failed | cancelled` events.

### `GET /api/v1/jobs/{job_id}/stream` 🆕

Server-Sent Events feed of job events. Same fallback pattern as the pipeline stream.

### `POST /api/v1/jobs/{job_id}/cancel`

Cooperative cancellation flag (workers skip cancelled jobs before execution).

---

## 6. SiteScout Discovery

### `GET /api/v1/site_scout?runRef=<ref>`

Returns the staged `04_agentic/maps_candidate_registry.json` for the run. Includes `target_bbox`, the exact `discovery_plan`, explicit `inventory_fallback_used`, per-candidate `thermo_role`, `optimizer_category`, `matched_target_id`, KG links (`kg_links`), provenance bundle, priority score, dedup cluster id, and Phase 17.13-B operator-grade metadata (industry_code, lat/lon, address, volume_tpd_known, source_ids).

### `POST /api/v1/site_scout`

Body: `SiteScoutRequest`. Supported actions:

- `action: "maps_sweep"` — creates/refreshes the candidate registry. Asynchronous: writes a `running` registry immediately, returns without blocking on full execution. Can launch from an existing `runRef` or directly from a new site (sends `site`, `searchRadiusKm`, optional `scenarioId`, provider toggles).
- `action: "update_reviews"` — persists approval decisions (states: `pending_review`, `approved`, `rejected`, `needs_review`).

Staged-registry lifecycle: `running` → `completed` | `degraded`.

### `POST /api/v1/site_scout/entity-override`, `GET …/entity-overrides`, `DELETE …/entity-override`

Operator-tier (Level 0) entity-resolver override. Establishes a canonical `entity_id` for `(country_iso2, canonical_name)` pairs across runs, taking priority over deterministic / embedding / LLM resolution levels. See [technical/knowledge-graph.md](../technical/knowledge-graph.md).

---

## 7. Tribunal & Memo

### `POST /api/v1/agentic`

Starts the LangGraph tribunal workflow on the selected run. When `runRef` is provided, tribunal output is written to `<run>/logs/tribunal.log`. Runs the Bounded-Agentic tribunal-start policy check and returns `policyDecisions` on success.

### `GET /api/v1/final-memo?runRef=<ref>`

Returns the signed investment memo for the run (markdown + verdict metadata).

### `POST /api/v1/field-feedback`

RLAIF label intake. Persists operator-verified outcomes into the `field_feedback` table for GATv2 fine-tuning. See [agents/learning-loop.md](../agents/learning-loop.md).

---

## 8. Provider Health & LLM Status

### `GET /api/v1/providers/health`

Returns current provider readiness used by the site preview and the `/site` confidence strip.

### `GET /api/v1/llm-status`

Provider readiness payload: `activeProvider`, `claudeConfigured`, `openaiConfigured`, `openaiFallbackEnabled`, last provider event. Claude failures remain hard errors unless `WTB_LLM_FALLBACK_ENABLED=1`.

### `POST /api/v1/llm-status`

Persists a provider status event into `data/.llm_provider_status.json`.

---

## 9. Chat (Streaming)

### `POST /api/v1/chat`

Server-side streaming chat. Smaller / more constrained than the Next.js BFF chat surface (`/api/chat`), but both are Claude-first and fail-closed unless `WTB_LLM_FALLBACK_ENABLED=1`.

The BFF chat route (`frontend/src/app/api/chat/route.ts`) is the richer surface used by the Decision Room. It implements full Claude → OpenAI fallover with the `recalculate_financials` tool, streams text + scenario deltas, and wires the result into `useDashboardStore` via `financialRecalculator.ts`.

---

## 10. Dashboard & Catalog

### `GET /api/v1/dashboard?runRef=<ref>`

Raw backend dashboard bundle for the latest or selected run. Returns `200 OK` with `{run_ref: null, status: "empty", message: "…"}` when no run exists.

Sections: `scenario`, `site`, `discovery`, `provenance`, `optimizer`, `tribunal`, `runTrace`.

### `GET /api/v1/dashboard/typed?runRef=<ref>`

Typed variant for the frontend `siteDashboardAdapter` consumer.

### `GET /api/v1/scenarios` and `GET /api/v1/presets`

```json
{
  "defaultScenarioId": "single_site_demo",
  "scenarios": [
    {"scenarioId": "single_site_demo", "label": "Client Single-Site PoC", "mode": "anchored_single_site"}
  ]
}
```

### `GET /api/v1/logs?type=pipeline|sitescout|tribunal&lines=200&runRef=<ref>`

Tails top-level or run-specific logs depending on `runRef`.

---

## 10b. Autonomous Feedstock Swarm (experimental)

See [Autonomous Feedstock Swarm](../technical/autonomous-feedstock-swarm.md). Both are read-only and safe when the swarm has never run.

### `GET /api/v1/swarm/insights?limit=50`

Swarm posture + recent cycle reports (`{enabled, mode, feedstocks, countryIso2, dailyBudgetUnits, intervalSeconds, cycleCount, latest, cycles[]}`). Each cycle carries per-desk reports + `unsupportedTypes` / `createdExperts` (A2/A3) + `lessonsIngested` / `activeGatv2Version` (P5). Powers the cockpit `/swarm` Insights panel (P4).

### `GET /api/v1/swarm/telemetry?limit=50`

Mission Control (M5) aggregate for the cockpit: `{posture, spend, modelMix[], byRole, byRegion, throughput, agentTree, cycleCount}`. `spend` carries the cost-unit + USD ledgers (ceiling/spent/remaining), LLM $ from telemetry, per-provider $ envelopes, and `killSwitchTripped`; `modelMix` is per-provider call/cost share (DeepSeek vs Claude); `throughput` is cycles/regions/continents/desks + KG size; `agentTree` shapes the latest cycle as regions → desks → sub-agents. Read-only; zeros when the swarm has never run.

### `GET /api/v1/swarm/candidates?feedstock=<cat>&country=<ISO2>&limit=5000`

GeoJSON `FeatureCollection` of every geocoded KG entity (one `Point` per candidate; properties carry feedstock, country, known volume, run provenance) + a `summary` with counts by feedstock + country. Optional server-side filters. Powers the Flow-1 world map (B).

### `POST /api/v1/swarm/run` (operator)

Start a country-scoped, model-chosen autonomous run. Body: `{countries: string[] (≥1 ISO-2), provider: "claude"|"deepseek", mode?: "shadow"|"live", workers?: int, hours?: float}`. Composes `se_asia_full` + `WTB_SWARM_COUNTRY_ALLOWLIST` (+ forced `WTB_SWARM_LAND_FILTER=google`) + `WTB_SITESCOUT_LLM_PROVIDER`, spawns the daemon + worker detached, and returns `{started, daemonPid, workerPids[], countries, provider, mode, maxHours, startedAt}`. **409** when a run is already active; **400** on invalid input. ([`swarm_service.start_swarm_run`](../../src/api/swarm_service.py))

### `POST /api/v1/swarm/stop` (operator)

SIGTERM the active daemon + worker by PID and clear the PID files. Budget + KG persist. Returns `{stopped, signalledPids[], stoppedAt}`.

### `GET /api/v1/swarm/run-status`

`{running, daemonPid, workerPids[], posture}` — daemon/worker liveness + latest cycle posture. Read-only; safe when nothing has ever run.

### `GET /api/v1/swarm/sessions?limit=50`

Monitor tab · History — past and active run sessions, newest first. Response: `{sessions[], count}`.

Each session object: `{sessionId, status: "running"|"stopped"|"ended", startedAt, stoppedAt, durationSeconds, countries[], provider, mode, maxHours, daemonPid, regionsReset, cycles, desksRun, regionsCovered, geoEnriched, usdSpent, candidatesDiscovered}`.

- `status=running` only when the daemon is actually alive (passed by the route from the PID check) and the session has no stop event.
- `usdSpent` is the cumulative-USD delta between the start and stop snapshots (exact for single-run, cross-midnight safe).
- `candidatesDiscovered` is the KG entity-count delta (null when the KG was unavailable at snapshot time).

Source: `src/runtime/swarm/sessions.py::swarm_sessions`. Authentication: none (read-only).

---

## 10c. Knowledge Graph Read API (Graph tab)

See [Cross-Run Knowledge Graph](../technical/knowledge-graph.md) for the full KG design. Both endpoints are read-only and safe on an empty KG. Authentication: `RBAC_ANALYST` (pass-through when auth is disabled).

Source: `src/api/kg_service.py`.

### `GET /api/v1/kg/graph`

The cross-run KG as `{nodes, links}` for the cockpit Graph tab (`react-force-graph-2d`). All filters are optional and applied server-side before the node-cap ranking.

**Query parameters:**

| Parameter | Type | Default | Description |
|---|---|---|---|
| `country` | string | — | ISO-2 filter (case-insensitive) |
| `feedstock` | string | — | Feedstock category filter (case-insensitive) |
| `predicates` | string | — | Comma-separated canonical predicate names to include |
| `min_confidence` | float | 0.0 | Edge confidence floor (0.0–1.0) |
| `since_run` | string | — | Keep only entities first seen at/after this run ref (lexicographic) |
| `limit` | int | 1500 | Node cap (1–20000); nodes ranked by degree before truncation |

**Response shape:**

```json
{
  "nodes": [
    {
      "id": "<uuid5>",
      "label": "Example Site POME Mill",
      "feedstock": "pome",
      "country": "MY",
      "entityType": "facility",
      "degree": 4,
      "lat": 10.5,
      "lon": 20.5,
      "relevance": 0.91,
      "confidence": 0.87,
      "industryLabel": "Palm oil milling",
      "volumeTpd": 12.5,
      "firstSeenRun": "20260612T080000Z",
      "lastSeenRun": "20260614T120000Z"
    }
  ],
  "links": [
    {
      "source": "<uuid5>",
      "target": "<uuid5>",
      "predicate": "SHARES_LOGISTICS_CORRIDOR_WITH",
      "confidence": 0.74,
      "evidenceRunRefs": ["20260612T080000Z"]
    }
  ],
  "total": {"nodes": 3200, "edges": 8100, "matchedNodes": 412},
  "truncated": false
}
```

The `{nodes, links}` shape mirrors `scripts/kg_visualize.py`. The `all_edges()` method added to `KGStoreInterface` (and all three backends) is used by this service to collect edges without entity-by-entity iteration.

### `GET /api/v1/kg/stats`

Headline KG statistics for the Graph tab control rail.

**Response shape:**

```json
{
  "entityCount": 3200,
  "edgeCount": 8100,
  "byFeedstock": {"pome": 1800, "poultry": 900, "food_waste": 500},
  "byCountry": {"MY": 2100, "ID": 600, "TH": 500},
  "byPredicate": {"SHARES_LOGISTICS_CORRIDOR_WITH": 4200, "COMPETES_FOR_FEEDSTOCK_WITH": 2100},
  "byEntityType": {"facility": 2800, "company": 400},
  "growth": [
    {"runRef": "20260612T080000Z", "cumulativeNodes": 1200},
    {"runRef": "20260614T120000Z", "cumulativeNodes": 3200}
  ]
}
```

`growth` is derived from `first_seen_run_ref` across all entities, sorted ascending. It drives the cockpit's KG-growth sparkline.

---

## 10d. Platform Assistant API

Source: `src/agentic_layer/assistant/` (agent, orchestrator, specialists, tools, conversation_store), `src/api/assistant_service.py`, `src/api/conversation_service.py`. Authentication: `RBAC_ANALYST` (read/write) / `RBAC_OPERATOR` (delete).

The run-scoped `/api/v1/chat` endpoint (Decision Room chat) is **unchanged**.

### `POST /api/v1/assistant/chat` (SSE)

Multi-agent, KG + RAG-grounded platform assistant. A **supervisor** (Claude Opus 4.8, structured-output) routes each turn to ONE specialist sub-agent (KG Analyst / Research / Financial / Report); specialists run a focused ReAct tool loop (max 3 steps); a premium synthesis writes the grounded answer from all specialist observations. Streams typed SSE frames for the cockpit Assistant tab. The turn is persisted to the conversation store under `conversationId` (created if absent; echoed back via a `conversation` frame).

**Request body:**

```json
{
  "messages": [{"role": "user", "content": "Which countries have the most untapped poultry?"}],
  "provider": "auto",
  "conversationId": "a3f1..."
}
```

- `messages` — the full conversation turn list (role `user` or `assistant`). Min length 1.
- `provider` — `"claude"` | `"deepseek"` | `"auto"` (default `"claude"`). `"auto"` tiers DeepSeek (cheap reasoning specialists) + Claude Opus (supervisor + synthesis + premium specialist). `"deepseek"` degrades gracefully to Claude when `DEEPSEEK_API_KEY` is absent.
- `conversationId` — optional hex id of an existing conversation. When absent, a new conversation is created and its id returned via the first `conversation` frame.

**Response:** `StreamingResponse` with `Content-Type: text/event-stream`. Each frame is `data: {json}\n\n`.

**SSE event types:**

| Type | Payload fields | Description |
|---|---|---|
| `conversation` | `id`, `title` | Emitted first — server-assigned conversation id + auto-derived title. The cockpit adopts this id and persists it to the URL (`?c=<id>`) for resume-on-reload. |
| `thought` | `text` | Supervisor or specialist one-sentence reasoning |
| `agent_start` | `agent`, `label`, `model` | A specialist began; groups all subsequent tool steps under this agent in the timeline UI. `model` is the human-readable model badge (e.g. `"DeepSeek (deepseek-reasoner)"`). |
| `agent_end` | `agent` | The specialist finished. |
| `tool_call` | `tool`, `input: {}` | Tool about to be executed |
| `tool_result` | `tool`, `summary` | First line of the tool observation |
| `artifact` | `artifact: {type, ...}` | Renderable output — see artifact types below |
| `token` | `text` | Prose answer chunk (streamed from the synthesis step) |
| `citations` | `citations: [{type, id, label}]` | De-duplicated entity + passage citations |
| `done` | — | Turn complete |
| `error` | `message` | Non-fatal (followed by `done`) |

**Artifact types:**

| `type` | Extra fields | Frontend renderer |
|---|---|---|
| `chart` | `chartKind: "bar"\|"line"`, `title`, `series: [{label, value}]` | CSS bars / SVG line (real KG counts, not LLM numbers) |
| `graph` | `title`, `nodes[]`, `links[]`, `truncated` | `KgForceGraph` mini-view (280 px) |
| `report` | `title`, `sections: [{heading, body}]` | `react-markdown` + copy button |
| `map` | `title`, `points: [{lat, lon, label, feedstock, country}]` | `MapArtifactCard` — MapLibre mini-map; PNG/PDF export via GL canvas |
| `table` | `title`, `columns: [{key, label, align}]`, `rows[]` | `TableArtifactCard` — sortable `DataTable`; CSV export |
| `code` | `title`, `language`, `source` | `CodeArtifactCard` — syntax-highlighted (`react-syntax-highlighter` PrismLight, lazy); copy button |
| `image` | `title`, `src`, `caption` | `ImageArtifactCard` — forward-ready; renders nothing when `src` is absent |

**Specialist sub-agents and their restricted toolsets:**

| Specialist | `agent` key | Tier | Tools |
| --- | --- | --- | --- |
| KG Analyst | `kg_analyst` | `reason` (DeepSeek / Sonnet fallback) | `kg_search`, `kg_stats`, `kg_subgraph`, `chart_kg_distribution`, `chart_kg_growth`, `entities_map`, `kg_query_artifact` |
| Research & RAG | `research` | `reason` | `web_search`, `rag_retrieve` |
| Financial & Simulation | `financial` | `reason` | `compare_entities`, `kg_stats`, `kg_search`, `swarm_status`, `chart_kg_distribution`, `web_search` |
| Report & Viz writer | `report` | `premium` (Claude Opus 4.8) | `compose_report`, `compare_entities`, `chart_kg_distribution`, `chart_kg_growth`, `entities_map`, `kg_search` |

**All available tools (across specialists):**

| Tool | Args | Artifact emitted |
|---|---|---|
| `kg_search` | `query, country?, feedstock?, limit?` | — (observation text) |
| `kg_stats` | — | — |
| `kg_subgraph` | `country?, feedstock?, predicates?, min_confidence?, limit?` | `graph` |
| `chart_kg_distribution` | `dimension: "country"\|"feedstock"\|"predicate"\|"entityType"` | `chart` (bar) |
| `chart_kg_growth` | — | `chart` (line) |
| `entities_map` | `country?, feedstock?, limit?` | `map` |
| `compare_entities` | `country?, feedstock?, limit?` | `table` |
| `kg_query_artifact` | `country?, feedstock?, predicates?` | `code` (Cypher) |
| `rag_retrieve` | `query, k?` | — (passage citations) |
| `swarm_status` | — | — |
| `compose_report` | `title, sections[]` | `report` |
| `web_search` | `query, k?` | — (web citations via DuckDuckGo) |

**Orchestration:** Supervisor (Claude Opus 4.8, temperature 0.0) routes up to `MAX_ROUNDS = 4` specialist runs. Degrades to the single-agent `PlatformAssistant` if the supervisor is unavailable. `WTB_ASSISTANT_ORCHESTRATOR=0` forces single-agent mode globally.

---

### Conversation CRUD / Search Routes

Source: `src/api/conversation_service.py`, `src/agentic_layer/assistant/conversation_store.py`.

Conversations are durable, resumable threads persisted as JSON on disk (default: `data/runtime/conversations/`) or in Redis when `WTB_CONVERSATION_STORE=redis` + `WTB_REDIS_URL` is set. A conversation record is `{id, title, createdAt, updatedAt, pinned, provider, messages: [turn]}` where each turn carries `{role, content, toolSteps, artifacts, citations, agentTrace}`.

**Summary list item** (returned by list/search): `{id, title, createdAt, updatedAt, pinned, provider, messageCount, preview}`. Ordered pinned-first, then most-recently-updated.

#### `GET /api/v1/assistant/conversations`

List conversation summaries. Authentication: `RBAC_ANALYST`.

Query params: `limit` (int, 1–500, default 100).

Response: `{"conversations": [<summary>…]}`.

#### `GET /api/v1/assistant/conversations/search`

Full-text substring search over titles + message bodies. Authentication: `RBAC_ANALYST`. Declared before `{id}` so `search` is not captured as an id.

Query params: `q` (required), `limit` (1–200, default 50).

Response: `{"conversations": [<summary>…], "query": "<q>"}`.

#### `GET /api/v1/assistant/conversations/{id}`

Full conversation (all turns with messages, artifacts, citations, agentTrace) for resume. Authentication: `RBAC_ANALYST`. Returns 404 when the id is unknown.

#### `PATCH /api/v1/assistant/conversations/{id}`

Rename and/or pin a conversation. Authentication: `RBAC_ANALYST`.

Request body: `{"title"?: "<string>", "pinned"?: true|false}`. Returns the updated full conversation record (404 when unknown).

#### `DELETE /api/v1/assistant/conversations/{id}`

Delete a conversation permanently. Authentication: `RBAC_OPERATOR`.

Response: `{"deleted": true|false}`.

---

## 11. MCP

### `GET /api/v1/mcp/health`

MCP server health (Model Context Protocol). The MCP surface itself is mounted via FastMCP at `src/agentic_layer/mcp/server.py` and exposes ~15 deterministic WTB tools. See [api/mcp-tools.md](mcp-tools.md).

---

## 12. Next.js BFF Routes

Browser-facing helpers live in `frontend/src/lib/api/*` and centralise error normalisation. Most BFF routes are 1:1 proxies onto FastAPI:

| BFF route | Proxies / does |
|---|---|
| `GET /api/dashboard` | Returns transformed `DashboardPayload` for the latest/selected run. Empty stub if no run exists. |
| `GET /api/runs` | Calls `GET /api/v1/runs`. Supports `?include=summary` for inline IRR/NPV hydration (fanout capped at 20). |
| `POST /api/runs` | Pass-through to `POST /api/v1/pipeline`. |
| `DELETE /api/runs?runRef=<ref>` / `DELETE /api/runs/[runRef]` | Pass-through to `DELETE /api/v1/runs`. |
| `GET /api/runs/[runRef]/trace` | `GET /api/v1/runs/{run_ref}/trace` |
| `GET /api/runs/[runRef]/semantic-audit` | `GET /api/v1/runs/{run_ref}/semantic-audit` |
| `GET /api/runs/stage-history?limit=` | `GET /api/v1/runs/stage-history` |
| `GET /api/jobs/[jobId]/stream` | SSE pipe of `GET /api/v1/jobs/{job_id}/stream` |
| `GET /api/jobs/[jobId]/events` | `GET /api/v1/jobs/{job_id}/events` |
| `GET /api/pipeline/status` | `GET /api/v1/pipeline/status` |
| `GET /api/pipeline/stream` | SSE pipe of `GET /api/v1/pipeline/stream` (preserves headers + body) |
| `POST /api/pipeline` | `POST /api/v1/pipeline` |
| `POST /api/site/preview` | `POST /api/v1/site/preview` |
| `POST /api/site/runs` | `POST /api/v1/site/runs` |
| `GET /api/site/runs/[runRef]/dashboard` | `GET /api/v1/site/runs/{run_ref}/dashboard` |
| `GET /api/site/runs/[runRef]/artifacts` | `GET /api/v1/site/runs/{run_ref}/artifacts` |
| `POST /api/site/runs/[runRef]/what-if` | `POST /api/v1/site/runs/{run_ref}/what-if` |
| `POST /api/portfolio/optimize` | `POST /api/v1/portfolio/optimize` |
| `POST /api/portfolio/efficient-frontier` | `POST /api/v1/portfolio/efficient-frontier` |
| `POST /api/agentic` | `POST /api/v1/agentic` |
| `GET /api/final-memo?runRef=<ref>` | `GET /api/v1/final-memo` |
| `GET /api/site_scout` | `GET /api/v1/site_scout` |
| `POST /api/site_scout` | `POST /api/v1/site_scout` (`action: "maps_sweep" \| "update_reviews"`) |
| `GET /api/llm-status` | `GET /api/v1/llm-status` (no-store cache) |
| `GET /api/logs?type=&runRef=&lines=` | `GET /api/v1/logs` |
| `GET /api/scenarios` | `GET /api/v1/scenarios` |
| `POST /api/assistant-chat` | SSE passthrough to `POST /api/v1/assistant/chat` |
| `GET /api/assistant-conversations` | `GET /api/v1/assistant/conversations` — conversation summaries |
| `GET /api/assistant-conversations/search` | `GET /api/v1/assistant/conversations/search?q=` — full-text search |
| `GET /api/assistant-conversations/[id]` | `GET /api/v1/assistant/conversations/{id}` — full thread for resume |
| `PATCH /api/assistant-conversations/[id]` | `PATCH /api/v1/assistant/conversations/{id}` — rename / pin |
| `DELETE /api/assistant-conversations/[id]` | `DELETE /api/v1/assistant/conversations/{id}` — delete (operator-gated) |
| `POST /api/chat` | **Custom** — Claude Anthropic SDK with `recalculate_financials` tool; OpenAI fallback; streams text + scenario deltas. |

The chat route is the only BFF endpoint that does not just proxy: it owns the tool-use lifecycle, runs the financial recalculator on the result, and emits scenario deltas to the dashboard store. The assistant-chat BFF is a raw SSE passthrough; the conversation CRUD BFF routes are lightweight proxies with defensive narrowing.

---

## 13. Agentic Subprocess Interfaces

Stable local invocation surfaces (unchanged):

- `python -m src.pipeline_orchestrator`
- `python -m src.agentic_layer.graph.workflow`
- `scripts/run-pipeline.ps1`, `scripts/run-agentic-workflow.ps1`
- `scripts/replay-sitescout.py [--capture-baseline]`
- `scripts/finetune_gatv2.py --min-label-count 50` (cron entrypoint)
- `scripts/train_gatv2.py {synthetic|field_feedback|list|prune}`
- `scripts/kg_visualize.py`

---

## 14. Caveats & Known Gaps

- **Auth is opt-in.** RBAC scaffolding present; default deployment is still unauthenticated. See operations/security.md.
- **FastAPI requires filesystem access.** All artefacts live under `data/scenarios/<slug>/runs/<ref>/`; this is shared between API + worker today.
- **The generic `/api/v1/dashboard` bundle still exists** for legacy frontend surfaces; new clients should prefer `/api/v1/site/runs/{ref}/dashboard`.
- **What-if is deterministic and partial.** It does not rebuild the spatial graph, SiteScout, ALNS, or the tribunal.
- **Cancellation is cooperative.** In-flight subprocesses are not forcibly killed.
- **SSE max duration.** The pipeline stream auto-closes after 30 min (`_PIPELINE_STREAM_MAX_DURATION_SECONDS`).

---

## 15. Complete Endpoint Inventory (current as of 2026-06-16)

54 active routes on `src/api/app.py`. The table is auto-derivable from `grep -E "^@app\." src/api/app.py`.

| Method | Path | RBAC | Purpose |
|---|---|---|---|
| POST | `/api/v1/workflows` | OPERATOR | **Canonical** — run Phase 0 + Gate + Phase 1 + Phase 2 |
| POST | `/api/v1/pipeline` | OPERATOR | Legacy spatial-pipeline launch |
| POST | `/api/v1/site/runs` | OPERATOR | Site-scoped launch (Global Oracle, anchored) |
| POST | `/api/v1/site/preview` | ANALYST | Pre-run site preview + coverage |
| GET | `/api/v1/pipeline/status` | — | Pipeline status snapshot |
| GET | `/api/v1/pipeline/stream` | — | SSE pipeline status |
| GET | `/api/v1/jobs/{job_id}` | — | Academy job snapshot |
| GET | `/api/v1/jobs/{job_id}/events` | — | Job event log |
| GET | `/api/v1/jobs/{job_id}/stream` | — | SSE job events |
| POST | `/api/v1/jobs` | OPERATOR | Queue Academy job |
| POST | `/api/v1/jobs/{job_id}/cancel` | OPERATOR | Cancel Academy job |
| GET | `/api/v1/swarm/insights` | — | Swarm posture + recent cycles (P4) |
| GET | `/api/v1/swarm/telemetry` | — | Mission Control: spend / model-mix / throughput / agent-tree (M5) |
| GET | `/api/v1/swarm/candidates` | — | GeoJSON of KG candidates for the Flow-1 map (B) |
| POST | `/api/v1/swarm/run` | OPERATOR | Start a country-scoped, model-chosen run (409 if active) |
| POST | `/api/v1/swarm/stop` | OPERATOR | Stop the active run (SIGTERM daemon + worker) |
| GET | `/api/v1/swarm/run-status` | — | Daemon/worker liveness + latest posture |
| GET | `/api/v1/swarm/sessions` | — | Run-session ledger: past + active sessions with derived outcomes |
| GET | `/api/v1/kg/graph` | ANALYST | Cross-run KG as `{nodes,links}` for the cockpit Graph tab |
| GET | `/api/v1/kg/stats` | ANALYST | KG headline counts by feedstock/country/predicate/type + growth |
| POST | `/api/v1/assistant/chat` | ANALYST | Multi-agent KG+RAG platform assistant (SSE); supervisor → specialists → synthesis; persists turn to conversation store |
| GET | `/api/v1/assistant/conversations` | ANALYST | List conversation summaries (pinned-first, most-recent) |
| GET | `/api/v1/assistant/conversations/search` | ANALYST | Full-text search over titles + message bodies |
| GET | `/api/v1/assistant/conversations/{id}` | ANALYST | Full conversation (all turns) for resume |
| PATCH | `/api/v1/assistant/conversations/{id}` | ANALYST | Rename and/or pin a conversation |
| DELETE | `/api/v1/assistant/conversations/{id}` | OPERATOR | Delete a conversation permanently |
| GET | `/api/v1/runs` | — | List runs |
| GET | `/api/v1/runs/{run_ref}` | — | Run summary |
| GET | `/api/v1/runs/{run_ref}/trace` | — | Stage timeline |
| GET | `/api/v1/runs/{run_ref}/logs` | — | Tailed logs |
| GET | `/api/v1/runs/{run_ref}/mailbox` | — | Mailbox messages |
| GET | `/api/v1/runs/{run_ref}/semantic-audit` | — | Graphectory audit |
| GET | `/api/v1/runs/stage-history` | — | Paginated stage execution history |
| POST | `/api/v1/runs/{run_ref}/cancel` | OPERATOR | Cooperative cancel |
| PUT | `/api/v1/runs/{run_ref}/candidates/finalize` | OPERATOR | Release `api_callback` Approval Gate |
| DELETE | `/api/v1/runs` | OPERATOR | Delete run dir (`?runRef=`) |
| GET | `/api/v1/site/runs/{run_ref}` | — | Site-scoped run summary |
| GET | `/api/v1/site/runs/{run_ref}/dashboard` | — | Full `SiteDashboardResponse` |
| GET | `/api/v1/site/runs/{run_ref}/trace` | — | Site-scoped trace |
| GET | `/api/v1/site/runs/{run_ref}/logs` | — | Site-scoped logs |
| GET | `/api/v1/site/runs/{run_ref}/artifacts` | — | Artifact catalog |
| POST | `/api/v1/site/runs/{run_ref}/what-if` | ANALYST | Deterministic delta rerun OR Academy full rerun (`fullRerun: true`) |
| GET | `/api/v1/site/runs/{run_ref}/site_scout/stream` | — | SSE SiteScout live candidate feed |
| POST | `/api/v1/portfolio/optimize` | — | Mean-variance / binary-greedy |
| POST | `/api/v1/portfolio/efficient-frontier` | — | Frontier sweep |
| POST | `/api/v1/agentic` | OPERATOR | LangGraph tribunal (manual launch) |
| GET | `/api/v1/final-memo` | — | Signed memo |
| GET | `/api/v1/site_scout` | — | Staged registry for a run |
| POST | `/api/v1/site_scout` | OPERATOR | `maps_sweep` / `update_reviews` |
| POST | `/api/v1/site_scout/entity-override` | OPERATOR | Operator-tier KG entity override |
| GET | `/api/v1/site_scout/entity-overrides` | — | List overrides |
| DELETE | `/api/v1/site_scout/entity-override` | OPERATOR | Remove override |
| POST | `/api/v1/field-feedback` | ANALYST | RLAIF label intake |
| GET | `/api/v1/providers/health` | — | Provider readiness (maps, RAG) |
| GET | `/api/v1/llm-status` | — | LLM provider + fallback status |
| POST | `/api/v1/llm-status` | ANALYST | Persist provider status event |
| GET | `/api/v1/scenarios` | — | Scenario catalog |
| GET | `/api/v1/presets` | — | Alias of `/scenarios` |
| GET | `/api/v1/dashboard` | — | Raw run dashboard bundle |
| GET | `/api/v1/dashboard/typed` | — | Typed variant |
| GET | `/api/v1/logs` | — | Top-level log tail |
| GET | `/api/v1/mcp/health` | — | MCP server health |
| POST | `/api/v1/chat` | ANALYST | Streamed chat |

---

**Related Reading**

- [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md) — workflow surface internals
- [Streaming Surface](../technical/streaming-surface.md) — SSE contract + polling fallback
- [Portfolio Optimisation](../technical/portfolio-optimization.md) — Solver internals
- [Knowledge Graph](../technical/knowledge-graph.md) — Entity resolution + override priority
- [MCP Tools Reference](mcp-tools.md) — MCP tools and auth
- [Environment Variables](../operations/environment-variables.md) — Every feature flag
