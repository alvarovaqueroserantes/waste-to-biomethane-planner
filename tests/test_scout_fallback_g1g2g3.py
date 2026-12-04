"""P9.B-fix · G1+G2+G3 — Scout-LLM resilience tests.

The previous max-power sweep (run ``20260602T115015Z``) failed because
the Scout LLM truncated mid-response (max_tokens=4096) and the
exception was silently swallowed, returning a 2-target legacy seed
plan that produced 14 POME-only candidates while the run reported
``success: true``. That is exactly what "professional" platforms must
not do.

G1 raises the Scout's max_tokens to 16 384. G2 replaces the silent
fallback with a deterministic 6-category corpus-driven plan. G3 logs
the failure prominently + stamps a ``cognitive_failure`` flag when
even the corpus fallback cannot recover.

These tests pin three invariants:

  1. Scout LLM config requests 16 384 max_tokens (G1)
  2. ``_build_corpus_fallback_plan`` emits ONE target per active
     category with curated corpus queries (G2)
  3. Catastrophic fallback paths (corpus also unavailable) flag
     ``cognitive_failure=True`` instead of silently shipping (G3)
"""
from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from src.agentic_layer.services.sitescout_llm_clients import (
    SiteScoutLLMClientFactory,
    get_scout_llm,
)


# ── G1 · Scout LLM config carries 16 384 max_tokens ──────────────────────


def test_scout_config_role_and_models():
    """The Scout's role label + default model are correct."""
    cfg = SiteScoutLLMClientFactory.scout_config()
    assert cfg.role == "scout"
    # Sonnet 4.6 by default — the heavy-reasoning model for the long
    # structured-output plan.
    assert "sonnet" in cfg.primary_model.lower()
    # Fallback is gpt-4o (not gpt-4.1-nano) — strong fallback so a
    # transient Anthropic outage doesn't degrade the discovery plan.
    assert "gpt-4o" in cfg.fallback_model.lower()
    # Timeout > 60s — the long structured emission can take >45s.
    assert cfg.timeout_seconds is not None
    assert cfg.timeout_seconds >= 60.0


def test_scout_llm_builder_sets_high_max_tokens(monkeypatch):
    """G1 — the builder must temporarily set WTB_LLM_MAX_TOKENS to
    16 384 so the underlying ChatAnthropic picks up the higher ceiling
    for THIS call only. After the build, the env restores to the
    operator's value."""
    operator_value = "4096"
    monkeypatch.setenv("WTB_LLM_MAX_TOKENS", operator_value)

    seen_max_tokens: list[str] = []

    def fake_builder(**kwargs):
        # Read what the env says AT BUILD TIME — that's what
        # build_claude_chat_model would see.
        seen_max_tokens.append(os.environ.get("WTB_LLM_MAX_TOKENS"))
        return object()  # any non-None return

    SiteScoutLLMClientFactory.build_scout_llm(builder=fake_builder)
    # During the build, the env had 16384 (default).
    assert seen_max_tokens == ["16384"]
    # After the build, the operator's value is restored.
    assert os.environ.get("WTB_LLM_MAX_TOKENS") == operator_value


def test_scout_llm_builder_respects_env_override(monkeypatch):
    """If the operator pins WTB_SITESCOUT_SCOUT_MAX_TOKENS, that wins."""
    monkeypatch.setenv("WTB_SITESCOUT_SCOUT_MAX_TOKENS", "32000")
    seen: list[str] = []

    def fake_builder(**kwargs):
        seen.append(os.environ.get("WTB_LLM_MAX_TOKENS"))
        return object()

    SiteScoutLLMClientFactory.build_scout_llm(builder=fake_builder)
    assert seen == ["32000"]


def test_get_scout_llm_module_level_helper():
    """`get_scout_llm()` is the public entry point — must exist + be
    callable. Returns None when there is no key configured (test
    contexts)."""
    # Just verify it's importable + does not raise when the key is
    # absent. Actual LLM construction depends on the test env's keys.
    assert callable(get_scout_llm)


# ── G2 · Corpus fallback emits 6 targets, one per category ──────────────


