"""Tests for the H2.B GraphRAG-style entity capacity KG."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.agentic_layer.services.entity_capacity_kg import (
    EntityCapacityKG,
    _canonical_name,
    _candidate_h3_cell,
)


@pytest.fixture
def kg(tmp_path: Path) -> EntityCapacityKG:
    return EntityCapacityKG(db_path=tmp_path / "kg_test.sqlite3")


# ── Canonical name normalisation ─────────────────────────────────────────────

def test_canonical_drops_sdn_bhd():
    n = _canonical_name({"company_name": "Peer B Holdings Ltd Example Site"})
    assert "sdn" not in n
    assert "bhd" not in n
    assert "peerj" in n
    assert "example_site" in n


def test_canonical_lowercase_and_punctuation():
    n = _canonical_name({"company_name": "Peer B-Holdings, Berhad! (Example Site)"})
    assert n == n.lower()
    # No commas or parens
    assert "," not in n
    assert "(" not in n
    assert "peerj" in n
    assert "example_site" in n


def test_canonical_empty():
    assert _canonical_name({}) == ""
    assert _canonical_name({"company_name": ""}) == ""


# ── H3 cell ──────────────────────────────────────────────────────────────────

def test_h3_cell_resolves():
    c = _candidate_h3_cell({"lat": 1.7393, "lon": 20.5})
    assert c is not None
    # Either a true H3 hex (starts with hex digit) or a fallback coord string
    assert len(c) > 4


def test_h3_cell_none_on_missing_coords():
    assert _candidate_h3_cell({}) is None
    assert _candidate_h3_cell({"lat": None, "lon": 100.0}) is None


def test_h3_cell_none_on_bad_coords():
    assert _candidate_h3_cell({"lat": "not-a-number", "lon": "x"}) is None


# ── Upsert tier-resolution ───────────────────────────────────────────────────

def test_upsert_inserts_new(kg):
    r = kg.upsert(
        canonical_name="some op",
        h3_r10_cell="h3_cell_xyz",
        category="pome",
        estimated_t_per_month=8000.0,
        confidence=0.5,
        tonnage_source="scaled_estimate",
        citation="factor",
        sources=["default"],
        run_ref="run1",
    )
    assert r.estimated_t_per_month == 8000.0
    assert kg.count() == 1


def test_upsert_promotes_to_stronger_tier(kg):
    """A registry hit overrides a previous scaled_estimate."""
    kg.upsert(
        canonical_name="some op", h3_r10_cell="h3", category="pome",
        estimated_t_per_month=8000.0, confidence=0.4,
        tonnage_source="scaled_estimate", citation="factor",
        sources=[], run_ref="r1",
    )
    r2 = kg.upsert(
        canonical_name="some op", h3_r10_cell="h3", category="pome",
        estimated_t_per_month=13500.0, confidence=0.80,
        tonnage_source="public_registry_lookup", citation="bodya",
        sources=["bodyb", "bodya"], run_ref="r2",
    )
    assert r2.tonnage_source == "public_registry_lookup"
    assert r2.estimated_t_per_month == 13500.0
    assert kg.count() == 1  # still one row


def test_upsert_refuses_to_demote_to_weaker_tier(kg):
    """A later scaled_estimate cannot override an earlier registry hit."""
    kg.upsert(
        canonical_name="some op", h3_r10_cell="h3", category="pome",
        estimated_t_per_month=13500.0, confidence=0.80,
        tonnage_source="public_registry_lookup", citation="strong",
        sources=["bodya"], run_ref="r1",
    )
    r2 = kg.upsert(
        canonical_name="some op", h3_r10_cell="h3", category="pome",
        estimated_t_per_month=7000.0, confidence=0.3,
        tonnage_source="scaled_estimate", citation="weak",
        sources=[], run_ref="r2",
    )
    assert r2.tonnage_source == "public_registry_lookup"
    assert r2.estimated_t_per_month == 13500.0


def test_upsert_prefers_higher_confidence_within_same_tier(kg):
    kg.upsert(
        canonical_name="op", h3_r10_cell="h3", category="pome",
        estimated_t_per_month=10000.0, confidence=0.7,
        tonnage_source="public_registry_lookup", citation="a",
        sources=["bodyb"], run_ref="r1",
    )
    r2 = kg.upsert(
        canonical_name="op", h3_r10_cell="h3", category="pome",
        estimated_t_per_month=11000.0, confidence=0.85,
        tonnage_source="public_registry_lookup", citation="b",
        sources=["bodyb", "bodya", "bodyc"], run_ref="r2",
    )
    assert r2.confidence == 0.85
    assert r2.estimated_t_per_month == 11000.0


# ── Seed-on-load lookup tiers ────────────────────────────────────────────────

def test_seed_exact_name_cell_category(kg):
    kg.upsert(
        canonical_name="peerj example_site", h3_r10_cell="cell_a", category="pome",
        estimated_t_per_month=13500.0, confidence=0.80,
        tonnage_source="public_registry_lookup", citation="strong",
        sources=["bodyb", "bodya"], run_ref="r1",
    )
    candidate = {"company_name": "Peer B Example Site", "lat": 1.7393, "lon": 20.5, "category": "pome"}
    # H3 cell of this candidate is not 'cell_a' but seed-on-load falls
    # through Tier 2 (name + category) so it still finds the record.
    seed = kg.seed_from_kg(candidate)
    assert seed is not None
    assert seed.canonical_name == "peerj example_site"


def test_seed_misses_on_different_category(kg):
    kg.upsert(
        canonical_name="some op", h3_r10_cell="cell", category="pome",
        estimated_t_per_month=8000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
    )
    candidate = {"company_name": "Some Op", "lat": 1.0, "lon": 100.0, "category": "poultry"}
    assert kg.seed_from_kg(candidate) is None


def test_seed_none_for_unknown_entity(kg):
    candidate = {"company_name": "Unknown", "lat": 5.0, "lon": 100.0, "category": "pome"}
    assert kg.seed_from_kg(candidate) is None


# ── Listing helpers ──────────────────────────────────────────────────────────

def test_list_for_category(kg):
    kg.upsert(canonical_name="a", h3_r10_cell="c", category="pome",
              estimated_t_per_month=1000.0, confidence=0.5,
              tonnage_source="scaled_estimate", citation=None,
              sources=[], run_ref="r1")
    kg.upsert(canonical_name="b", h3_r10_cell="c", category="poultry",
              estimated_t_per_month=2000.0, confidence=0.6,
              tonnage_source="scaled_estimate", citation=None,
              sources=[], run_ref="r1")
    pome = kg.list_for_category("pome")
    assert len(pome) == 1
    assert pome[0].canonical_name == "a"


def test_count_and_reset(kg):
    kg.upsert(canonical_name="x", h3_r10_cell="c", category="pome",
              estimated_t_per_month=1000.0, confidence=0.5,
              tonnage_source="scaled_estimate", citation=None,
              sources=[], run_ref="r1")
    assert kg.count() == 1
    kg.reset()
    assert kg.count() == 0
