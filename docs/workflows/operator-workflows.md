# Workflows

**Last Updated:** 2026-05-25

## General Flow

The active operator experience is organised around four route surfaces:

- `Command Center` (`/`) — landing, active run, recent runs.
- `Decision Room` (`/site`) — Global Oracle workflow + Portfolio Cockpit (`/site?mode=portfolio`).
- `Run Monitor` (`/runs`) — DataTable, stage timeline, multi-source log tail.
- `Portfolio` (`/portfolio` → permanent redirect to `/site?mode=portfolio`).

For the real-time event streams that drive the UI live indicators, see [Streaming Surface](../technical/streaming-surface.md). For the Portfolio Cockpit see [Portfolio Optimisation](../technical/portfolio-optimization.md). For the multi-run consensus see [Tribunal Ensemble](../technical/tribunal-ensemble.md). For the canonical orchestrator that fronts all paths: [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md).

## Unified workflow path (canonical)

```text
POST /api/v1/workflows  { anchorSite, discovery, approval, tribunal?, dryRun? }
   │
   ▼
SpatialIntelligenceWorkflow.execute()
   │
   ├── Phase 0 — DiscoveryOrchestrator                (skippable: useExistingRegistry)
   ├── Approval Gate                                    (auto / manifest / interactive_cli / api_callback)
   ├── IF dryRun: return                                (cost-estimation flow)
   ├── Phase 1 — SpatialIntelligencePipeline
   │     1.1A → 1.1B → 1.2 → 1.3 → [Circuit Breaker] → 1.4 → 1.5 → 1.6
   └── Phase 2 — TribunalOrchestrator                  (opt-in)
   │
   ▼
Synchronous JSON response with WorkflowResult.toSummary() + policyDecisions
   • Operator UI consumes the result + the workflow.jsonl stream for live updates.
```

For deliverable batches (Deliverable 4 model), the runner script invokes the CLI form (`python -m src.pipeline_orchestrator …`) once per anchor and tees logs to `logs/<deliverable_slug>/`.

## Pipeline Workflow

```text
Operator action
   -> POST /api/pipeline
   -> FastAPI normalizes ScenarioRequest
   -> Bounded-Agentic launch policy
   -> python -m src.pipeline_orchestrator
   -> run manifests + logs + artifacts
   -> GET /api/dashboard or /api/runs
```

Launch sources currently implemented:

- `scripts/run-pipeline.ps1`
- direct CLI invocation
- `POST /api/pipeline`
- LangGraph `PipelineRunner`
- Academy job contract through `POST /api/v1/jobs`

The Academy job path queues job metadata and events. With `WTB_EXECUTION_BACKEND=academy`, existing operator routes enqueue pipeline/SiteScout/tribunal jobs for `python -m src.runtime.academy.worker`; otherwise they execute through the compatibility local subprocess path.

## Command Center Workflow

```text
/
   -> GET /api/runs
   -> GET /api/llm-status
   -> GET /api/scenarios
   -> choose Fixed Plant Analysis or inspect Region-Based Discovery availability
   -> select recent run and open /site
   -> navigate to /runs for run monitoring
```

This page is a platform portrait and navigation surface, not a separate execution workflow. New anchored work starts in `/site`.

## Specific Location Workflow (Global Oracle)

```text
/site
   -> GET /api/scenarios (populate catalog)
   -> GET /api/runs (active run selector)
   -> seed anchor label / lat / lon / radius
   -> selected activeRunRef drives dashboard, trace, artifacts, semantic audit, and map payload
   -> POST /api/site/preview (Scout/RAG discoveryPlan)
   -> POST /api/site/runs { action: "maps_sweep", ... }
      -> initializes Draft Run directory (manifests/, 04_agentic/)
      -> starts SiteScout background task
   -> poll job events when jobId exists, otherwise poll runRef-scoped SiteScout/trace/dashboard endpoints
   -> POST /api/site_scout { action: "update_reviews" } (human-in-the-loop approval)
   -> POST /api/site/runs { sourceRunRef, ... } (math pipeline attachment)
      -> reuses Draft Run ID and approved candidate registry
   -> GET /api/site/runs/{runRef}/dashboard (full selected-run financial/spatial dashboard)
   -> POST /api/site/runs/{runRef}/what-if (fast selected-run micro-simulation)
   -> POST /api/agentic { runRef } (launch Tribunal audit)
   -> GET /api/runs/{runRef}/semantic-audit (Graphectory semantic audit)
```

This is the stabilized **Global Oracle** path:

