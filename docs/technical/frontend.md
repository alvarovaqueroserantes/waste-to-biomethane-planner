# Frontend

**Last Updated:** 2026-06-17
**Dev port:** **3077** (`npm run dev -- --port 3077`). Override at the command line or via `PORT`. The Playwright config defaults to 3077; `.env.example` documents `WTB_E2E_PORT=3077`.

For the comprehensive capabilities reference see [Technical & Visual Capabilities](capabilities.md).

## Scope

The frontend under `frontend/` is a run-native operator shell for launching, inspecting, and explaining backend runs. It does not reimplement orchestration logic — it presents FastAPI / BFF run contracts, artifacts, maps, staged discovery, optimization state, tribunal verdicts, and portfolio allocations in a cohesive product surface.

## Primary Route Surface

| Route | Purpose |
|---|---|
| `/` | Command Center landing — platform portrait, active run summary, recent runs, workflow entry. |
| `/site` | Canonical run-native **Decision Room** (`site-v2` shell). Supports `?mode=portfolio` for the Portfolio Cockpit. |
| `/runs` | Run monitor — DataTable of all runs, stage timeline, live log viewer with multi-source tail. |
| `/portfolio` | Permanent redirect → `/site?mode=portfolio`. |
| `/swarm` | **Autonomous Feedstock Swarm cockpit** — five-tab surface (see §Swarm Surface below). |
| `/legacy/*` | Pre-refactor parity shell, retained behind `NEXT_PUBLIC_INFINRG_REFACTOR=0`. To be removed in Slice 14. |

Legacy compat redirects: `/cockpit`, `/chat`, `/tribunal`, `/region_a-mill` → `/site`.

## Swarm Surface (`/swarm`)

The `/swarm` route mounts `SwarmSurface.tsx`, a five-tab shell for the Autonomous Feedstock Swarm. Tab state is controlled (a single `useState`) so the Assistant's entity-citation chips can deep-link to the Graph tab programmatically.

| Tab | Icon | Component | Purpose |
|---|---|---|---|
| **Map** | MapIcon | `SwarmMap` (dynamic, `ssr: false`) | Flow-1 world map of every discovered KG candidate + `SwarmRunControl` (country checklist, Claude/DeepSeek toggle, start/stop). Primary/default tab. |
| **Monitor** | Gauge | `MonitorPanel` | Unified **Live \| History** surface replacing the former "Insights" + "Mission Control" tabs. |
| **Graph** | Network | `SwarmGraphPanel` (dynamic, `ssr: false`) | WebGL force-directed view of the cross-run KG via `react-force-graph-2d`. |
| **Report** | FileText | `SwarmReportPanel` | Operator run report (unchanged from prior surface). |
| **Assistant** | Sparkles | `SwarmAssistantPanel` | Streaming agentic chat over the platform + KG. |

Both `SwarmMap` and `SwarmGraphPanel` carry large canvas/WebGL dependencies and are code-split via `next/dynamic` (`ssr: false`) so they do not land in the `/swarm` initial payload.

### Monitor tab (`MonitorPanel.tsx`)

The Monitor tab replaces the separate "Insights" and "Mission Control" tabs with a single understandable surface. A **Live | History** segmented control switches views:

**Live view** (`LiveView`) — shows what the swarm is doing right now:

- **Hero status card** — posture (off/shadow/live-spending), mode, countries (from the active session ledger, falling back to telemetry posture), provider, elapsed time, daemon PID, worker PIDs, and an inline **Stop run** button with confirmation dialog.
- **No-spend banner** — highlighted when the swarm is in shadow mode or off, so operators cannot accidentally mistake a shadow run for a real spend.
- **Plain-language throughput strip** — five tooltip-explained metrics: cycles, regions walked, desks run, KG entities, LLM calls.
- **Simplified spend** — rendered by `SpendPanel` (moved under `components/swarm/monitor/`).
- **Latest cycle** — the most recent `SwarmCycleCard`. Empty state prompts to start a run from the Map tab.
- **Advanced** (collapsible, hidden by default) — `ModelMixPanel` + `AgentTreePanel`; keeps the depth visible without cluttering the primary view.

