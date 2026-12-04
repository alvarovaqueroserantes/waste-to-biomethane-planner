"""Phase B — DeepSeek provider switch + reasoning-model knob (Levers 5/6).

``WTB_SITESCOUT_LLM_PROVIDER`` routes SiteScout's discovery LLM tiers to
DeepSeek; a missing key degrades gracefully back to Claude. An injected
``builder=`` always wins (so the existing Phase-17 regression suite is
unaffected). Google Places / Brave are untouched by this switch.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from src.agentic_layer.services.sitescout_llm_clients import (
    SiteScoutLLMClientFactory,
    _deepseek_model_for,
    sitescout_llm_provider,
)


# ── provider resolution ─────────────────────────────────────────────────────
def test_provider_defaults_to_claude(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WTB_SITESCOUT_LLM_PROVIDER", raising=False)
    assert sitescout_llm_provider() == "claude"


def test_provider_selects_deepseek(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WTB_SITESCOUT_LLM_PROVIDER", "DeepSeek")  # case-insensitive
    assert sitescout_llm_provider() == "deepseek"


def test_provider_unknown_value_falls_back_to_claude(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WTB_SITESCOUT_LLM_PROVIDER", "gemini")
    assert sitescout_llm_provider() == "claude"


# ── role → DeepSeek model mapping ───────────────────────────────────────────
def test_deepseek_model_for_chat_tiers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WTB_SITESCOUT_DEEPSEEK_CHAT_MODEL", raising=False)
    assert _deepseek_model_for(SiteScoutLLMClientFactory.triage_config()) == "deepseek-chat"
    assert _deepseek_model_for(SiteScoutLLMClientFactory.qualify_config()) == "deepseek-chat"


def test_deepseek_model_for_reasoning_tiers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WTB_SITESCOUT_DEEPSEEK_REASONER_MODEL", raising=False)
    assert _deepseek_model_for(SiteScoutLLMClientFactory.scout_config()) == "deepseek-reasoner"


def test_deepseek_model_for_honors_explicit_deepseek_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WTB_SITESCOUT_QUALIFY_MODEL", "deepseek-coder")
    assert _deepseek_model_for(SiteScoutLLMClientFactory.qualify_config()) == "deepseek-coder"


# ── build path routes to DeepSeek ───────────────────────────────────────────
def test_build_haiku_routes_to_deepseek_when_selected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WTB_SITESCOUT_LLM_PROVIDER", "deepseek")
    fake = object()
    cfg = SiteScoutLLMClientFactory.triage_config()
    with patch(
        "src.agentic_layer.claude_provider.build_deepseek_model",
        return_value=fake,
    ) as ds_mock, patch(
        "src.agentic_layer.claude_provider.build_claude_chat_model",
        side_effect=AssertionError("Claude must not be built when provider=deepseek"),
    ):
        result = SiteScoutLLMClientFactory.build_haiku_chat_llm(cfg)
    assert result is fake
    assert ds_mock.call_args.kwargs["model"] == "deepseek-chat"
    assert ds_mock.call_args.kwargs["role"] == "triage"


def test_missing_deepseek_key_falls_back_to_claude(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WTB_SITESCOUT_LLM_PROVIDER", "deepseek")
    sentinel = object()
    fallback_calls = {"n": 0}

    def fallback() -> Any:
        fallback_calls["n"] += 1
        return sentinel

    with patch(
        "src.agentic_layer.claude_provider.build_deepseek_model",
        side_effect=RuntimeError("DeepSeek requested but DEEPSEEK_API_KEY is missing."),
    ):
        result = SiteScoutLLMClientFactory.build_triage_or_fallback(fallback=fallback)
    assert result is sentinel  # graceful fallback to the Claude reasoning LLM
    assert fallback_calls["n"] == 1


def test_injected_builder_wins_over_provider_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WTB_SITESCOUT_LLM_PROVIDER", "deepseek")
    fake = object()
    cfg = SiteScoutLLMClientFactory.triage_config()
    with patch(
        "src.agentic_layer.claude_provider.build_deepseek_model",
        side_effect=AssertionError("DeepSeek must not be built when a builder is injected"),
    ):
        result = SiteScoutLLMClientFactory.build_haiku_chat_llm(
            cfg, builder=lambda **_: fake
        )
    assert result is fake


# ── Lever 5: reasoning-model knob ───────────────────────────────────────────
def test_reasoning_model_knob_overrides_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WTB_SITESCOUT_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("WTB_SITESCOUT_REASONING_MODEL", "claude-haiku-4-5-20251001")
    fake = object()
    with patch(
        "src.agentic_layer.claude_provider.require_llm_api_key",
        return_value=None,
    ), patch(
        "src.agentic_layer.claude_provider.build_claude_chat_model",
        return_value=fake,
    ) as build_mock, patch(
        "src.agentic_layer.claude_provider.build_reasoning_model",
        side_effect=AssertionError("default reasoning model must not be used when knob is set"),
    ):
        result = SiteScoutLLMClientFactory.build_reasoning_llm()
    assert result is fake
    assert build_mock.call_args.kwargs["model"] == "claude-haiku-4-5-20251001"


def test_reasoning_uses_default_when_no_knob(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WTB_SITESCOUT_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("WTB_SITESCOUT_REASONING_MODEL", raising=False)
    fake = object()
    with patch(
        "src.agentic_layer.claude_provider.require_llm_api_key",
        return_value=None,
    ), patch(
        "src.agentic_layer.claude_provider.build_reasoning_model",
        return_value=fake,
    ) as reasoning_mock:
        result = SiteScoutLLMClientFactory.build_reasoning_llm()
    assert result is fake
    reasoning_mock.assert_called_once()


def test_reasoning_routes_to_deepseek(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WTB_SITESCOUT_LLM_PROVIDER", "deepseek")
    monkeypatch.delenv("WTB_SITESCOUT_REASONING_MODEL", raising=False)
    fake = object()
    with patch(
        "src.agentic_layer.claude_provider.build_deepseek_model",
        return_value=fake,
    ) as ds_mock:
        result = SiteScoutLLMClientFactory.build_reasoning_llm()
    assert result is fake
    assert ds_mock.call_args.kwargs["model"] == "deepseek-reasoner"
    assert ds_mock.call_args.kwargs["role"] == "reasoning"
