"""P9.B-fix · F2 — Category-query router + plan-validator regression tests.

Run ``20260602T080750Z`` produced a plan where the ``pome`` target's
``maps_queries`` contained queries for rubber, rice, food, noodles, and
snacks — categories that should have been on ``agro_industrial`` or
``food_waste``. Every candidate matched against the ``pome`` target then
inherited ``optimizer_category=pome`` and the registry showed 15
candidates all stamped POME despite being food / industrial sites.

The router + validator are the hard guardrail on top of the LLM
prompt. These tests pin the routing decisions against the actual
broken queries from that run plus a few legitimate cases per category
so we never regress to the "POME catch-all" failure mode.
"""
from __future__ import annotations

import pytest

from src.agentic_layer.services.category_query_router import (
    CATEGORY_QUERY_TOKENS,
    classify_query,
    known_categories,
    validate_and_reroute_plan,
)


# ── classify_query ────────────────────────────────────────────────────────


@pytest.mark.parametrize("query, expected", [
    # POME — palm-oil only
    ("palm oil mill", "pome"),
    ("kilang sawit", "pome"),
    ("FFB processing plant", "pome"),
    ("oil palm processing plant", "pome"),
    ("palm oil refinery", "pome"),
    ("kelapa sawit Region A", "pome"),
    # Poultry
    ("poultry farm", "poultry"),
    ("chicken farm Region A", "poultry"),
    ("reban ayam cluster", "poultry"),
    ("broiler farm", "poultry"),
    ("egg farm Example Town", "poultry"),
    # Food waste
    ("food court Region A", "food_waste"),
    ("central kitchen", "food_waste"),
    ("school canteen network", "food_waste"),
    ("food waste collector", "food_waste"),
    # Municipal organic
    ("materials recovery facility", "municipal_organic"),
    ("MRF Region A", "municipal_organic"),
    ("transfer station Example Town", "municipal_organic"),
    ("AgencyH Region A", "municipal_organic"),
    # Agro-industrial
    ("rubber processing plant", "agro_industrial"),
    ("latex processing plant", "agro_industrial"),
    ("rice mill", "agro_industrial"),
    ("food processing plant", "agro_industrial"),
    ("noodle factory", "agro_industrial"),
    ("slaughterhouse Example Town", "agro_industrial"),
    ("brewery Region A", "agro_industrial"),
    ("dairy processing plant", "agro_industrial"),
    ("tofu factory Example Town", "agro_industrial"),
    ("fish processing", "agro_industrial"),
    ("starch factory cassava", "agro_industrial"),
    ("snack manufacturer", "agro_industrial"),
    # HORECA basin
    ("hawker centre Example Town", "horeca_basin"),
    ("mall food court Region A Example Town", "horeca_basin"),
    ("hotel cluster RegionL", "horeca_basin"),
    ("restaurant district CITYT", "horeca_basin"),
])
def test_classify_query_known_cases(query, expected):
    assert classify_query(query) == expected


@pytest.mark.parametrize("query", [
    "",
    "   ",
    "random gibberish here",
    "construction company",
    "telecommunications tower",
])
def test_classify_query_unknown_returns_none(query):
    assert classify_query(query) is None


# ── Regression against the actual leaks from run 20260602T080750Z ────────


def test_actual_failure_queries_route_to_correct_categories():
    """The specific queries Sonnet placed on the `pome` target during
    run 20260602T080750Z. Every one must classify to its true category."""
    cases = {
        "palm oil mill":              "pome",
        "palm oil refinery":          "pome",
        "palm kernel mill":           "pome",
        "oil palm processing plant":  "pome",
        "rubber processing plant":    "agro_industrial",   # was on pome
        "latex processing plant":     "agro_industrial",   # was on pome
        "rice mill":                  "agro_industrial",   # was on pome
        "rice husk processing":       "agro_industrial",   # was on pome
        "rice processing plant":      "agro_industrial",   # was on pome
        "food processing plant":      "agro_industrial",   # was on pome
    }
    for query, expected in cases.items():
        assert classify_query(query) == expected, (
            f"{query!r} should route to {expected}, got {classify_query(query)}"
        )


# ── validate_and_reroute_plan ────────────────────────────────────────────


def _target(target_id: str, category: str, queries: list[str]) -> dict:
    return {
        "target_id": target_id,
        "optimizer_category": category,
        "thermo_role": "carbon_rich",
        "maps_queries": list(queries),
        "search_terms": list(queries),
    }


def test_validator_no_op_on_clean_plan():
    """A plan whose queries already match their target's category passes
    through unchanged with an empty audit."""
    plan = {
        "targets": [
            _target("pome_region_a", "pome", ["palm oil mill", "kilang sawit"]),
            _target("food_waste_region_a", "food_waste", ["food court", "central kitchen"]),
        ],
    }
    repaired, audit = validate_and_reroute_plan(
        plan, active_categories=["pome", "food_waste"]
    )
    assert audit == []
    # Queries unchanged
    assert repaired["targets"][0]["maps_queries"] == ["palm oil mill", "kilang sawit"]
    assert repaired["targets"][1]["maps_queries"] == ["food court", "central kitchen"]