**History view** (`HistoryView`) — past and active run sessions, newest first:

- `DataTable` of `SwarmSession` rows (started, status, duration, countries, provider, mode, cycles, regions, candidates, USD).
- Each row is expandable to its in-window `SwarmCycleCard` cards (time-windowed from the cycle feed).
- Falls back to the raw cycle history feed when no session records exist yet (`HistoryCycleFallback`).
- The session data comes from `useSwarmSessions` (BFF `app/api/swarm-sessions` → `GET /api/v1/swarm/sessions`).

**Run-session ledger (`src/runtime/swarm/sessions.py`)** — the backing store for the History view. Append-only `data/runtime/swarm/sessions.jsonl` stores `start` / `stop` events folded by `sessionId`. Derived outcomes (duration, cycles, regionsCovered, usdSpent, candidatesDiscovered) are computed at read time by joining the cycle stream + budget snapshots within each session's time window. `record_session_start` / `record_session_stop` are called by `swarm_service` at launch/stop. `GET /api/v1/swarm/sessions` exposes `{sessions[], count}` with `daemon_alive` used to determine whether the newest open session is `running` vs `ended`.

### Graph tab (`SwarmGraphPanel.tsx`)

A live WebGL force-graph of the cross-run Knowledge Graph, designed to read as a **connected, explorable network** rather than scattered points (KG edges are sparse — only four predicates — so most entities are isolated). It organises nodes into clusters and makes the real relationships vivid. The pure structure engine is `lib/swarm/kgGraphModel.ts`; predicate colors/labels are centralised in `lib/swarm/predicates.ts`; subcomponents live under `components/swarm/graph/`.

