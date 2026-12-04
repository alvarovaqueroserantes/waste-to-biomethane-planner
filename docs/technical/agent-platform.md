# The Agent Platform (`/swarm` Assistant)

**Last Updated:** 2026-06-18
**Audience:** engineers working on the conversational assistant.
**Source files:** `src/agentic_layer/assistant/` (`agent.py`, `orchestrator.py`,
`specialists.py`, `tools.py`, `conversation_store.py`, `graph/`, `protocol/agui.py`,
`mcp_host.py`, `skills/`), `src/api/{assistant_service,conversation_service,app}.py`,
`config/mcp_servers.yaml`.

> **What it is.** The cockpit's **Assistant** tab is a multi-agent, grounded,
> ask-your-data conversational system built on a 2026 layered agent stack —
> durable LangGraph runtime · AG-UI-aligned streaming · an MCP host for tools ·
> composable skills — reusing the platform's KG, RAG, providers and telemetry.
> It is evolved phase-by-phase; this page is the canonical map of what's shipped.

---

## 1. Architecture at a glance

```text
SSE  POST /api/v1/assistant/chat
  │
  ▼
assistant_service.stream_assistant     ← persists each turn (Redis/JSON), emits a
  │                                       conversation {id,title} frame first
  ▼
_build_agent(provider)  ── runtime by precedence:
  ├── WTB_ASSISTANT_RUNTIME=graph → GraphRuntime  (durable LangGraph; Phase 1)
  ├── else WTB_ASSISTANT_ORCHESTRATOR=1 → ConversationOrchestrator (multi-agent)
  └── else PlatformAssistant (single-agent loop)
       │
       ▼
   Supervisor (Opus, structured-output) → routes each round to ONE specialist
       ├── kg_analyst   (KG search/traverse/visualise)        tier reason
       ├── research     (web_search + rag_retrieve)           tier reason
       ├── financial    (compare/stats/simulate_blend/web)    tier reason
       └── report       (compose_report + charts/maps/tables) tier premium
       │   each specialist = a focused ReAct tool loop over a restricted toolset
       ▼
   Synthesis (premium, streamed) → grounded prose, cites entities/sources
```

Every step streams as event dicts (`thought` · `agent_start`/`agent_end` ·
`tool_call`/`tool_result` · `artifact` · `token` · `citations` · `done`/`error`),
mapped to the **AG-UI** vocabulary by `protocol/agui.py` and consumed by the FE.

### Model tiers

The agent maps each role to a concrete model through one table
(`assistant/model_tiers.py`) — best-in-class models, live-verified against the
API keys (2026-06):

| Tier | Default | Role |
|---|---|---|
| `planner` | `deepseek-v4-pro` | master + sub-planner routing — structured, cheap |
| `reason` | `deepseek-v4-pro` | agent workers — 1.6T MoE, 1M ctx, strong agentic reasoning, low cost |
| `fast` | `deepseek-v4-flash` | cheap/quick subagent + memory tasks |
| `high` | `claude-opus-4-8` | complexity escalation — highly-detailed steps |
| `synthesis` | `claude-opus-4-8` | the final answer writer |

Each is env-overridable (`WTB_ASSISTANT_{PLANNER,REASON,FAST,HIGH,SYNTHESIS}_MODEL`).
**No Fable** (operator: not usable). `build_model_by_id` selects the provider from
the model id (`deepseek-*` → DeepSeek, else Claude) and **degrades to Claude** when
the DeepSeek key is missing. Active tiers are surfaced in
`agent_status.capabilities.models`.

### Dynamic per-agent model selection

Per-agent model is resolved at each step (`swarm/model_policy.py`,
RouteLLM-style threshold routing): **explicit override** (developer-pinned,
persisted) → **complexity** (a step tagged `high`, or an agent whose
`complexity_default` is `high`, → Claude Opus 4.8) → **agent default model**
(DeepSeek V4 Pro). So **DeepSeek V4 Pro is used by default and Claude only for
highly-detailed steps**. Developers pin/clear a model per agent from the Console
(`agent_overrides.py`, persisted to `data/runtime/agent_model_overrides.json`).

