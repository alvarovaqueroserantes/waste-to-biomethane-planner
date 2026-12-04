"""Model tiers for the Agent Platform — the single place that maps an agent role
to a concrete LLM, with the best models researched + verified against the live
API keys (2026-06):

| Tier        | Default model        | Why                                                    |
|-------------|----------------------|--------------------------------------------------------|
| `planner`   | `claude-opus-4-8`    | reliable structured-output planning/routing (premium)  |
| `reason`    | `deepseek-v4-pro`    | 1.6T MoE, 1M ctx, strong agentic reasoning, low cost   |
| `fast`      | `deepseek-v4-flash`  | cheap/quick focused subagent tasks                     |
| `synthesis` | `claude-fable-5`     | Anthropic's most capable model — the final answer writer|

Every tier is env-overridable (`WTB_ASSISTANT_{PLANNER,REASON,FAST,SYNTHESIS}_MODEL`).
`build_tier_model` picks the provider from the model id (`claude-*` → Anthropic,
`deepseek-*` → DeepSeek) and **degrades gracefully to Claude** when a DeepSeek key
is missing — so a missing key never breaks the swarm.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

# Researched + live-verified defaults. NO Fable (operator: not usable). DeepSeek
# V4 Pro is the default reasoning model everywhere; Claude Opus 4.8 is reserved for
# highly-detailed work (the `high`/`synthesis` tiers + complexity escalation).
_DEFAULTS: dict[str, str] = {
    "planner": "deepseek-v4-pro",     # routing (master + sub-planners) — structured, cheap
    "reason": "deepseek-v4-pro",      # worker default
    "fast": "deepseek-v4-flash",      # cheap/quick subagent + memory tasks
    "high": "claude-opus-4-8",        # complexity escalation (highly-detailed steps)
    "synthesis": "claude-opus-4-8",   # final answer writer
}
_ENV_KEYS: dict[str, str] = {
    "planner": "WTB_ASSISTANT_PLANNER_MODEL",
    "reason": "WTB_ASSISTANT_REASON_MODEL",
    "fast": "WTB_ASSISTANT_FAST_MODEL",
    "high": "WTB_ASSISTANT_HIGH_MODEL",
    "synthesis": "WTB_ASSISTANT_SYNTHESIS_MODEL",
}
# Graceful Claude fallback when a DeepSeek model can't be built (missing key).
_CLAUDE_FALLBACK = "claude-opus-4-8"


@dataclass(frozen=True)
class TierModel:
    model: Any
    model_id: str
    label: str


def tier_model_id(tier: str) -> str:
    """The configured model id for a tier (env override → researched default)."""
    return os.getenv(_ENV_KEYS.get(tier, ""), "").strip() or _DEFAULTS.get(tier, _DEFAULTS["reason"])


def _is_deepseek(model_id: str) -> bool:
    return model_id.lower().startswith("deepseek")


def build_model_by_id(model_id: str, *, temperature: float = 0.0, role: str = "assistant") -> TierModel:
    """Build a chat model from a concrete model id, choosing the provider by prefix
    (`deepseek-*` → DeepSeek, else Claude) with graceful Claude fallback when the
    DeepSeek key is missing. The one place model construction happens for tiers +
    the per-agent model policy."""
    from src.agentic_layer.claude_provider import build_claude_chat_model

    resolved = (model_id or "").strip() or _DEFAULTS["reason"]
    if _is_deepseek(resolved):
        try:
            from src.agentic_layer.claude_provider import build_deepseek_model

            return TierModel(
                model=build_deepseek_model(model=resolved, temperature=temperature, role=role),
                model_id=resolved,
                label=f"DeepSeek ({resolved})",
            )
        except Exception as exc:  # noqa: BLE001 — graceful fallback
            logger.warning("DeepSeek %s unavailable (%s); using %s.", resolved, exc, _CLAUDE_FALLBACK)
            resolved = _CLAUDE_FALLBACK

    return TierModel(
        model=build_claude_chat_model(model=resolved, temperature=temperature),
        model_id=resolved,
        label=_pretty_claude(resolved),
    )


def build_tier_model(tier: str, *, temperature: float = 0.0) -> TierModel:
    """Build the chat model for a named tier (delegates to `build_model_by_id`)."""
    return build_model_by_id(tier_model_id(tier), temperature=temperature, role=f"assistant_{tier}")


def _pretty_claude(model_id: str) -> str:
    names = {
        "claude-fable-5": "Claude Fable 5",
        "claude-opus-4-8": "Claude Opus 4.8",
        "claude-opus-4-7": "Claude Opus 4.7",
        "claude-sonnet-4-6": "Claude Sonnet 4.6",
        "claude-haiku-4-5": "Claude Haiku 4.5",
    }
    return names.get(model_id, model_id)


def active_tiers() -> dict[str, str]:
    """Tier → configured model id, for status/observability (no models built)."""
    return {tier: tier_model_id(tier) for tier in _DEFAULTS}


__all__ = ["TierModel", "build_tier_model", "tier_model_id", "active_tiers"]
