"""P6.4 — Pre-qualify quota=0 filter tests.

The Approval Gate enforces ``per_category_quotas`` POST-qualify — every
POME candidate burned LLM tokens in run ``20260530T161130Z`` only to be
rejected as ``quota_exceeded``. P6.4 drops strict-zero-quota candidates
BEFORE qualify.

Locked invariants:

  1. ``_resolve_strict_zero_quota_categories`` returns ``set()`` when
     ``WTB_QUOTA_STRATEGY != "strict"`` (fill_down can re-allocate, so
     zeroes don't mean "never qualify").
  2. ``_filter_strict_zero_quota`` keeps every candidate when env is
     unset (legacy run / no manifest).
  3. ``_filter_strict_zero_quota`` drops only the matching categories
     when strict mode + zero quota is active; other categories survive.
"""
from __future__ import annotations

import json

import pytest

from src.agentic_layer.site_scout_agent import SiteScoutAgent


def _row(category: str) -> tuple[str, str, dict, str]:
    return ("maps_provider", "brightdata", {"name": f"Mill {category}", "optimizer_category": category}, "evidence")


def test_resolver_empty_when_strategy_not_strict(monkeypatch):
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "fill_down")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", json.dumps({"pome": 0, "poultry": 0}))
    assert SiteScoutAgent._resolve_strict_zero_quota_categories() == set()


def test_resolver_picks_only_zero_categories_when_strict(monkeypatch):
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", json.dumps({
        "pome": 0,
        "poultry": 0,
        "food_waste": 80,
        "agro_industrial": 50,
    }))
    assert SiteScoutAgent._resolve_strict_zero_quota_categories() == {"pome", "poultry"}


def test_resolver_returns_empty_when_env_unset(monkeypatch):
    monkeypatch.delenv("WTB_QUOTA_STRATEGY", raising=False)
    monkeypatch.delenv("WTB_PER_CATEGORY_QUOTAS_JSON", raising=False)
    assert SiteScoutAgent._resolve_strict_zero_quota_categories() == set()


def test_filter_drops_only_zero_quota_categories(monkeypatch):
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", json.dumps({
        "pome": 0,
        "poultry": 0,
        "food_waste": 80,
    }))
    candidates = [
        _row("pome"),
        _row("poultry"),
        _row("food_waste"),
        _row("agro_industrial"),
        _row("horeca_basin"),
    ]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(candidates)
    kept_cats = {row[2]["optimizer_category"] for row in kept}
    assert kept_cats == {"food_waste", "agro_industrial", "horeca_basin"}
    assert dropped == 2  # pome + poultry


def test_filter_no_op_under_fill_down_strategy(monkeypatch):
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "fill_down")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", json.dumps({"pome": 0}))
    candidates = [_row("pome"), _row("food_waste")]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(candidates)
    assert len(kept) == 2
    assert dropped == 0


def test_filter_no_op_when_env_unset(monkeypatch):
    monkeypatch.delenv("WTB_QUOTA_STRATEGY", raising=False)
    monkeypatch.delenv("WTB_PER_CATEGORY_QUOTAS_JSON", raising=False)
    candidates = [_row("pome"), _row("food_waste"), _row("agro_industrial")]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(candidates)
    assert len(kept) == 3
    assert dropped == 0


def test_filter_handles_malformed_env(monkeypatch):
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", "not valid json {")
    candidates = [_row("pome"), _row("food_waste")]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(candidates)
    # Malformed env → fail safe → keep everything.
    assert len(kept) == 2
    assert dropped == 0
