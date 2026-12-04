"""P7 — Manifest-driven active-category selector + category preservation tests.

Locks the production-readiness contract:

  1. The discovery-plan generator emits one target per *active* category
     (manifest ∩ corpus ∩ quota > 0) — NOT a hardcoded {pome, poultry}.
  2. ``_optimizer_category_for_role`` preserves any corpus category the
     LLM emits — it must NOT silently coerce ``food_waste`` back to
     ``pome`` because of the thermo_role.
  3. ``normalize_feedstock_plan`` round-trips a 4-category plan
     end-to-end with all 4 ``optimizer_category`` values intact.

These three invariants are why ``20260530T203035Z`` produced 0 non-palm
candidates under HARD ZERO POME+poultry — fixing them is the whole P7
delivery.
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from src.agentic_layer.feedstock_heuristics import (
    _categories_to_emit,
    _known_categories,
    _optimizer_category_for_role,
    normalize_feedstock_plan,
    reset_categories_cache,
)


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch):
    """Each test starts with a clean env + a fresh corpus cache."""
    for k in (
        "WTB_PER_CATEGORY_QUOTAS_JSON",
        "WTB_QUOTA_STRATEGY",
        "WTB_DISCOVERY_CATEGORIES",
    ):
        monkeypatch.delenv(k, raising=False)
    reset_categories_cache()
    yield
    reset_categories_cache()


# ─────────────────────────────────────────────────────────────────────
# 1 · _known_categories — must come from the corpus
# ─────────────────────────────────────────────────────────────────────


def test_known_categories_loads_full_corpus():
    """The corpus YAMLs are the truth set — at minimum the 6 PO categories."""
    cats = _known_categories()
    assert {"pome", "poultry", "food_waste", "municipal_organic",
            "agro_industrial", "horeca_basin"} <= cats


# ─────────────────────────────────────────────────────────────────────
# 2 · _categories_to_emit — manifest precedence
# ─────────────────────────────────────────────────────────────────────


def test_strict_zero_quota_drops_zero_categories(monkeypatch):
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", json.dumps({
        "pome": 0,
        "poultry": 0,
        "food_waste": 80,
        "municipal_organic": 60,
        "agro_industrial": 50,
        "horeca_basin": 50,
    }))
    cats = _categories_to_emit()
    assert "pome" not in cats
    assert "poultry" not in cats
    assert {"food_waste", "municipal_organic", "agro_industrial", "horeca_basin"} <= set(cats)


def test_fill_down_strategy_keeps_zero_quota_categories(monkeypatch):
    """Under fill_down, even quota=0 categories are emitted because the
    gate can re-allocate from the global ceiling."""
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "fill_down")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", json.dumps({
        "pome": 0,
        "poultry": 50,
    }))
    cats = _categories_to_emit()
    assert set(cats) == {"pome", "poultry"}


def test_legacy_env_override_still_honoured(monkeypatch):
    monkeypatch.setenv("WTB_DISCOVERY_CATEGORIES", "food_waste,horeca_basin")
    cats = _categories_to_emit()
    assert cats == ["food_waste", "horeca_basin"]


def test_default_with_no_env_is_full_corpus(monkeypatch):
    cats = _categories_to_emit()
    # No env → use the corpus. At minimum all 6 PO categories.
    assert {"pome", "poultry", "food_waste", "municipal_organic",
            "agro_industrial", "horeca_basin"} <= set(cats)


def test_malformed_quota_json_falls_back_safely(monkeypatch):
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", "not-json{")
    cats = _categories_to_emit()
    # Should fall through to corpus defaults, not crash.
    assert {"pome", "poultry"} <= set(cats)


def test_legacy_env_also_respects_strict_zero(monkeypatch):
    """When BOTH env vars are set + strategy=strict, the env-driven
    fallback also drops quota=0 categories."""
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv("WTB_PER_CATEGORY_QUOTAS_JSON", json.dumps({
        "pome": 0,
        "poultry": 0,
        "food_waste": 80,
    }))
    monkeypatch.setenv("WTB_DISCOVERY_CATEGORIES", "pome,poultry,food_waste")
    # The manifest path resolves first, so we should get only food_waste.
    cats = _categories_to_emit()
    assert "pome" not in cats
    assert "poultry" not in cats
    assert "food_waste" in cats


# ─────────────────────────────────────────────────────────────────────
# 3 · _optimizer_category_for_role — preserve LLM-emitted category
# ─────────────────────────────────────────────────────────────────────


def test_optimizer_category_preserves_corpus_match():
    """LLM emits `food_waste` → keep it as `food_waste`, NOT coerce to `pome`."""
    assert _optimizer_category_for_role("carbon_rich", "food_waste") == "food_waste"
    assert _optimizer_category_for_role("nitrogen_rich", "agro_industrial") == "agro_industrial"
    assert _optimizer_category_for_role("carbon_rich", "horeca_basin") == "horeca_basin"


def test_optimizer_category_legacy_fallback_for_unknown_explicit():
    """Garbage explicit value → fall back to role-based heuristic."""
    assert _optimizer_category_for_role("carbon_rich", "garbage_string") == "pome"
    assert _optimizer_category_for_role("nitrogen_rich", "garbage_string") == "poultry"
    assert _optimizer_category_for_role("carbon_rich", None) == "pome"


def test_optimizer_category_pome_poultry_still_work():
    """The legacy {pome, poultry} contract is preserved for back-compat."""
    assert _optimizer_category_for_role("carbon_rich", "pome") == "pome"
    assert _optimizer_category_for_role("nitrogen_rich", "poultry") == "poultry"


# ─────────────────────────────────────────────────────────────────────
# 4 · normalize_feedstock_plan — round-trip 4-category plan
# ─────────────────────────────────────────────────────────────────────


def test_normalize_plan_preserves_multi_category_targets():
    """An incoming plan with 4 distinct optimizer_category values must
    survive normalization with all 4 values intact."""
    raw_plan = {
        "version": "1.0",
        "status": "ready",
        "source": "llm_coordinate_scout",
        "targets": [
            {
                "target_id": "food_waste_region_a",
                "thermo_role": "carbon_rich",
                "optimizer_category": "food_waste",
                "reference_feedstock": "kitchen waste",
                "maps_queries": ["food court", "central kitchen"],
                "search_terms": ["food court", "central kitchen"],
                "rationale": "anchor sits next to a food-court basin",
            },
            {
                "target_id": "agro_industrial_region_a",
                "thermo_role": "carbon_rich",
                "optimizer_category": "agro_industrial",
                "reference_feedstock": "slaughterhouse blood",
                "maps_queries": ["abattoir", "slaughterhouse"],
                "search_terms": ["abattoir", "slaughterhouse"],
                "rationale": "anchor is 12 km from the Example Town abattoir",
            },
            {
                "target_id": "municipal_organic_region_a",
                "thermo_role": "carbon_rich",
                "optimizer_category": "municipal_organic",
                "reference_feedstock": "MSW organic fraction",
                "maps_queries": ["mrf", "transfer station"],
                "search_terms": ["mrf", "transfer station"],
                "rationale": "anchor is downtown",
            },
            {
                "target_id": "horeca_basin_region_a",
                "thermo_role": "carbon_rich",
                "optimizer_category": "horeca_basin",
                "reference_feedstock": "restaurant grease + organic",
                "maps_queries": ["hawker centre", "restaurant"],
                "search_terms": ["hawker centre", "restaurant"],
                "rationale": "CITYT has a dense F&B basin",
            },
        ],
    }
    normalized = normalize_feedstock_plan(
        raw_plan, anchor_site={"lat": 10.5, "lon": 20.5}, radius_km=100.0
    )
    cats = {t["optimizer_category"] for t in normalized["targets"]}
    assert cats == {"food_waste", "agro_industrial", "municipal_organic", "horeca_basin"}
    # No POME/poultry coercion.
    assert "pome" not in cats
    assert "poultry" not in cats


def test_normalize_plan_legacy_fallback_unchanged():
    """A plan with no optimizer_category set still gets the legacy
    role-based default — preserves byte-for-byte replay determinism."""
    raw_plan = {
        "targets": [
            {
                "target_id": "carbon_target",
                "thermo_role": "carbon_rich",
                "maps_queries": ["palm mill", "oil mill"],
                "search_terms": ["palm mill"],
            },
            {
                "target_id": "nitrogen_target",
                "thermo_role": "nitrogen_rich",
                "maps_queries": ["chicken farm"],
                "search_terms": ["chicken farm"],
            },
        ],
    }
    normalized = normalize_feedstock_plan(
        raw_plan, anchor_site={"lat": 10.5, "lon": 20.5}, radius_km=100.0
    )
    cats = {t["optimizer_category"] for t in normalized["targets"]}
    assert cats == {"pome", "poultry"}
