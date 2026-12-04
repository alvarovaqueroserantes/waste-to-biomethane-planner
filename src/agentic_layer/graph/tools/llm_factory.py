"""Claude-first LLM factory for the cognitive-board agents."""
from __future__ import annotations

from src.agentic_layer.claude_provider import (
    build_debate_model,
    build_narrative_model,
    build_reasoning_model,
    build_supervisor_model,
    build_utility_model,
    has_llm_provider_keys,
    resolve_claude_api_key,
)
from src.config.logger import get_logger

_logger = get_logger("LLMFactory")


def is_llm_available() -> bool:
    return has_llm_provider_keys()


def _no_provider_error(role: str) -> None:
    _logger.error(
        "LLM PROVIDER UNAVAILABLE: no valid API keys found for role=%s. "
        "Set ANTHROPIC_API_KEY (or OPENAI_API_KEY with WTB_LLM_FALLBACK_ENABLED=1). "
        "All cognitive agents will be disabled until credentials are restored.",
        role,
    )


def get_reasoning_llm():
    if not is_llm_available():
        _no_provider_error("reasoning")
        return None
    return build_reasoning_model(temperature=0.1)


def get_supervisor_llm():
    if not is_llm_available():
        _no_provider_error("supervisor")
        return None
    return build_supervisor_model(temperature=0.0)


def get_narrative_llm():
    if not is_llm_available():
        _no_provider_error("narrative")
        return None
    return build_narrative_model(temperature=0.2)


DEFAULT_DEBATE_TEMPERATURE = 0.15


def get_debate_llm(*, temperature: float | None = None):
    """Build the debate-role LLM.

    Parameters
    ----------
    temperature : float | None
        Optional per-call temperature override (clamped to [0.0, 1.0]).
        Used by the tribunal ensemble (roadmap 3.2) to vary sampling
        between independent runs without coupling the orchestrator to the
        Claude provider. Falls back to `DEFAULT_DEBATE_TEMPERATURE` when
        None — preserving legacy single-run behaviour.
    """
    if not is_llm_available():
        _no_provider_error("debate")
        return None
    if temperature is None:
        resolved = DEFAULT_DEBATE_TEMPERATURE
    else:
        try:
            resolved = max(0.0, min(1.0, float(temperature)))
        except (TypeError, ValueError):
            resolved = DEFAULT_DEBATE_TEMPERATURE
    return build_debate_model(temperature=resolved)


def get_utility_llm():
    if not is_llm_available():
        _no_provider_error("utility")
        return None
    return build_utility_model(temperature=0.0)