**Structure — clusters + hull territories.** A clustering force (`d3-force-cluster-3d`, matched to react-force-graph's `d3-force-3d` engine) pulls same-group nodes toward a deterministic per-group center; labeled translucent **convex-hull territories** (`d3-polygon` `polygonHull`, drawn in `onRenderFramePre`) enclose each group. A **Group-by** segmented control re-forms the territories live by **Country · Region · Feedstock · Industry**. An optional **"Connect groups"** toggle overlays synthetic Country/Region/Feedstock **hub nodes + membership links** (`synthesizeHubs`, sentinel predicate `MEMBER_OF`, styled as thin dashed secondary edges) for a fully-connected, zero-orphan Bloom-like graph.

**Relationships — vivid + explorable.**

- **Neighbor focus** — hover/click highlights a node's relationships + neighbours via `nodeCanvasObject`; non-highlighted nodes/links dim (`DIM_ALPHA`). O(1) lookup via `buildAdjacency`.
- **Flowing directional edges** — `linkDirectionalParticles` flow along edges (boosted on highlight), curved arcs so parallel relations don't overlap, per-predicate color + a legend.
- **Click-to-expand** — double-click (or the detail card's "Expand neighbourhood") fetches a node's ego net (`fetchKgNeighbors` → `GET /api/v1/kg/graph?focus=<id>&depth=N`) and **merges** it into the live graph additively (de-duped by id / `linkKey`).
- **Growth replay** — `GrowthTimeline` scrubs/animates a `firstSeenRun` playhead; `nodeVisibility`/`linkVisibility` mask the graph so the KG fills in run-by-run (positions stay fixed — masking, not re-layout).

Server-side filter knobs (the "different assumptions") remain in the control rail: feedstock chips (color legend, shared `feedstockColors.ts`), country chips, the four relation toggles, a min-confidence slider, "grown since run", and a node cap (500 / 1500 default / 5000 / 10000, degree-ranked before truncation). Plus headline KPIs + a pure-SVG growth sparkline, a truncation banner, and the node detail card (feedstock/country/type/industry/degree/volume/scores/runs + Google Maps + Expand). Nodes are sized by degree (sqrt-scaled), colored by feedstock.

Data flows through `useKgGraph` (BFF `app/api/kg-graph` → `GET /api/v1/kg/graph`) and `useKgStats` (→ `GET /api/v1/kg/stats`). The graph data object identity is stabilized with `useMemo` so the simulation does not re-seed on unrelated re-renders; tuning constants (`CLUSTER_STRENGTH`, `HULL_*`, `DIM_ALPHA`, `HUB_DEGREE`) are named at the top of `SwarmGraphPanel.tsx`.

### Assistant tab (`SwarmAssistantPanel.tsx`)

A persistent, multi-agent conversational surface over the platform + KG. Source files: `components/swarm/SwarmAssistantPanel.tsx`, `components/swarm/assistant/` (sidebar + artifact renderers), `hooks/useAssistantChat.ts`, `hooks/useConversations.ts`, `lib/api/assistant.ts`, `lib/api/conversations.ts`, `lib/swarm/exportConversation.ts`.

**Layout:** two-column card (`h-[calc(100vh-220px)]`, min 480 px). Left column: `ConversationSidebar` (fixed 280 px on `md+`; `Sheet` drawer on mobile). Right column: chat (header + thread + composer).

**Conversation sidebar (`ConversationSidebar.tsx`):**

- Lists conversations ordered pinned-first, then most-recently-updated. Each row shows title, last-message preview, relative time (`just now` / `5m` / `3h` / `2d` / date), and message count.
- Per-row actions revealed on hover/focus-within: **pin toggle**, **rename** (Radix Dialog with an Input), **delete** (`ConfirmDialog`, destructive tone).
- **Search box** (Input with search icon) performs live full-text search via `useConversations` → `searchConversations` → `GET /api/assistant-conversations/search`.
- **New chat** button resets the thread and clears the URL `?c=` parameter.
- Loading state: 6 skeleton rows. Error state: non-fatal alert banner.
- Driven by `useConversations` hook (polling / on-demand refresh; exposes `rename`, `togglePin`, `remove`).

**Resume-on-reload:** the active conversation id is stored in the URL as `?c=<id>` via `nuqs` `useQueryState`. On mount, `useAssistantChat` reads `initialConversationId` from the URL, calls `GET /api/assistant-conversations/<id>`, and rehydrates the full thread (messages, tool steps, artifacts, citations, agent trace). The `conversation` SSE frame updates the URL on a new turn.

**Composer:**

- Textarea (Enter = send, Shift+Enter = newline); four suggested-prompt chips on an empty thread.
- **Provider toggle** (Claude · DeepSeek · **Auto** — recommended): `Auto` is the default, tiers DeepSeek for cheap specialists and Claude Opus for the supervisor + premium synthesis. Disabled while streaming.
- Stop button (Square icon) aborts the in-flight SSE stream.

**Agent-orchestration timeline (`ToolStepTimeline`):**

Tool steps are grouped under the specialist that ran them. Each group shows the specialist label (e.g. `KG Analyst`) and a model badge (e.g. `DeepSeek (deepseek-reasoner)`). Steps with no agent (single-agent fallback) render as an unlabeled group. Each step row shows `tool_name(arg=val, …)` and is collapsible to reveal the tool summary. Running steps pulse a green dot. Group boundaries are drawn from the `agent_start` / `agent_end` SSE events persisted in `agentTrace`.

**Artifact cards — rendered inline above the prose answer:**

| Artifact type | Renderer | Export |
| --- | --- | --- |
| `chart` | `ChartCard` — CSS bar chart or pure SVG line chart from real KG counts; no chart lib | — |
| `graph` | `GraphCard` — shared `KgForceGraph` mini-view (280 px height) | — |
| `report` | `ReportCard` — `react-markdown` + `remark-gfm` sections + copy-to-clipboard | — |
| `map` | `MapArtifactCard` — MapLibre mini-map (`KgMiniMap`, `ssr: false`); feedstock-color pins + legend | PNG (via `map.getCanvas().toDataURL`), PDF (`jspdf`) |
| `table` | `TableArtifactCard` — sortable `DataTable` with numeric right-alignment + thousands formatting | CSV (`lib/exportCsv`) |
| `code` | `CodeArtifactCard` — syntax-highlighted (`react-syntax-highlighter` PrismLight, lazy); brand-green theme; languages: cypher/sql/python/json/bash/js; copy button; plain fallback for html2canvas | — |
| `image` | `ImageArtifactCard` — forward-ready `<img>`; renders nothing when `src` is absent | — |

**Whole-conversation export (`ConversationExportMenu`):**

- **Markdown** — `exportConversationMarkdown` (`lib/swarm/exportConversation.ts`) assembles a portable `.md` document: title + timestamp header, turn-by-turn (role heading, tool steps, artifact manifest, prose, citations). Pure (no DOM/deps); unit-testable.
- **PDF** — `exportConversationPdf` (lazy `jspdf`); paginated flowing text (A4 portrait); brand-green title, gray metadata, per-turn sections. Visible in the header when the thread is non-empty.

**Prose answer and citations:**

- Streamed as `token` chunks; cursor blink while streaming; `react-markdown` with GFM.
- **Citations row** — entity chips (brand-green, Network icon) call `onOpenGraph?.()` → `setTab('graph')` in `SwarmSurface` (cross-tab deep-link to the Graph tab). Passage chips (neutral, FileText icon) are non-navigational labels.

**State management:** `useAssistantChat` owns the thread (`AssistantThreadMessage[]`), the provider toggle, the `conversationId` (URL-synced), the `loadConversation` / `newConversation` actions, and the SSE abort controller. `useConversations` owns the sidebar list with search debounce.

## Stack

- **Runtime.** Next.js 15.5, React 19, TypeScript 6 (`frontend/package.json`: `^15.5.19`, `^19.2.7`, `^6.0.3`).
- **State.** Zustand 4.5 with Immer middleware; TanStack Query 5 for server state.
- **Maps.** MapLibre 5.24 + Deck.gl 9.3 + react-map-gl 8.1; PMTiles 4.3 + Protomaps basemaps 5.6.
- **UI.** Radix UI + Tailwind 4.3 + `class-variance-authority`; lucide-react icons; Inter / Inter Tight / JetBrains Mono fonts.
- **Forms.** react-hook-form 7.53 + zod 4.4.
- **Charts / motion.** reactflow 11.11, framer-motion 12.40.
- **Markdown / export.** react-markdown 10 + remark-gfm 4; jsPDF 4.2 + html2canvas 1.4; xlsx 0.18.
- **LLM.** `@anthropic-ai/sdk` 0.90 in the chat BFF route (Claude → OpenAI fallover).
- **Testing.** Vitest 4.1 + Testing Library 16 + jsdom 29; Playwright 1.60 for E2E.

## App Router Structure

```text
frontend/src/app/
  layout.tsx                 Fonts + AppProviders + dark-mode theme injection
  page.tsx                   Command Center landing
  loading.tsx, error.tsx, not-found.tsx
  globals.css, favicon.ico, fonts/

  site/page.tsx              Decision Room shell (SSR=false)
  runs/page.tsx              Run monitor
  portfolio/page.tsx         permanentRedirect('/site?mode=portfolio')
  legacy/*                   Pre-refactor parity shell

  api/                       BFF routes — see API Reference §12
    pipeline/route.ts                /api/pipeline                  POST
    pipeline/status/route.ts          /api/pipeline/status           GET
    pipeline/stream/route.ts          /api/pipeline/stream           SSE
    runs/route.ts                     /api/runs                      GET/POST/DELETE
    runs/[runRef]/route.ts            /api/runs/[runRef]             DELETE
    runs/[runRef]/trace/route.ts      /api/runs/[runRef]/trace       GET
    runs/[runRef]/semantic-audit/...  /api/runs/[runRef]/semantic-audit GET
    runs/stage-history/route.ts       /api/runs/stage-history        GET
    jobs/[jobId]/stream/route.ts      /api/jobs/[jobId]/stream       SSE
    jobs/[jobId]/events/route.ts      /api/jobs/[jobId]/events       GET
    site/preview/route.ts             /api/site/preview              POST
    site/runs/route.ts                /api/site/runs                 POST
    site/runs/[runRef]/dashboard/...  /api/site/runs/.../dashboard   GET
    site/runs/[runRef]/artifacts/...  /api/site/runs/.../artifacts   GET
    site/runs/[runRef]/what-if/...    /api/site/runs/.../what-if     POST
    portfolio/optimize/route.ts       /api/portfolio/optimize        POST
    portfolio/efficient-frontier/...  /api/portfolio/efficient-frontier POST
    agentic/route.ts                  /api/agentic                   POST
    final-memo/route.ts               /api/final-memo                GET
    site_scout/route.ts               /api/site_scout                GET/POST
    chat/route.ts                     /api/chat                      POST (Claude + OpenAI fallover)
    dashboard/route.ts                /api/dashboard                 GET
    scenarios/route.ts                /api/scenarios                 GET
    llm-status/route.ts               /api/llm-status                GET
    logs/route.ts                     /api/logs                      GET
```

See [API Reference §12 — Next.js BFF Routes](../api/api-reference.md#12-nextjs-bff-routes) for the proxy table.

## Components

Total: **113 .tsx files across 17 subdirectories**.

| Subdirectory | Purpose |
|---|---|
| `site-v2/` (17 files) | **Active Decision Room shell** — SiteShell, SlotA/B/C/D, Modals (22 KB), DiscoverySheet, CandidatesTable, SiteMap, DeckOverlay, EventStream, PipelinePhases, PipelineProgressStrip, SiteFAB |
| `site/` (15 files) | Legacy decision-room components (WorkflowRail, RunSwitcher, etc.). Being phased out as site-v2 takes ownership. |
| `ui-v2/` (15+ files) | **New design system** — Button, IconButton, Card, DataTable, StatusPill, Chip, ConfirmDialog, Dialog, Popover, Tabs (Radix + Tailwind + CVA) |
| `ui/` (5 files) | Legacy primitives (card, tooltip, badge, separator, Toast) |
| `runs/` (5+ files) | LogViewer (live multi-source tail), run cards |
| `portfolio/` (3 files) | PortfolioConfigPanel, EfficientFrontier, AllocationChart |
| `tribunal/` (4 files) | DebateTheater, VerdictHero, AgentReportCard, RiskFlagChips |
| `cognitive-board/` (6 files) | CognitiveBoard, AgentOrgigram, DebateRoundSummary, AgentVerdictBadge, WhatIfPanel |
| `map/` (8 files) | CockpitMap, SafeCockpitMap, useDeckLayers, LayerToggle, PhaseSlider, PipelineControls, MapTooltip, TerrainSourceBadge |
| `sidebar/` (5 files) | ExecutiveSidebar, CIScoreGauge, NPVCurveChart, ROIWaterfallChart, MetricCard |
| `chat/` (4 files) | ChatInterface, MessageBubble, SuggestedQuestions, ToolExecutionCard, ScenarioDeltaCard |
| `landing/` (5 files) | LandingHero, HowItWorks, ActiveRunCard, RecentRunsCard, MapPreview |
| `nav/`, `platform/`, `providers/`, `shell/`, `brand/` | Layout, theming, navigation chrome |

## Hooks (`frontend/src/hooks/`)

| Hook | Role |
|---|---|
| `useActiveRunDashboard` | Caches `SiteDashboardResponse` by runRef; localStorage fallback offline. |
| `useRunCatalog` | Lists all runs (`?include=summary` hydrates IRR/NPV inline). |
| `useRunTrace` | Run trace (stages, currentStage, progress, tribunalStatus). |
| `useRunArtifacts` | Artifact catalog (memo, CSV, logs). |
| `useRunSemanticAudit` | Semantic audit (consensus, evidence-coverage). |
| `usePipelineStatusStream` | **SSE → polling fallback** for `/api/pipeline/stream`. Exposes `transport: 'sse' \| 'polling' \| 'idle'`. |
| `useJobStream` | SSE + fallback for `/api/jobs/[id]/stream`; `onTerminal` callback. |
| `useJobPolling` | Polling-only legacy variant. |
| `usePolling` | Generic polling hook. |
| `usePortfolioOptimization` | Orchestrates `/api/portfolio/optimize` + `/api/portfolio/efficient-frontier` in parallel. |
| `useStageHistory` | Paginated stage history (default limit 5). |
| `useCollapseState` | UI collapse / expand state. |

See [Streaming Surface](streaming-surface.md) for the SSE contract and reconnection behaviour.

## Libraries (`frontend/src/lib/`)

| Module | Role |
|---|---|
| `dashboardLoader.ts` / `dashboardLoaderTyped.ts` | Loads full run dashboard; orchestrates transformers. |
| `dashboardEmpty.ts` | Empty stub when no run active. |
| `siteDashboardAdapter.ts` | Converts FastAPI `SiteDashboardResponse` to `SiteDashboardResponse` consumed by the UI. |
| `transformers.ts` | Map points, facilities, arcs, financial projection, pricing, cognitive board, tribunal summary, run stages. |
| `financialRecalculator.ts` | Used by the chat `recalculate_financials` tool. |
| `devexParser.ts` | DEVEX Excel → `totalDevexEur`, `internalCostEur`, `externalCostEur`. |
| `upgradingParser.ts` | Gas-upgrading CSV (H₂S threshold, CAPEX, OPEX) for POME-heavy blends. |
| `exportRunPdf.ts` | PDF memo export via jsPDF + html2canvas. |
| `sanitizeMemo.ts` | Strips unsafe HTML before rendering. |
| `dataResolver.ts` | URL path resolution for artifact URIs. |
| `schemaVersion.ts` | Validates registry schema version (mirrors `SITESCOUT_REGISTRY_SCHEMA_VERSION`). |
| `server/fastapi.ts` | Server-side HTTP client; auto-boots uvicorn when unreachable. |
| `server/llmStatus.ts`, `server/backendStatus.ts` | Provider + backend health. |
| `api/*` | `runs.ts`, `site.ts`, `portfolio.ts`, `jobs.ts`, `providers.ts`, `errors.ts` — typed browser fetches. |
| `map/infinrgStyle.ts`, `map/layerStyles.ts`, `map/mapLib.ts` | MapLibre style + Deck.gl layer configs. |
| `site/selectionStore.ts` | Zustand store for map node selection. |

## State (`frontend/src/store/useDashboardStore.ts`)

Single global Zustand store with Immer middleware. Tracks `payload`, lifecycle status (`empty` / `loading` / `ready` / `error`), `selectedNodeId`, sidebar/board open state, active layer set (POME, poultry, ports, facilities, arcs), terrain3D toggle, active phase index, variant (what-if) state, active run reference, run phase, toast.

## Decision Room (`site-v2/SiteShell.tsx`)

The new Decision Room is built around four slots:

- **Slot A** — Workflow rail (SOURCE → VERIFY → DEBATE → SIGN) + discovery status.
- **Slot B** — Right sidebar info card (node details, artifact list, tribunal memo).
- **Slot C** — Bottom dock (pipeline progress strip, live log viewer).
- **Slot D** — Modals dock (discovery review, tribunal, what-if, artifact browser).

The shell connects to `usePipelineStatusStream` for live status; the `EventStream` component listens to job and SiteScout SSE feeds and surfaces the candidate stream into `CandidatesTable`.

### Portfolio Cockpit

`/portfolio` permanently redirects to `/site?mode=portfolio`. When `mode=portfolio` the SlotB content area renders the Portfolio Cockpit: `PortfolioConfigPanel` (inputs), `EfficientFrontier` (frontier chart with per-point `solver_used` badge), `AllocationChart` (allocation pie + bar). `usePortfolioOptimization` orchestrates both endpoints. See [Portfolio Optimisation](portfolio-optimization.md).

## Chat Surface

`/api/chat` is the only BFF route that is not a pure proxy. It owns the Claude → OpenAI fallover, runs the `recalculate_financials` tool through `financialRecalculator.ts`, streams text + scenario deltas back to the dashboard store, and surfaces tool execution via `ToolExecutionCard.tsx` / `ScenarioDeltaCard.tsx`.

## Environment Variables (Frontend)

| Variable | Purpose |
|---|---|
| `NEXT_PUBLIC_INFINRG_REFACTOR` | `1` (default) → canonical routes; `0` → rewrite to `/legacy/*` |
| `NEXT_PUBLIC_PMTILES_URL` | Offline-capable vector tiles URL (Protomaps) |
| `NEXT_PUBLIC_MAP_STYLE_URL` | Custom MapLibre style URL |
| `FASTAPI_BASE_URL` | FastAPI backend URL (default `http://127.0.0.1:8000`) |
| `WTB_AUTOSTART_FASTAPI` | `1` (default) — auto-spawn uvicorn in dev |
| `WTB_FASTAPI_HEALTH_TIMEOUT_MS`, `WTB_FASTAPI_BOOT_TIMEOUT_MS` | Health + auto-boot tunables |
| `WTB_OPENAI_MODEL`, `WTB_CLAUDE_MODEL` | Chat model selection |
| `CLAUDE_API_KEY` / `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | Provider credentials |
| `WTB_E2E_PORT` | Playwright dev port (default `3077`) |
| `WTB_E2E_BASE_URL`, `WTB_E2E_SKIP_WEBSERVER` | E2E overrides |

## Testing

- **Vitest unit suites** under `frontend/tests/unit/`: transformers (coordinate guard, financial, synthesize-arcs), portfolio components and hook, `usePipelineStatusStream` (SSE → polling fallback), `next-config` redirects.
- **Playwright E2E** under `frontend/tests/e2e/`: `global-oracle-smoke.spec.ts` (landing, `/site` reachable, `/api/dashboard` valid JSON). Auto-spawns dev server on port 3077.

```bash
npm run test              # vitest run
npm run test:watch        # vitest --watch
npm run test:e2e:install  # playwright install chromium
npm run test:e2e          # playwright test
```

## Build & Deploy

```bash
npm install
npm run dev -- --port 3077
npm run build
npm run start
npm run lint
```

The production build produces a static-ish bundle plus the BFF routes (`runtime = 'nodejs'`). All BFF routes use `nodejs` runtime — edge runtime is not used because the chat route depends on the Anthropic SDK.

## Current Gaps

- Full E2E coverage across portfolio + tribunal flows is partial (smoke test only).
- `/legacy/*` parity shell still exists; Slice 14 will delete it once the new UI is stable across regressions.
- Some legacy `site/` components are still in the tree alongside `site-v2/`. The active route uses `site-v2/SiteShell`.
- `frontend/README.md` is still the Create Next App default template.

## See Also

- [Capabilities — Visual UI section](capabilities.md#2-visual--ui-capabilities)
- [Streaming Surface](streaming-surface.md) — SSE hooks + polling fallback
- [Portfolio Optimisation](portfolio-optimization.md) — cockpit internals
- [API Reference §12](../api/api-reference.md#12-nextjs-bff-routes) — BFF proxy table