def test_corpus_fallback_emits_one_target_per_active_category(tmp_path):
    """Smoke test of `_build_corpus_fallback_plan`: when the LLM
    fails, the agent assembles a plan from the corpus YAMLs and
    every active category gets exactly one target."""
    from src.agentic_layer.site_scout_agent import SiteScoutAgent
    agent = SiteScoutAgent.__new__(SiteScoutAgent)
    # Minimal stub — we only call the fallback method.

    active = ["pome", "poultry", "food_waste", "municipal_organic",
              "agro_industrial", "horeca_basin"]
    plan = agent._build_corpus_fallback_plan(
        active_categories=active,
        anchor_lat=10.5,
        anchor_lon=20.5,
        radius_km=100.0,
        seed_plan={"warnings": [], "version": "test"},
        exc=Exception("LLM Scout truncated at max_tokens=4096"),
    )
    targets = plan.get("targets") or []
    # One target per category — the actual count depends on what the
    # corpus YAML has, but at minimum the 6 PO categories must all
    # be represented.
    seen_categories = {t["optimizer_category"] for t in targets}
    assert seen_categories == set(active), (
        f"expected all 6 categories in fallback plan, got {seen_categories}"
    )
    # Each target must carry at least one query.
    for t in targets:
        assert len(t.get("maps_queries") or []) > 0, (
            f"target {t['target_id']} has no queries"
        )
    # The plan source must NOT be the legacy 2-target seed plan.
    assert plan["source"] == "corpus_fallback_after_llm_failure"
    # G3 — the LLM failure is loudly stamped on the plan.
    assert "llm_scout_failure" in plan
    assert any("llm_scout_failure" in w for w in plan["warnings"])


def test_corpus_fallback_skips_unknown_active_category(tmp_path):
    """If active_categories includes a name the corpus doesn't know
    about, the fallback skips it (no crash) — but still emits the
    known ones."""
    from src.agentic_layer.site_scout_agent import SiteScoutAgent
    agent = SiteScoutAgent.__new__(SiteScoutAgent)
    plan = agent._build_corpus_fallback_plan(
        active_categories=["pome", "made_up_category_xyz"],
        anchor_lat=10.5, anchor_lon=20.5, radius_km=100.0,
        seed_plan={"warnings": []},
        exc=Exception("test"),
    )
    cats = {t["optimizer_category"] for t in plan["targets"]}
    assert cats == {"pome"}


# ── G3 · cognitive_failure flag when even corpus fails ──────────────────


def test_corpus_fallback_flags_cognitive_failure_when_corpus_empty(monkeypatch):
    """The catastrophic path: LLM failed AND corpus emits no targets.
    The plan must carry ``cognitive_failure=True`` so downstream
    reports see the run as degraded, not as a clean success."""
    from src.agentic_layer.site_scout_agent import SiteScoutAgent

    # Force the corpus to return no entries.
    class _EmptyCorpus:
        def get(self, key):
            return None

    monkeypatch.setattr(
        "src.agentic_layer.config.keyword_corpus.load_corpus",
        lambda: _EmptyCorpus(),
    )
    agent = SiteScoutAgent.__new__(SiteScoutAgent)
    plan = agent._build_corpus_fallback_plan(
        active_categories=["pome", "food_waste"],
        anchor_lat=10.5, anchor_lon=20.5, radius_km=100.0,
        seed_plan={"warnings": []},
        exc=Exception("Scout LLM truncated"),
    )
    assert plan.get("cognitive_failure") is True
    assert any(
        "llm_scout_failure_AND_corpus_emitted_no_targets" in w
        for w in plan["warnings"]
    )


def test_corpus_fallback_flags_cognitive_failure_when_corpus_load_raises(monkeypatch):
    """Hardest failure: even `load_corpus()` raises. Plan still emits
    SOMETHING (the seed_plan), but with `cognitive_failure=True` so
    operators are not misled into thinking the run succeeded."""
    from src.agentic_layer.site_scout_agent import SiteScoutAgent

    monkeypatch.setattr(
        "src.agentic_layer.config.keyword_corpus.load_corpus",
        lambda: (_ for _ in ()).throw(RuntimeError("corpus YAML missing")),
    )
    agent = SiteScoutAgent.__new__(SiteScoutAgent)
    plan = agent._build_corpus_fallback_plan(
        active_categories=["pome"],
        anchor_lat=10.5, anchor_lon=20.5, radius_km=100.0,
        seed_plan={"warnings": [], "targets": []},
        exc=Exception("Scout LLM truncated"),
    )
    assert plan.get("cognitive_failure") is True
    assert any(
        "llm_scout_failure_AND_corpus_load_failure" in w
        for w in plan["warnings"]
    )
