# Streaming Surface (Server-Sent Events)

**Last Updated:** 2026-05-21
**Roadmap:** Step 16 / Roadmap 5.1 (signed off in phase-15-entity-resolution.md and prior).
**Source files:** [src/api/app.py](../../src/api/app.py) (`stream_pipeline_status`, `stream_job_events`, `stream_site_scout`); [frontend/src/hooks/usePipelineStatusStream.ts](../../frontend/src/hooks/usePipelineStatusStream.ts); [frontend/src/hooks/useJobStream.ts](../../frontend/src/hooks/useJobStream.ts).

## Purpose

The Decision Room and Run Monitor previously polled `/api/v1/pipeline/status` every 3 seconds. That created three operational problems:

1. Steady-state cost — most polls return an identical snapshot.
2. UX latency — state transitions (stage flips, progress jumps) lag the poll cadence.
3. Failure muddle — distinguishing "still running" from "polling broken" was awkward.

The streaming surface solves all three by promoting status into an event stream, while preserving the polling endpoints as a fallback the browser can drop down to automatically.

## Streams

| Stream | Path | Lifetime | Source |
|---|---|---|---|
| Pipeline status | `GET /api/v1/pipeline/stream` | Until terminal state or 30 min timeout | `get_pipeline_status(CITY_SLUG)` |
| Job events | `GET /api/v1/jobs/{job_id}/stream` | Until terminal job state | Academy event log |
| SiteScout live feed | `GET /api/v1/site/runs/{run_ref}/site_scout/stream` | Until candidate registry status leaves `running` | NDJSON sidecar at `<run>/04_agentic/maps_candidate_registry.ndjson` |

All three are exposed via the BFF (`/api/pipeline/stream`, `/api/jobs/[jobId]/stream`, `/api/site/runs/[runRef]/site_scout/stream`) which pipes the headers and body unchanged.

## Pipeline Stream Contract

```text
event: status
data: {"state":"running","stage":"Sub-Phase 1.3: Neural Graph Attention (GATv2)","progress":75}

event: heartbeat
data: {"ts":12345.678}

event: status
data: {"state":"completed","stage":"completed","progress":100}

event: complete
data: {"state":"completed","stage":"completed","progress":100}
```

### Event semantics

- **`status`** — emitted (a) immediately on connect, so the client has the current snapshot without waiting; (b) whenever the `(state, stage, progress)` triple changes. The triple is the minimum the dashboard rebinds on, so finer changes would be wasted network events.
- **`heartbeat`** — every `_PIPELINE_STREAM_HEARTBEAT_EVERY = 10` poll intervals (~10 s). Keeps idle reverse proxies and load balancers from dropping the connection.
- **`complete`** — final event after the pipeline reaches `idle` / `completed` / `failed` / `cancelled`. The server emits the terminal status snapshot, then `complete`, then closes.
- **`timeout`** — emitted if the stream stays open longer than `_PIPELINE_STREAM_MAX_DURATION_SECONDS = 1800` (30 min). The server then closes the stream. Clients should reconnect or fall back to polling.

### Server-side details

The endpoint reads the run status from disk every `_PIPELINE_STREAM_POLL_INTERVAL_SECONDS = 1.0` seconds. The `(state, stage, progress)` dedup key is computed inside `_pipeline_snapshot_key(snapshot)`. Disk errors are caught and emitted as `{"state":"error","stage":<exc>,"progress":null}` so a transient I/O failure does not kill the stream.

Tunables are module-level so tests can monkeypatch them to short values without rebuilding the endpoint.

## Client Patterns

### Reference hook — `usePipelineStatusStream`

The hook connects via the BFF, normalises events into `{status, transport, error, connected}`, and **falls back to polling on `EventSource` error** without losing in-flight UI state. Polling cadence is 3 s; once SSE reconnects, the hook flips back. `transport: 'sse' | 'polling' | 'idle'` is exposed so the UI can show a "Live" badge that goes amber on degraded transport.

### Reconnection

- The browser will not auto-reconnect once the server emits `complete` or `timeout`. The hook treats those as explicit terminal signals.
- On any other disconnect (TCP reset, proxy timeout), the EventSource client retries with native exponential backoff. The hook also runs an independent polling probe so the UI stays current even if SSE has stalled.

### Job and SiteScout streams

The job stream emits events of type `queued | running | completed | failed | cancelled`. The SiteScout stream emits one JSON payload per candidate as they are appended to the NDJSON sidecar (Phase 9 / G-15). Both use the same fallback pattern — `useJobStream` and the live-candidate hook automatically fall back to polling the snapshot endpoints if SSE is unavailable.

## Operational Notes

- **Max duration cap** — the pipeline stream auto-closes after 30 min so a stuck pipeline cannot keep a client connection open indefinitely.
- **No request body** — these are all GET; no auth body, no SSE keepalive headers required beyond the framework defaults (`sse-starlette` `EventSourceResponse`).
- **Reverse proxies** — heartbeat at 10 s is conservative for most proxies. If you deploy behind a proxy with a shorter idle timeout (e.g. `nginx` default 60 s read timeout is fine, but some CDNs are stricter), tune `_PIPELINE_STREAM_HEARTBEAT_EVERY` down accordingly.
- **CORS** — the FastAPI app's CORS middleware accepts the BFF origin in dev (`http://localhost:3077`). In production the BFF is same-origin so this does not surface.

## When to use SSE vs polling

| Situation | Recommendation |
|---|---|
| In-browser dashboards | SSE (with polling fallback) — the reference hook |
| Headless / CLI clients | Polling — simpler, no `EventSource` dependency |
| Long-poll integrations | Polling — set a long `lines=` and treat the response as a frame |
| MCP / external systems | The MCP server exposes deterministic read tools rather than SSE; use those instead of streaming |

## See Also

- [API Reference §1 — Pipeline & Real-Time Status](../api/api-reference.md#1-pipeline--real-time-status)
- [API Reference §2 — Site (Global Oracle) Surface](../api/api-reference.md#2-site-global-oracle-surface) — the SiteScout live feed
- [Pipeline Stages Deep Dive](pipeline-stages.md) — the events SSE surfaces map onto
- [Operator Workflows](../workflows/operator-workflows.md) — how operators experience the live indicators
