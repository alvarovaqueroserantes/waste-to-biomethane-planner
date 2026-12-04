# Model Router

**Last Updated:** 2026-06-17
**Audience:** engineers wiring LLM calls for the autonomous swarm; operators budgeting model spend.
**Source files:** [config/model_router.yaml](../../config/model_router.yaml), [src/agentic_layer/model_router.py](../../src/agentic_layer/model_router.py), [src/agentic_layer/claude_provider.py](../../src/agentic_layer/claude_provider.py) (`_OpenAIChatAdapter`, `OpenAICompatChatModel`, `build_deepseek_model`).

> **TL;DR** — A provider-agnostic, **tiered route + cascade** layer (M1). Each agent *role* maps to a *tier*; each tier lists ordered model *candidates* cheap→premium. High-frequency extraction routes to **DeepSeek** (OpenAI-API-compatible); premium models (**Claude Opus**) are reserved for the Tribunal. It is **opt-in scaffolding for the swarm sub-agents** (M4) — the existing 7 Claude role builders and the SiteScout per-role clients are unchanged and remain the platform default. OFF by default; falls back to Claude when `DEEPSEEK_API_KEY` is absent.

---

## Why

The autonomous swarm runs a high volume of cheap extraction calls (qualify / type-detect / evidence-parse) and a small number of expensive reasoning calls (the Tribunal). Paying premium per-token prices for extraction is wasteful; the cost driver should be Google API calls, not the LLM. The Model Router is the FrugalGPT-style answer: route each role to the cheapest capable model, and — optionally — cascade up only when a cheap model's answer is rejected.

## Config (`config/model_router.yaml`)

```yaml
tiers:
  t1_extract:    # qualify / type-detect / evidence-parse / enrich
    candidates:
      - {provider: deepseek, id: deepseek-chat,    in_per_mtok: 0.28, out_per_mtok: 0.42, rpm: 60}
      - {provider: claude,   id: claude-haiku-4-5, in_per_mtok: 1.00, out_per_mtok: 5.00, rpm: 50}
  t2_reason:     # expert-draft / tonnage-brief / resolution / narrative
    candidates:
      - {provider: deepseek, id: deepseek-reasoner, ...}
      - {provider: claude,   id: claude-sonnet-4-6, ...}
  t3_premium:    # Tribunal debate + constitutional critic ONLY
    candidates:
      - {provider: claude, id: claude-opus-4-8, ...}
roles:           # role → tier
  qualify: t1_extract
  debate:  t3_premium
default_tier: t1_extract
```

Model ids, USD/1M-token prices, and RPM all live in YAML — **code never hardcodes a model id**. Adding a provider (e.g. Gemini) is a YAML candidate + one branch in `ModelRouter._build_candidate`.

## Resolution + degradation

| Call | Behaviour |
|---|---|
| `router.for_role(role)` | `ModelSpec` of the tier's primary (cheapest) candidate |
| `router.chain_for_role(role)` | full cheap→premium candidate list |
| `router.build_for_role(role)` | builds the **first buildable** candidate — if `DEEPSEEK_API_KEY` is missing it degrades to the next (Claude) candidate, so a missing key never breaks a run |
| `router.build_for_role(role, cascade=True)` | wraps every buildable candidate in a `CascadingChatModel` that escalates cheap→premium on a rejected response |

The cascade-acceptance predicate defaults to "non-empty text"; callers needing confidence/validity-based escalation pass their own (`build_for_role(..., accept=fn)`).

## DeepSeek seam

DeepSeek speaks the OpenAI chat-completions protocol, so it reuses `_OpenAIChatAdapter` with a DeepSeek `base_url` + key (`build_deepseek_model`). `_OpenAIChatAdapter` gained `base_url` / `api_key` / `provider` params (default behaviour unchanged) — any OpenAI-compatible endpoint now works through the same code path. `OpenAICompatChatModel` wraps the adapter with the shared telemetry (`_observe_invoke`) + the per-role circuit breaker.

## Token isolation / rate limits

`RoleRateLimiter` is a thread-safe sliding-window RPM limiter keyed per `provider:model` (`rpm: 0` → unlimited). The `CascadingChatModel` acquires it per candidate, giving backpressure without one role starving another. Per-role $ budgets and the daily kill-switch land in M2 (BudgetGovernor).

## Flags

| Env | Default | Effect |
|---|---|---|
| `WTB_MODEL_ROUTER` | `0` | Opt-in router for swarm sub-agents (pipeline unaffected) |
| `WTB_MODEL_ROUTER_CASCADE` | `0` | Escalate cheap→premium on a rejected response |
| `DEEPSEEK_API_KEY` | unset | Enables the DeepSeek candidates; absent → routes degrade to Claude |
| `WTB_DEEPSEEK_MODEL` | `deepseek-chat` | Default DeepSeek model id |
| `WTB_DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | DeepSeek (OpenAI-compatible) endpoint |

## Assistant specialist model selection (`build_specialist_model`)

The conversational assistant's specialist sub-agents use a separate tiering function (`src/agentic_layer/assistant/specialists.py::build_specialist_model`) that is **independent of the swarm Model Router** but follows the same DeepSeek → Claude degradation pattern:

| Tier | When | Model |
| --- | --- | --- |
| `reason` | KG Analyst, Research, Financial specialists | reason tier: `WTB_ASSISTANT_REASON_MODEL`, default `deepseek-v4-pro` |
| `premium` | Supervisor (orchestrator), Report specialist | planner tier: `WTB_ASSISTANT_PLANNER_MODEL`, default `deepseek-v4-pro` |
| `synthesis` | Orchestrator synthesis | synthesis tier: `WTB_ASSISTANT_SYNTHESIS_MODEL`, default `claude-opus-4-8` |

With `provider=deepseek` every tier uses the reason-tier model. The tier table lives in `src/agentic_layer/assistant/model_tiers.py`: a `deepseek-*` id is built on DeepSeek and falls back to `claude-opus-4-8` when that build fails (for example without a DeepSeek key); any other id is built on Claude.

**Tier overrides** — `WTB_ASSISTANT_PLANNER_MODEL`, `WTB_ASSISTANT_REASON_MODEL`, `WTB_ASSISTANT_FAST_MODEL`, `WTB_ASSISTANT_HIGH_MODEL`, `WTB_ASSISTANT_SYNTHESIS_MODEL` (unset → the defaults in `model_tiers.py`).

**Opus 4.8 temperature constraint** — `claude-opus-4-8` (and `4-7`, `4-6`, `4-5`) are listed in `_NO_TEMPERATURE_MODELS` in `claude_provider.py`. Passing `temperature` to these models raises an API error. `build_claude_chat_model` skips the `temperature` kwarg for any model in that set. All callers that use Claude Opus 4.8 (supervisor at 0.0, synthesis at 0.3, premium specialist at 0.0) go through `build_claude_chat_model`, so the temperature is silently dropped rather than causing a failure.

**`WTB_ASSISTANT_ORCHESTRATOR`** — `1` (default) activates the multi-agent `ConversationOrchestrator`; `0` forces the single-agent `PlatformAssistant` (fast / single-model mode, no specialist routing).

## See Also

- [Swarm Multi-Agent Architecture](swarm-multiagent-architecture.md) — where the router fits in the agent tree and the assistant specialist architecture.
- [Agentic Intelligence](agentic-intelligence.md) — the Claude role model.
- [Prompt Caching](prompt-caching.md), [API & Provider Strategy](../operations/api-strategy.md).
