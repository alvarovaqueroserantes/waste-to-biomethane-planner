# Observability

**Last Updated:** 2026-05-25

## Log Files

Each run exposes log state at multiple levels:

Run-local **structured** workflow telemetry (2026-05-25 addition):

```text
data/scenarios/<city_slug>/runs/<run_ref>/logs/workflow.jsonl   ← JSON Lines, jq/Loki-parseable
```

Events: `workflow.started`, `phase.started`, `phase.completed`, `phase.failed`, `workflow.completed`, `workflow.failed`. Tail this file for the canonical lifecycle view. See [Streaming Surface](../technical/streaming-surface.md) for the SSE consumer.

Run-local text logs (legacy + complementary):

```text
data/scenarios/<city_slug>/runs/<run_ref>/logs/pipeline.log
data/scenarios/<city_slug>/runs/<run_ref>/logs/sitescout.log
data/scenarios/<city_slug>/runs/<run_ref>/logs/tribunal.log
```

Deliverable-batch logs (since Deliverable 4):

```text
logs/<deliverable_slug>/<run_name>.log         ← runner-script tee of pipeline_orchestrator
```

Top-level detached-process logs:

```text
data/.pipeline_last_run.log
data/.sitescout_last_run.log
data/.tribunal_last_run.log
```

FastAPI resolves run-local logs first when `runRef` is provided.

## Run Status And Manifests

Primary observability files:

- `manifests/run_status.json`
- `manifests/run_manifest.json`
- `manifests/artifact_manifest.json`
- `manifests/benchmark_metrics.json`
- scenario-level `city_manifest.json`

Anchored runs now additionally persist:

- `scenario_id`
- `anchor_site`
- `anchor_label`
- `anchor_radius_km`
- `provider_overrides`
- `operatingProfile`
- `coverageAssessment`
- site `source_type` and `source_value`

## Structured Trace Surface

FastAPI now exposes structured trace state through:

- `GET /api/v1/runs/{run_ref}`
- `GET /api/v1/runs/{run_ref}/trace`
- `GET /api/v1/runs/{run_ref}/logs`
- `GET /api/v1/site/runs/{run_ref}`
- `GET /api/v1/site/runs/{run_ref}/trace`
- `GET /api/v1/site/runs/{run_ref}/logs`
- `GET /api/v1/site/runs/{run_ref}/dashboard`

The trace payload currently includes:

- run state
- current stage
- progress
- timestamps
- scenario id
- mode
- anchor radius
- candidate counts
- tribunal status
- stage telemetry
- resolved log paths

## Telemetry

`src/config/performance.py` still provides:

- stage duration recording
- memory snapshots
- ETA estimation
- bottleneck summaries
- terminal progress rendering

`artifact_manifest.json` remains the main structured telemetry artifact.

New transition telemetry:

- Academy job snapshots under `data/runtime/academy/jobs`
- Academy job event streams under `data/runtime/academy/events`
- run mailboxes under `data/runtime/academy/mailboxes`
- Academy worker lease/start/complete/fail events in the same job event stream
- Topaz model-routing audit log under `data/runtime/topaz/llm_calls.jsonl`
- Halo `dag_manifest` embedded in `manifests/artifact_manifest.json`
- policy decisions returned from launch APIs and supported as run-local `04_agentic/policy_decisions.json`
- Graphectory semantic audit via `GET /api/v1/runs/{run_ref}/semantic-audit`

## UI-Facing Surfaces

The simplified UI now uses observability in a clearer way:

- `/` shows high-level platform status and latest-run context
- `/site` shows provenance, provider degradation messages, and stage ribbons for the current anchored run
- `/runs` is the main inspection page for trace and embedded logs

Provider health is now also exposed through the backend dashboard `discovery.providerHealth` section and the transformed frontend provenance/SiteScout summaries.

## Site Support Tiers

The anchored PoC now emits explicit support tiers for arbitrary coordinates:

- `full_supported`
- `degraded_supported`
- `physical_only`

These are derived from four coverage dimensions:

- `physicalCoverage`
- `discoveryCoverage`
- `knowledgeCoverage`
- `commercialCoverage`

The current implementation also surfaces degradation codes such as:

- `GEO_UNSUPPORTED_COMMERCIAL`
- `MAPS_PROVIDER_UNAVAILABLE`
- `RAG_EXTRAPOLATION_ONLY`

These appear in the site preview and the run dashboard so operators can see when an anchored run is relying on transferred knowledge or a global default operating profile.

## What Is Not Present

Still missing:

- external metrics backend
- distributed tracing backend
- Prometheus/OpenTelemetry integration
- centralized log aggregation
- alerting rules
- complete worker heartbeat and lease telemetry

Observability remains file-based and API-polled in this phase.