def test_validator_reroutes_the_20260602_leak():
    """Reproduces the actual failure mode from run 20260602T080750Z:
    the `pome` target carries rubber + rice + food queries. After
    validation, those queries move to `agro_industrial` and `pome`
    only carries palm queries."""
    plan = {
        "targets": [
            _target("pome_region_a", "pome", [
                "palm oil mill",
                "palm oil refinery",
                "rubber processing plant",   # belongs on agro_industrial
                "rice mill",                  # belongs on agro_industrial
                "food processing plant",     # belongs on agro_industrial
                "noodle factory",            # belongs on agro_industrial
            ]),
            _target("agro_industrial_region_a", "agro_industrial", [
                "slaughterhouse Example Town",
                "brewery Region A",
            ]),
            _target("food_waste_region_a", "food_waste", [
                "food court Region A",
            ]),
        ],
    }
    repaired, audit = validate_and_reroute_plan(
        plan, active_categories=["pome", "agro_industrial", "food_waste"]
    )
    # 4 mis-routed queries must have been rerouted.
    assert len(audit) == 4
    rerouted_queries = {row["query"] for row in audit}
    assert rerouted_queries == {
        "rubber processing plant", "rice mill",
        "food processing plant", "noodle factory",
    }
    for row in audit:
        assert row["action"] == "rerouted"
        assert row["from_category"] == "pome"
        assert row["to_category"] == "agro_industrial"

    # POME target now carries ONLY palm queries.
    pome_target = next(t for t in repaired["targets"] if t["optimizer_category"] == "pome")
    assert set(pome_target["maps_queries"]) == {"palm oil mill", "palm oil refinery"}
    # search_terms mirrors maps_queries (no fallback poisoning).
    assert set(pome_target["search_terms"]) == {"palm oil mill", "palm oil refinery"}

    # agro_industrial target absorbed the rerouted queries.
    agro_target = next(t for t in repaired["targets"] if t["optimizer_category"] == "agro_industrial")
    assert "rubber processing plant" in agro_target["maps_queries"]
    assert "rice mill" in agro_target["maps_queries"]
    assert "food processing plant" in agro_target["maps_queries"]
    assert "noodle factory" in agro_target["maps_queries"]
    # Original agro queries preserved.
    assert "slaughterhouse Example Town" in agro_target["maps_queries"]
    assert "brewery Region A" in agro_target["maps_queries"]


def test_validator_dedups_within_target():
    """If a query is already present on the target it's being rerouted
    to, the validator must not duplicate it."""
    plan = {
        "targets": [
            _target("pome_region_a", "pome", ["palm oil mill", "rice mill"]),
            _target("agro_industrial_region_a", "agro_industrial",
                    ["rice mill", "brewery"]),
        ],
    }
    repaired, audit = validate_and_reroute_plan(
        plan, active_categories=["pome", "agro_industrial"]
    )
    agro_target = next(t for t in repaired["targets"] if t["optimizer_category"] == "agro_industrial")
    # rice mill appears exactly once (not duplicated).
    assert agro_target["maps_queries"].count("rice mill") == 1


def test_validator_drops_queries_with_no_active_destination():
    """If a query belongs to a category that is NOT in the active set,
    the validator drops it rather than poisoning the wrong target."""
    plan = {
        "targets": [
            _target("pome_region_a", "pome", [
                "palm oil mill",
                "hawker centre",   # belongs to horeca_basin — not active
            ]),
        ],
    }
    repaired, audit = validate_and_reroute_plan(
        plan, active_categories=["pome"]
    )
    assert len(audit) == 1
    assert audit[0]["action"] == "dropped_inactive_target"
    pome_target = repaired["targets"][0]
    assert pome_target["maps_queries"] == ["palm oil mill"]


def test_unknown_queries_stay_on_original_target():
    """A query the router cannot classify must be kept on its current
    target (no silent data loss). Operators can review via the queue."""
    plan = {
        "targets": [
            _target("pome_region_a", "pome", [
                "palm oil mill",
                "random_unknown_keyword",
            ]),
        ],
    }
    repaired, audit = validate_and_reroute_plan(plan, active_categories=["pome"])
    assert audit == []
    assert repaired["targets"][0]["maps_queries"] == ["palm oil mill", "random_unknown_keyword"]


# ── Vocabulary hygiene ────────────────────────────────────────────────────


def test_every_category_has_tokens():
    assert set(CATEGORY_QUERY_TOKENS) == {
        "pome", "poultry", "food_waste", "municipal_organic",
        "agro_industrial", "horeca_basin",
    }
    for cat, tokens in CATEGORY_QUERY_TOKENS.items():
        assert tokens, f"{cat} has no tokens"


def test_known_categories_returns_tuple_of_six():
    cats = known_categories()
    assert len(cats) == 6
    assert "pome" in cats and "horeca_basin" in cats