### Hierarchical swarm (opt-in — `WTB_ASSISTANT_ORCHESTRATOR=swarm`)

The swarm is a **Planner Master → Sub-Planners → Agents** hierarchy declared in
`config/agent_registry.yaml` (4 workflows · 12 agents; `swarm/registry.py`):

```text
Planner Master (DeepSeek V4 Pro)   reads the WORKFLOW descriptions
  └─ selects 1..N workflows → WorkflowSelection{strategy, workflows[]}
        │
   per workflow:  Sub-Planner (DeepSeek V4 Pro)   reads its AGENTS' descriptions
        └─ selects 1..N agents, emits ordered STEPS (agent + objective + complexity)
        │
   merge → SwarmPlan{steps:[PlanStep]}   execute STEP BY STEP (each step = ONE agent,
        │   an agent may span consecutive steps; result shown after each step;
        │   per-step model via model_policy)
        ▼
   Synthesis (Claude Opus 4.8) → grounded answer + citations
```

It streams a visible tree: **`plan`** (strategy + workflows + steps with per-step
`model` + `complexity`) up-front, then per workflow `workflow_start` → per step
`step_start` → the agent's `thought`/`tool_call`/`tool_result`/`artifact` →
`step_result` (the step's result) → `workflow_end`, then `token`/`citations`/`done`.
Bounded (≤4 workflows, ≤6 steps, ≤3 ReAct steps/agent). **Degrades** to the
supervisor orchestrator if planning fails — chat never breaks. The trace is
persisted to `agentTrace` so resumed turns rebuild the tree.

### Developer Agent Console

`GET /api/v1/assistant/agents` returns the whole hierarchy — master + workflows +
each agent's **system prompt, description, tools, default + effective model, and
override** — and `PATCH`/`DELETE /api/v1/assistant/agents/{name}` pin/clear a
per-agent model (persisted). The cockpit's Inspector **Agents** tab renders this:
view every prompt/tool and change any agent's model in one click
(`api/agent_registry_service.py`; `GET /agents/models` lists selectable models).
`agent_status.runtime.orchestratorMode` reports `swarm`/`multi`/`single`.

## 2. Provider streaming seam (Phase 0)

The provider wrappers (`claude_provider.FallbackChatModel` /
`OpenAICompatChatModel`) expose `.invoke()` + `.with_structured_output()` and now
**`.stream()`** — real token deltas from `ChatAnthropic.stream()` / the DeepSeek
OpenAI SSE, keeping the circuit breaker, telemetry and fallback. Planning stays on
`.invoke()` (structured output); only the **answer** streams. `agent.stream_text()`
uses the real stream when present and falls back to `invoke()` + chunking for
non-streaming models (test fakes), never duplicating a partial answer on a
mid-stream error.

## 3. Durable runtime (Phase 1)

`assistant/graph/` wraps the orchestrator's decide / specialist / synthesis logic
as a LangGraph `StateGraph` (`supervisor → specialist ↺ supervisor → synthesis`),
compiled with a **checkpointer** (`SqliteSaver` durable default at
`data/runtime/agent_checkpoints.sqlite`; `MemorySaver` fallback). Nodes **reuse**
the orchestrator (composition, no duplication) and emit the same internal events
via `get_stream_writer()`, so the SSE/AG-UI layer is unchanged. A per-turn
`thread_id` gives resume + the `interrupt()` seam Phase 3 (HITL) builds on. The
runtime is **opt-in** (`WTB_ASSISTANT_RUNTIME=graph`) and falls back to the
orchestrator on any error, so enabling it never regresses chat.

> `PostgresSaver` isn't installed (`langgraph-checkpoint-postgres` absent) →
> SqliteSaver is the durable default; add the package to move checkpoints to
> Postgres.

## 4. MCP host + tools (Phase 2)

`assistant/mcp_host.py` makes the agent a standards-based **MCP host** via
FastMCP's `Client`:

- **Own server, in-memory** — connects to `src/agentic_layer/mcp/server.py`
  (the 16-tool FastMCP server) with no network/transport overhead.
- **External servers** — any declared in `config/mcp_servers.yaml`
  (`name: {url|command}`), empty by default.

`list_tools()` / `call_tool(name, args)` are **sync** wrappers over the async
client (`asyncio.run`; the agent runs in a worker thread) and **fail-soft** — a
server hiccup returns an error outcome, never breaks chat. The first MCP-backed
tool wired into the agent is **`simulate_blend(pome_tpd, poultry_tpd)`** on the
**Financial** specialist — real ThermoOracle biomethane yields via the MCP
`simulate_feedstock_blend` tool (not LLM-invented numbers).

### Skills

`assistant/skills/` is a registry of **named, composable capability bundles** —
declarative playbooks over the specialists + their tools:

| Skill | Sequence | Leans on |
|---|---|---|
| `investment_memo` | research → financial → report | rag/web, compare_entities, simulate_blend, compose_report |
| `compare_sites` | kg_analyst → financial | kg_search, compare_entities, chart_kg_distribution |
| `market_brief` | research | web_search, rag_retrieve |
| `due_diligence` | kg_analyst → research → financial → report | kg_search, kg_subgraph, web, compare, compose_report |

The supervisor's routing prompt is **skill-aware** (`supervisor_skill_hint()`):
when the user asks for a recognised playbook, it follows that specialist sequence.
The specialists + tools already execute the work; skills give it a vocabulary and
make the platform's capabilities introspectable.

## 5. Gated actions (Phase 3)

The assistant can *act*, not just answer — but every action that mutates real
state or spends money is gated by a **propose → approve → execute** contract
(`assistant/actions/`):

| Action | Wraps | Danger | Reversible |
|---|---|---|---|
| `launch_discovery_run` | `swarm_service.start_swarm_run` | high | yes (stoppable) |
| `stop_discovery_run` | `swarm_service.stop_swarm_run` | medium | no |
| `optimize_portfolio` | `portfolio_service.run_portfolio_optimization` | low | yes (pure compute) |
| `curate_kg` | `kg_store.upsert_entity` | high | no (mutates shared KG) |

- **`propose(params)`** is **side-effect-free** — returns a `Proposal`
  (summary, cost/impact estimate, danger, reversibility) the cockpit renders as
  an **approval card**. It never touches the underlying service.
- **`execute(params)`** runs the real call, only via `execute_action`, which
  enforces the guardrails and audits every outcome.

**Guardrails** (`assistant/actions/guardrails.py`):
1. **Kill switch** — `WTB_AGENT_ACTIONS_ENABLED` (default `0`, off in `main`).
   When off, propose + execute refuse before any side effect.
2. **Per-conversation budget cap** — `WTB_AGENT_ACTIONS_MAX_PER_CONVERSATION`
   (default `5`), counted from the audit log.
3. **Audit log** — every proposed/executed/denied/failed action is appended to
   `data/runtime/agent_audit.jsonl` (path overridable via `WTB_AGENT_AUDIT_PATH`).

**API** (`api/agent_actions_service.py` → routes):
- `GET /api/v1/assistant/actions` — catalog + posture + recent audit (analyst).
- `POST /api/v1/assistant/actions/propose` — `{action, params}` → proposal (analyst).
- `POST /api/v1/assistant/actions/execute` — `{action, params, conversationId}` →
  guardrailed execution (**operator-gated**).

> The approval-card UI + agent-initiated proposals (the agent surfacing an action
> mid-chat for approval) are the companion frontend work; the LangGraph
> `interrupt()` seam from Phase 1 is reserved for future inline approval.

## 6. Memory (Phase 4)

The assistant carries durable memory across conversations (`assistant/memory/`),
opt-in via `WTB_AGENT_MEMORY` and fail-soft (memory enriches chat but is never
load-bearing). Two kinds share one JSON-backed, namespaced store
(`data/runtime/agent_memory/<namespace>.json`, `WTB_AGENT_MEMORY_PATH`):

- **core** — a small self-edited profile (Letta-style) **always** injected into
  the agent's context (durable preferences/facts the operator pins).
- **long_term** — facts retrieved by **relevance each turn** (keyword-overlap +
  recency scoring — deterministic, no embedding model; a pgvector backend reusing
  `services/vector_store_interface` is the production upgrade path).

Flow: on each turn `assistant_service._inject_memory` prepends the core profile +
the most relevant long-term notes as a leading `[Memory]` system message; **after**
the answer streams, `MemoryService.extract_and_store` runs a best-effort LLM
(Haiku) extraction of durable facts → long-term (so it adds no visible latency;
`WTB_AGENT_MEMORY_EXTRACT=0` disables just that pass).

**API** (`api/agent_memory_service.py`): `GET /api/v1/assistant/memory` (core +
long-term), `POST .../memory` (`{text, core}`), `DELETE .../memory/{id}` — the
"what I remember (you · this project)" surface with edit/forget. `agent_status`
reports `memoryEnabled` + `memoryCount`.

## 7. Persistence & observability

- **Conversations** — three interchangeable backends (`conversation_store.py`),
  by `WTB_CONVERSATION_STORE`: **`postgres`** → **`redis`** → **JSON-on-disk**
  (default), each falling back to the next on failure. The **Postgres** backend is
  relational — one row per conversation + one row per turn (`assistant_conversations`
  / `assistant_turns`, with tool steps / artifacts / citations / agent trace as
  JSONB) so every reasoning step is durable AND queryable for analytics + the
  monitoring view; it reuses the shared `runtime.db` pool and creates its schema
  lazily + idempotently. All three support list/search/rename/pin + full turn
  replay.
- **Status** — `GET /api/v1/assistant/status` (`conversation_service.agent_status`)
  returns store health + conversation count, runtime posture (orchestrator /
  runtime mode / memory / actions flags), the **MCP tool catalog** + **skills**
  (`capabilities`), and live LLM cost/token/call metrics (`llm_telemetry`). The
  cockpit's **Agent Inspector** sub-page renders it.

## 8. Interactive artifacts, eval harness & governance (Phase 5)

- **Interactive artifacts** — `POST /api/v1/assistant/artifact` (`api/agent_artifact_service.py`)
  re-runs a **read-only** visual tool with new params and returns the fresh
  artifact, so the cockpit can let the operator tweak a chart dimension / map
  filter / subgraph slice without a full chat turn (generative UI). Only
  side-effect-free tools are reachable (`chart_kg_distribution`, `chart_kg_growth`,
  `entities_map`, `compare_entities`, `kg_subgraph`, `kg_query_artifact`); a
  mutating or non-visual tool is refused. `execute_plan` stamps each such
  artifact with `{tool, params}` **provenance** (both on the chat path and the
  refresh endpoint), so the cockpit knows which control to show and how to re-run
  it; artifacts without provenance render with no controls.
- **Eval harness** — `tests/eval/` runs the real orchestrator with mocked models
  over a seeded tmp KG and asserts, per scenario, the expected tool/skill routing,
  that the synthesis was **grounded** in the seeded facts, and that **only tool
  findings** reached the writer (anti-hallucination is structural). Add scenarios
  to `tests/eval/test_eval_scenarios.py`.
- **Governance / production posture** — gated actions ship **off by default**
  (`WTB_AGENT_ACTIONS_ENABLED=0`) with a per-conversation budget cap + audit log;
  the durable runtime + memory are opt-in; execute is **operator-RBAC-gated** while
  reads are analyst-gated. The platform stays out of `main` until the
  production-readiness gate clears.

## 9. Environment variables

| Var | Default | Effect |
|---|---|---|
| `WTB_ASSISTANT_ORCHESTRATOR` | `1` | `swarm` → hierarchical swarm (master→sub-planners→agents) · `1`/multi → supervisor orchestrator · `0` → single-agent loop |
| `WTB_ASSISTANT_RUNTIME` | `loop` | `graph` → durable LangGraph runtime |
| `WTB_ASSISTANT_PLANNER_MODEL` | `deepseek-v4-pro` | master + sub-planner routing tier |
| `WTB_ASSISTANT_REASON_MODEL` | `deepseek-v4-pro` | agent-worker tier model |
| `WTB_ASSISTANT_FAST_MODEL` | `deepseek-v4-flash` | fast subagent/memory tier model |
| `WTB_ASSISTANT_HIGH_MODEL` | `claude-opus-4-8` | complexity-escalation tier (high-complexity steps) |
| `WTB_ASSISTANT_SYNTHESIS_MODEL` | `claude-opus-4-8` | synthesis (final-answer) tier model |
| `WTB_AGENT_OVERRIDES_PATH` | `data/runtime/agent_model_overrides.json` | per-agent model overrides store |
| `WTB_ASSISTANT_CHECKPOINTER` | `sqlite` | `memory` → in-memory checkpointer (no file) |
| `WTB_CONVERSATION_STORE` | `json` | `postgres` (relational turns) · `redis` · `json` |
| `WTB_REDIS_URL` | — | Redis DSN when the store is `redis` |
| `WTB_POSTGRES_DSN` | — | Postgres DSN when the store is `postgres` (or `DATABASE_URL`) |
| `WTB_AGENT_MEMORY` | `0` | enable long-term + core memory |
| `WTB_AGENT_MEMORY_EXTRACT` | `1` | LLM-extract durable facts on turn end (when memory on) |
| `WTB_AGENT_MEMORY_PATH` | `data/runtime/agent_memory` | memory store directory |
| `WTB_AGENT_ACTIONS_ENABLED` | `0` | gated actions kill switch (off in `main`) |
| `WTB_AGENT_ACTIONS_MAX_PER_CONVERSATION` | `5` | per-conversation executed-action budget cap |
| `WTB_AGENT_AUDIT_PATH` | `data/runtime/agent_audit.jsonl` | action audit log location |

External MCP servers: `config/mcp_servers.yaml` (`servers: {}` by default).

## 10. Roadmap (per the Agent Platform plan)

| Phase | Status |
|---|---|
| 0 — real streaming + AG-UI foundation | ✅ shipped |
| 1 — LangGraph durable runtime | ✅ shipped |
| 2 — MCP host + skills | ✅ shipped |
| 3 — gated actions (launch/stop run · optimize portfolio · curate KG) + guardrails | ✅ shipped (backend; approval-card UI pending) |
| 4 — memory (long-term + core profile) | ✅ shipped (backend; memory UI pending) |
| 5 — eval harness + interactive artifacts + governance | ✅ shipped (backend; trace-drawer + generative-UI controls pending) |

> **Backend complete (Phases 0–5).** The companion frontend work — AG-UI parser
> upgrades, approval card, memory surface, run-trace drawer, interactive-artifact
> controls — is delivered by the `frontend-architect` against these APIs.

## See Also

- [Agentic Intelligence](agentic-intelligence.md) — the broader agent stack.
- [Frontend — Assistant tab](frontend.md#assistant-tab-swarmasssistantpaneltsx).
- [API Reference](../api/api-reference.md) — assistant + conversation routes.
- [Knowledge Graph — KG Read API](knowledge-graph.md#kg-read-api-cockpit-graph-tab).
