"""Tests for the S1 ISIC Rev. 4 resolver."""
from __future__ import annotations

import pytest

from src.agentic_layer.services.isic_resolver import (
    all_known_categories,
    category_to_isic,
    isic_metadata,
    isic_to_categories,
    reset_cache,
)


@pytest.fixture(autouse=True)
def _clean():
    reset_cache()
    yield
    reset_cache()


# ── Forward lookups ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("category,expected", [
    ("pome", "1030"),
    ("poultry", "0146"),
    ("food_waste", "3821"),
    ("municipal_organic", "3811"),
    ("agro_industrial", "1062"),
    ("horeca_basin", "5610"),
])
def test_forward_lookup(category, expected):
    assert category_to_isic(category) == expected


def test_forward_lookup_unknown_returns_none():
    assert category_to_isic("unknown_category_xyz") is None


def test_forward_lookup_case_insensitive():
    assert category_to_isic("POME") == "1030"
    assert category_to_isic("Pome") == "1030"


def test_forward_lookup_empty_returns_none():
    assert category_to_isic("") is None
    assert category_to_isic("   ") is None


# ── Reverse lookups ─────────────────────────────────────────────────────────


def test_reverse_pome_primary():
    assert isic_to_categories("1030") == ("pome",)


def test_reverse_poultry_related_code():
    """Poultry's primary is 0146, related includes 1010. Reverse on 1010
    should find poultry."""
    assert "poultry" in isic_to_categories("1010")


def test_reverse_unknown_returns_empty():
    assert isic_to_categories("9999") == ()


def test_reverse_empty_returns_empty():
    assert isic_to_categories("") == ()


# ── Metadata ────────────────────────────────────────────────────────────────


def test_metadata_carries_isic_section_division():
    md = isic_metadata("pome")
    assert md is not None
    assert md.primary_code == "1030"
    assert md.parent_section == "C"
    assert md.parent_division == "10"


def test_metadata_unknown_returns_none():
    assert isic_metadata("garbage_category") is None


# ── Listing ─────────────────────────────────────────────────────────────────


def test_all_known_categories_returns_sorted_six():
    cats = all_known_categories()
    assert set(cats) == {
        "pome", "poultry", "food_waste",
        "municipal_organic", "agro_industrial", "horeca_basin",
    }
    assert cats == tuple(sorted(cats))