1. **Step 1: AI Discovery**: Operator selects a site anchor. Backend initializes a **Draft Run** folder and triggers SiteScout.
2. **Step 2: Staged Review**: SiteScout finds candidates; operator approves/rejects them in the "Decision Room".
3. **Step 3: Math Pipeline**: Operator launches the math pipeline using the `sourceRunRef`. The orchestrator **attaches** to the existing run folder, promoting only approved candidates into the optimizer.
4. **Step 4: AI Tribunal**: After math completion, the operator triggers the Tribunal audit for that specific run.

Every visible `/site` component is scoped to the selected run. Changing the active run refreshes the dashboard, map payload, candidates, optimization board, trace stages, job events, semantic audit, artifacts, and narrative surfaces together.

## SiteScout Workflow

```text
Anchored coordinate
   -> Scout/RAG discoveryPlan
   -> coordinate-derived target bbox
   -> Google Places discovery
   -> Brave Search evidence
   -> DDGS fallback when needed
   -> optional Client inventory fallback only when explicitly enabled
   -> write 02_interim/dynamic_poi_registry.json
   -> write 04_agentic/maps_candidate_registry.json for staged review
```

The current implementation separates:

- optimizer-visible canonical supply in `poi_registry.json`
- run-scoped dynamic discovery context in `dynamic_poi_registry.json`
- staged human-review candidates in `maps_candidate_registry.json`

Approved candidates only affect the next rerun.

## Tribunal Workflow

```text
Selected run
   -> POST /api/agentic { runRef }
   -> Bounded-Agentic tribunal-start policy
   -> LangGraph workflow
   -> write 04_agentic/*
   -> write logs/tribunal.log for that run
   -> optional Graphectory semantic audit read
   -> /site and /runs read updated verdict + trace state
```

The tribunal is no longer treated as a separate primary destination in the product navigation. It is an action attached to a run.

## Runs Workflow

```text
/runs
   -> GET /api/runs                              (catalog)
   -> EventSource /api/pipeline/stream           (live status — SSE)
        fallback poll /api/pipeline/status        (every 3 s)
   -> GET /api/runs/{runRef}/trace               (stage timeline)
   -> GET /api/logs?type=pipeline&runRef=<run>   (live tail via LogViewer)
   -> GET /api/logs?type=sitescout&runRef=<run>
   -> GET /api/logs?type=tribunal&runRef=<run>
   -> GET /api/runs/{runRef}/semantic-audit
   -> DELETE /api/runs?runRef=<run>              (with confirm dialog)
```

This page is the observability surface for:

- Run inventory (DataTable with bulk select)
- Stage telemetry + ETAs
- Tribunal status + verdict pill
- SiteScout status + live candidate ticker (SSE)
- Embedded multi-source log tail (LogViewer.tsx)
- Stage history (paginated)

## Portfolio Workflow

```text
Operator assembles anchor projections (≥ 2)
   -> POST /api/portfolio/optimize
        body: { anchor_projections | sweep_payload, budget, risk_aversion, solver }
   -> POST /api/portfolio/efficient-frontier
        body: { …, frontier_grid: log-spaced λ values }
   -> /site?mode=portfolio renders:
        PortfolioConfigPanel  (inputs)
        EfficientFrontier     (curve + per-point solver_used badge)
        AllocationChart       (pie + bar)
   -> persist_to_run optional → <run>/04_agentic/portfolio_optimization.json
```

Solver flow: mean-variance via scipy SLSQP; on infeasibility, automatic fallback to binary greedy; `solver_used` exposed per point. See [Portfolio Optimisation](../technical/portfolio-optimization.md).

## Tribunal Ensemble Workflow (Optional)

When `WTB_TRIBUNAL_ENSEMBLE_RUNS=N` (N ≥ 2):

```text
POST /api/agentic { runRef }
   -> for i in 0..N-1:
        run debate_orchestrator with temperature = 0.10 + 0.15*i (cap 1.0)
        each run: CFO + Risk + Constitutional Critic (TR1–TR4)
   -> aggregate via tribunal_consensus:
        weighted majority (1.0 + 0.25 if internal consensus)
        sticky-HALT tie-break on P10_ROI_NEGATIVE / P10_LOSS_POSSIBLE
        emit CONSENSUS_DISAGREEMENT_HIGH on variance
   -> narrative_agent reads all N transcripts + aggregated verdict
   -> emit cache/training/node_labels.ndjson  (idempotent verdict labels)
```

See [Tribunal Ensemble](../technical/tribunal-ensemble.md).
