"""Per-agent model policy — the dynamic model selection for the hierarchical swarm.

Precedence (RouteLLM-style threshold routing): **explicit override** (developer-
pinned, persisted) → **complexity escalation** (a step tagged `high`, or an agent
whose `complexity_default` is `high`, → the `high` tier = Claude Opus 4.8) →
**agent default model** (DeepSeek V4 Pro for normal agents). So DeepSeek V4 Pro is
used by default and Claude only for highly-detailed steps. No Fable.
"""

from __future__ import annotations

from src.agentic_layer.assistant.model_tiers import TierModel, build_model_by_id, tier_model_id
from src.agentic_layer.assistant.swarm.agent_overrides import get_override
from src.agentic_layer.assistant.swarm.registry import Agent

# Models a developer may pin to an agent from the Console (+ "auto" = dynamic).
AVAILABLE_MODELS: tuple[str, ...] = (
    "auto",
    "deepseek-v4-pro",
    "deepseek-v4-flash",
    "claude-opus-4-8",
    "claude-sonnet-4-6",
    "claude-haiku-4-5",
)


def _is_high(agent: Agent, complexity: str) -> bool:
    return (complexity or "").lower() == "high" or agent.complexity_default == "high"


def effective_model_id(agent: Agent, complexity: str = "normal", *, override: str | None = None) -> str:
    """The model id that WOULD be used (no model built) — for the API/Console."""
    ov = (override if override is not None else get_override(agent.name)) or ""
    ov = ov.strip()
    if ov and ov.lower() != "auto":
        return ov
    return tier_model_id("high") if _is_high(agent, complexity) else agent.default_model


def resolve_model(
    agent: Agent, complexity: str = "normal", *, override: str | None = None, temperature: float = 0.0
) -> TierModel:
    """Build the chat model for an agent at a given step complexity, honouring a
    persisted/explicit override. Returns a `TierModel` (model + id + label)."""
    return build_model_by_id(
        effective_model_id(agent, complexity, override=override),
        temperature=temperature,
        role=f"agent_{agent.name}",
    )


__all__ = ["AVAILABLE_MODELS", "effective_model_id", "resolve_model"]
