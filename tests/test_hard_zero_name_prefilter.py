"""P9.A1 — HARD ZERO name-token prefilter regression tests.

Run ``20260530T221941Z`` shipped 11 palm-named mills approved under
``agro_industrial`` despite ``per_category_quotas={pome: 0, ...,
quota_strategy: strict}``. The category-field check in
``_filter_strict_zero_quota`` only inspects ``optimizer_category``;
upstream classifiers had labelled the palm mills ``agro_industrial`` (the
closest non-zero bucket), bypassing the filter. P9.A1 adds a
name-regex second pass so any candidate whose company_name matches an
excluded category's tokens is dropped — *regardless* of what the
upstream classifier said.

These tests pin three invariants:

1. The Sindora Palm Oil Mill case (the original leak) is now dropped
   when ``pome=0, strict``.
2. The poultry case (``Reban Ayam Cluster``) is dropped when
   ``poultry=0, strict``.
3. A genuine food-waste candidate is NOT dropped when ``pome=0`` (no
   spurious exclusions of legitimate candidates).
"""
from __future__ import annotations

import json

import pytest

from src.agentic_layer.site_scout_agent import SiteScoutAgent
from src.agentic_layer.specialists import (
    EXCLUSION_NAME_PATTERNS,
    name_matches_excluded_category,
)


def _row(name: str, category: str) -> tuple[str, str, dict, str]:
    """Build a `(source_type, provider_name, listing, web_evidence)` row
    matching the shape the qualify pipeline produces."""
    return (
        "maps_provider",
        "brightdata_dataset",
        {
            "company_name": name,
            "name": name,
            "optimizer_category": category,
        },
        "",
    )


# ── Direct regex coverage ──────────────────────────────────────────────


@pytest.mark.parametrize(
    "name",
    [
        "Sindora Palm Oil Mill",
        "Kilang Sawit Lok Heng",
        "Ulu Sebol Palm Oil Mill",
        "PARIT YAANI OIL PALM LTD",
        "BODYB Licensed Mill",
        "Kelapa Sawit Bukit Lawiang",
    ],
)
def test_palm_name_matches_pome_exclusion(name):
    assert name_matches_excluded_category(name, "pome") is True


@pytest.mark.parametrize(
    "name",
    [
        "Donlark Poultry Farm",
        "Reban Ayam Cluster",
        "BS Layer Farm",
        "Hong Seng Egg Farm",
        "Broiler Producer LTD",
    ],
)
def test_poultry_name_matches_poultry_exclusion(name):
    assert name_matches_excluded_category(name, "poultry") is True


@pytest.mark.parametrize(
    "name",
    [
        "Example Town Food Court Cluster",
        "Example Town Municipal MRF",
        "Example Industrial Park Hawker Centre",
        "Slaughterhouse Example Town",
        "Penggilingan Beras Pak'de",
    ],
)
def test_non_palm_non_poultry_does_not_match(name):
    assert name_matches_excluded_category(name, "pome") is False
    assert name_matches_excluded_category(name, "poultry") is False


def test_unknown_excluded_category_is_noop():
    """An excluded category we don't have a regex for must never match."""
    assert name_matches_excluded_category("anything", "made_up_category") is False
    assert name_matches_excluded_category("anything", "") is False


# ── Full filter regression — the Sindora leak ──────────────────────────


def test_sindora_palm_oil_leak_is_closed(monkeypatch):
    """The flagship leak case from run 20260530T221941Z: a palm-oil mill
    classified `agro_industrial` upstream gets dropped at the filter."""
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv(
        "WTB_PER_CATEGORY_QUOTAS_JSON",
        json.dumps({
            "pome": 0,
            "poultry": 0,
            "food_waste": 80,
            "agro_industrial": 50,
        }),
    )
    rows = [
        _row("Sindora Palm Oil Mill", "agro_industrial"),       # LEAK — must be dropped
        _row("Example Town Oil Palm Processing S/B", "agro_industrial"),  # LEAK — must be dropped
        _row("Example Town Food Court", "food_waste"),               # KEEP
    ]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(rows)
    kept_names = {r[2]["company_name"] for r in kept}
    assert "Sindora Palm Oil Mill" not in kept_names
    assert "Example Town Oil Palm Processing S/B" not in kept_names
    assert "Example Town Food Court" in kept_names
    assert dropped == 2


def test_poultry_leak_is_closed(monkeypatch):
    """Same shape for poultry: a poultry farm classified
    `food_waste` upstream is dropped when poultry quota is zero."""
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv(
        "WTB_PER_CATEGORY_QUOTAS_JSON",
        json.dumps({"poultry": 0, "food_waste": 80}),
    )
    rows = [
        _row("Reban Ayam Cluster Kahang", "food_waste"),    # LEAK
        _row("Example Town Hawker Centre", "food_waste"),         # KEEP
    ]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(rows)
    kept_names = {r[2]["company_name"] for r in kept}
    assert "Reban Ayam Cluster Kahang" not in kept_names
    assert "Example Town Hawker Centre" in kept_names
    assert dropped == 1


def test_legitimate_candidates_not_falsely_excluded(monkeypatch):
    """Make sure the regex doesn't spuriously match legitimate food-waste
    / agro candidates. The fix must close the leak without raising the
    false-positive rate."""
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "strict")
    monkeypatch.setenv(
        "WTB_PER_CATEGORY_QUOTAS_JSON",
        json.dumps({"pome": 0, "poultry": 0, "food_waste": 80, "agro_industrial": 50}),
    )
    rows = [
        _row("Example Town Municipal MRF", "municipal_organic"),
        _row("Example Industrial Park Hawker Centre", "horeca_basin"),
        _row("Slaughterhouse Example Town", "agro_industrial"),
        _row("Penggilingan Beras Pak'de", "agro_industrial"),
    ]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(rows)
    assert dropped == 0
    assert len(kept) == 4


def test_filter_inactive_when_no_strict_quota(monkeypatch):
    """When quota_strategy != 'strict', the prefilter must be a no-op
    so legacy fill-down runs are unaffected."""
    monkeypatch.setenv("WTB_QUOTA_STRATEGY", "fill_down")
    monkeypatch.setenv(
        "WTB_PER_CATEGORY_QUOTAS_JSON",
        json.dumps({"pome": 0, "food_waste": 80}),
    )
    rows = [
        _row("Sindora Palm Oil Mill", "agro_industrial"),
        _row("Example Town Food Court", "food_waste"),
    ]
    kept, dropped = SiteScoutAgent._filter_strict_zero_quota(rows)
    assert dropped == 0
    assert len(kept) == 2


# ── Pattern hygiene ────────────────────────────────────────────────────


def test_exclusion_patterns_are_compiled_regex():
    for cat, pattern in EXCLUSION_NAME_PATTERNS.items():
        assert hasattr(pattern, "search"), f"{cat} pattern is not compiled"
        assert pattern.flags & 2, f"{cat} pattern should be case-insensitive"


def test_pome_and_poultry_have_explicit_patterns():
    """The two categories the platform's strictest exclusion runs target
    must always be in the registry. New categories can be added; these
    two must not be removed."""
    assert "pome" in EXCLUSION_NAME_PATTERNS
    assert "poultry" in EXCLUSION_NAME_PATTERNS
