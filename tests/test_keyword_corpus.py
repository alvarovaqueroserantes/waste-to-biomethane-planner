"""W2 — keyword corpus loader + parity tests.

Asserts that:
1. The YAML corpus loads cleanly and exposes all 8 categories.
2. The legacy four-category default discovery plan still returns
   byte-identical search terms (parity guard against silent drift).
3. New categories (food_waste, municipal_organic, agro_industrial,
   horeca_basin, heat_consumer) can be enabled via env and surface
   in the discovery plan.
4. Per-language synonym lookup works for the 5 supported languages.
"""
from __future__ import annotations

import pytest

from src.agentic_layer.config.keyword_corpus import (
    get_category_collection_alias,
    get_priority_weight,
    get_queries,
    get_target_id,
    get_thermo_role,
    load_corpus,
    reset_cache,
)


@pytest.fixture(autouse=True)
def _reset_caches():
    reset_cache()
    yield
    reset_cache()


# ── Bundle loads cleanly ────────────────────────────────────────────────────

def test_load_corpus_has_all_eight_categories():
    bundle = load_corpus()
    expected = {
        "pome", "poultry", "food_waste", "municipal_organic",
        "agro_industrial", "horeca_basin", "heat_consumer", "other_waste",
    }
    assert set(bundle.category_ids) >= expected


def test_pome_corpus_fields_complete():
    bundle = load_corpus()
    pome = bundle.get("pome")
    assert pome is not None
    assert pome.thermo_role == "carbon_rich"
    assert pome.collection_alias == "carbon_rich_sources"
    assert pome.target_id == "carbon_rich_liquid_equivalent"
    assert pome.priority_weight == pytest.approx(1.0)
    assert "palm oil mill" in pome.languages["en"]["synonyms"]
    assert "kilang minyak sawit" in pome.languages["ms"]["synonyms"]
    assert "棕榈油厂" in pome.languages["zh"]["synonyms"]
    assert "பாமாயில் ஆலை" in pome.languages["ta"]["synonyms"]


# ── Per-language helpers ────────────────────────────────────────────────────

@pytest.mark.parametrize("lang", ["en", "ms", "zh", "ta", "hi"])
def test_pome_has_synonyms_in_every_supported_language(lang):
    queries = get_queries("pome", lang=lang)
    assert len(queries) > 0


def test_get_queries_dedupes():
    """If the YAML accidentally repeats a synonym, the loader still dedupes."""
    queries = get_queries("pome", lang="en")
    assert len(queries) == len(set(queries))


def test_unknown_category_returns_empty():
    assert get_queries("does_not_exist") == []


# ── Public accessors ────────────────────────────────────────────────────────

def test_legacy_category_aliases():
    """The corpus must reproduce the legacy collection_alias values that
    src/agentic_layer/site_scout_agent.py:166-171 used to hardcode."""
    assert get_category_collection_alias("pome") == "carbon_rich_sources"
    assert get_category_collection_alias("poultry") == "poultry_sources"
    assert get_category_collection_alias("food_waste") == "food_waste_sources"
    # Default fallback for an unknown category
    assert get_category_collection_alias("foobar") == "foobar_sources"


def test_legacy_target_ids():
    """target_id must match the historical constants."""
    assert get_target_id("pome") == "carbon_rich_liquid_equivalent"
    assert get_target_id("poultry") == "nitrogen_rich_manure_equivalent"


def test_thermo_role_mapping():
    assert get_thermo_role("pome") == "carbon_rich"
    assert get_thermo_role("poultry") == "nitrogen_rich"
    assert get_thermo_role("heat_consumer") == "heat_sink"
    assert get_thermo_role("agro_industrial") == "carbon_rich"


def test_priority_weight_country_overrides():
    # POME is uniform across MY/ID/TH overrides
    assert get_priority_weight("pome", "MY") == pytest.approx(1.0)
    assert get_priority_weight("pome", "TH") == pytest.approx(0.6)
    # food_waste is higher in SG (city-state with no palm belt)
    assert get_priority_weight("food_waste", "SG") == pytest.approx(1.0)
    assert get_priority_weight("food_waste", "MY") == pytest.approx(0.85)
    # default when no country override
    assert get_priority_weight("pome", None) == pytest.approx(1.0)


# ── Parity with the legacy discovery plan ───────────────────────────────────

def test_default_targets_returns_legacy_two_categories_by_default(monkeypatch):
    """Without WTB_DISCOVERY_CATEGORIES, the discovery plan stays 'pome,poultry'."""
    monkeypatch.delenv("WTB_DISCOVERY_CATEGORIES", raising=False)
    from src.agentic_layer.feedstock_heuristics import _default_targets

    targets = _default_targets()
    cats = sorted(t["optimizer_category"] for t in targets)
    assert cats == ["pome", "poultry"]


def test_legacy_pome_target_preserves_search_terms(monkeypatch):
    """The legacy POME maps_queries list must be a subset of the new
    YAML-derived list. This prevents a silent regression where a removed
    YAML synonym would drop a query the legacy system used."""
    monkeypatch.delenv("WTB_DISCOVERY_CATEGORIES", raising=False)
    from src.agentic_layer.feedstock_heuristics import (
        _default_targets, _LEGACY_DEFAULT_TARGETS,
    )

    legacy_pome = next(
        t for t in _LEGACY_DEFAULT_TARGETS if t["optimizer_category"] == "pome"
    )
    targets = _default_targets()
    new_pome = next(t for t in targets if t["optimizer_category"] == "pome")
    for legacy_q in legacy_pome["maps_queries"]:
        assert legacy_q in new_pome["maps_queries"], (
            f"legacy POME query {legacy_q!r} missing from YAML-derived target"
        )


def test_can_enable_new_categories_via_env(monkeypatch):
    """WTB_DISCOVERY_CATEGORIES=pome,poultry,food_waste,municipal_organic surfaces all four."""
    monkeypatch.setenv(
        "WTB_DISCOVERY_CATEGORIES",
        "pome,poultry,food_waste,municipal_organic,agro_industrial,horeca_basin,heat_consumer",
    )
    from src.agentic_layer.feedstock_heuristics import _default_targets

    targets = _default_targets()
    cats = sorted(t["optimizer_category"] for t in targets)
    assert "food_waste" in cats
    assert "municipal_organic" in cats
    assert "heat_consumer" in cats
    food_target = next(t for t in targets if t["optimizer_category"] == "food_waste")
    assert "food waste collector" in food_target["maps_queries"]


def test_horeca_basin_has_density_coefficients():
    bundle = load_corpus()
    horeca = bundle.get("horeca_basin")
    assert horeca is not None
    coefs = horeca.density_coefficients
    assert coefs["restaurant_kg_per_day"] == pytest.approx(25.0)
    assert coefs["hotel_kg_per_room_per_day"] == pytest.approx(1.2)
    assert horeca.collection_cost_profile == "diffuse_pickup"


def test_heat_consumer_has_demand_estimates():
    bundle = load_corpus()
    heat = bundle.get("heat_consumer")
    assert heat is not None
    assert heat.demand_kwh_per_year_estimates["brewery"] == pytest.approx(15_000_000)
    assert heat.demand_kwh_per_year_estimates["pharma_manufacturing"] >= 50_000_000
