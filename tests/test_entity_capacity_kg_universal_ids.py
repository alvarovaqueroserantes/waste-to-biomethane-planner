"""S2 — entity_capacity_kg universal-ID schema + query tests."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.agentic_layer.services.entity_capacity_kg import (
    EntityCapacityKG,
)


@pytest.fixture
def kg(tmp_path: Path) -> EntityCapacityKG:
    return EntityCapacityKG(db_path=tmp_path / "kg.sqlite3")


# ── Migration applies on first __init__ ────────────────────────────────────


def test_v2_migration_applied_on_init(kg):
    import sqlite3
    conn = sqlite3.connect(kg.db_path)
    conn.row_factory = sqlite3.Row
    versions = conn.execute("SELECT version FROM _kg_schema_version").fetchall()
    assert any(r["version"] == 2 for r in versions)


def test_v2_migration_is_idempotent_across_reinit(tmp_path):
    # Open the DB once, then reopen — should not error.
    kg1 = EntityCapacityKG(db_path=tmp_path / "kg.sqlite3")
    kg1.upsert(
        canonical_name="x", h3_r10_cell="c", category="pome",
        estimated_t_per_month=1000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
    )
    kg2 = EntityCapacityKG(db_path=tmp_path / "kg.sqlite3")  # re-init
    # Original row still there
    assert kg2.count() == 1


# ── Upsert universal IDs ───────────────────────────────────────────────────


def test_upsert_with_all_four_ids(kg):
    rec = kg.upsert(
        canonical_name="peerc", h3_r10_cell="c", category="pome",
        estimated_t_per_month=12000.0, confidence=0.8,
        tonnage_source="public_registry_lookup", citation="multi",
        sources=["bodyb", "bodya"], run_ref="r1",
        wikidata_qid="Q1684141",
        opencorporates_id="my/197801006236",
        gleif_lei="549300T9Y4QH4FHWVB68",
        ror_id=None,
    )
    assert rec.wikidata_qid == "Q1684141"
    assert rec.opencorporates_id == "my/197801006236"
    assert rec.gleif_lei == "549300T9Y4QH4FHWVB68"
    assert rec.ror_id is None


def test_upsert_preserves_existing_ids_when_omitted(kg):
    """A no-ID upsert must not overwrite the QID established earlier."""
    kg.upsert(
        canonical_name="op", h3_r10_cell="c", category="pome",
        estimated_t_per_month=1000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
        wikidata_qid="Q12345",
    )
    rec = kg.upsert(
        canonical_name="op", h3_r10_cell="c", category="pome",
        estimated_t_per_month=2000.0, confidence=0.7,
        tonnage_source="public_registry_lookup", citation="strong",
        sources=["bodyb"], run_ref="r2",
        # NO wikidata_qid this time
    )
    assert rec.wikidata_qid == "Q12345"


def test_weaker_tonnage_still_fills_missing_ids(kg):
    """A tonnage-weak upsert that knows the QID must still persist it,
    even though it can't overwrite the stronger tonnage block."""
    kg.upsert(
        canonical_name="op", h3_r10_cell="c", category="pome",
        estimated_t_per_month=12000.0, confidence=0.85,
        tonnage_source="public_registry_lookup", citation="strong",
        sources=["bodyb"], run_ref="r1",
    )
    rec = kg.upsert(
        canonical_name="op", h3_r10_cell="c", category="pome",
        estimated_t_per_month=999.0, confidence=0.30,  # weaker
        tonnage_source="scaled_estimate", citation="weak",
        sources=[], run_ref="r2",
        wikidata_qid="Q99999",
    )
    # Strong tonnage preserved AND new QID stored.
    assert rec.estimated_t_per_month == 12000.0
    assert rec.wikidata_qid == "Q99999"


# ── Cross-country lookup by universal ID ───────────────────────────────────


def test_lookup_by_wikidata_qid_returns_cross_country_records(kg):
    """Same Q-number, two different countries → both rows returned."""
    kg.upsert(
        canonical_name="peerc my", h3_r10_cell="my_cell", category="pome",
        estimated_t_per_month=12000.0, confidence=0.85,
        tonnage_source="public_registry_lookup", citation="MY",
        sources=["bodyb"], run_ref="r1",
        wikidata_qid="Q1684141",
    )
    kg.upsert(
        canonical_name="peerc id", h3_r10_cell="id_cell", category="pome",
        estimated_t_per_month=8000.0, confidence=0.75,
        tonnage_source="public_registry_lookup", citation="ID",
        sources=["bodya"], run_ref="r2",
        wikidata_qid="Q1684141",
    )
    matches = kg.lookup_by_universal_id(wikidata_qid="Q1684141")
    assert len(matches) == 2
    # Sorted by confidence DESC → MY first
    assert matches[0].canonical_name == "peerc my"


def test_lookup_by_lei(kg):
    kg.upsert(
        canonical_name="op", h3_r10_cell="c", category="pome",
        estimated_t_per_month=1000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
        gleif_lei="549300T9Y4QH4FHWVB68",
    )
    matches = kg.lookup_by_universal_id(gleif_lei="549300T9Y4QH4FHWVB68")
    assert len(matches) == 1
    assert matches[0].gleif_lei == "549300T9Y4QH4FHWVB68"


def test_lookup_by_universal_id_empty_returns_empty_list(kg):
    assert kg.lookup_by_universal_id() == []
    assert kg.lookup_by_universal_id(wikidata_qid=None) == []


def test_lookup_by_universal_id_no_match(kg):
    assert kg.lookup_by_universal_id(wikidata_qid="Q_doesnt_exist") == []


# ── seed_from_universal_id ─────────────────────────────────────────────────


def test_seed_from_universal_id_picks_highest_confidence(kg):
    kg.upsert(
        canonical_name="op_a", h3_r10_cell="c1", category="pome",
        estimated_t_per_month=1000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1", wikidata_qid="Q1",
    )
    kg.upsert(
        canonical_name="op_a", h3_r10_cell="c2", category="pome",
        estimated_t_per_month=2000.0, confidence=0.9,  # higher
        tonnage_source="public_registry_lookup", citation="strong",
        sources=[], run_ref="r2", wikidata_qid="Q1",
    )
    seed = kg.seed_from_universal_id(wikidata_qid="Q1")
    assert seed is not None
    assert seed.confidence == 0.9


def test_seed_from_universal_id_with_category_filter(kg):
    kg.upsert(
        canonical_name="op", h3_r10_cell="c1", category="pome",
        estimated_t_per_month=1000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1", wikidata_qid="Q1",
    )
    kg.upsert(
        canonical_name="op", h3_r10_cell="c2", category="poultry",
        estimated_t_per_month=200.0, confidence=0.6,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1", wikidata_qid="Q1",
    )
    # Filter pome → returns pome row only
    seed = kg.seed_from_universal_id(wikidata_qid="Q1", category="pome")
    assert seed is not None
    assert seed.category == "pome"


def test_seed_from_universal_id_no_match_returns_none(kg):
    assert kg.seed_from_universal_id(wikidata_qid="Q_nope") is None


# ── Backwards-compat: NULL columns on legacy rows ─────────────────────────


def test_legacy_upsert_without_ids_has_null_universal_ids(kg):
    rec = kg.upsert(
        canonical_name="op", h3_r10_cell="c", category="pome",
        estimated_t_per_month=1000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
    )
    assert rec.wikidata_qid is None
    assert rec.opencorporates_id is None
    assert rec.gleif_lei is None
    assert rec.ror_id is None


def test_reset_reapplies_v2_migration(kg):
    """After kg.reset(), the universal-ID columns must still be there."""
    kg.reset()
    # Insert a row with a QID — should not error.
    rec = kg.upsert(
        canonical_name="post_reset", h3_r10_cell="c", category="pome",
        estimated_t_per_month=1000.0, confidence=0.5,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
        wikidata_qid="Q42",
    )
    assert rec.wikidata_qid == "Q42"


# ── P4 — universal_ids_for_canonical_name reverse lookup ───────────────────


def test_universal_ids_for_canonical_name_returns_highest_confidence(kg):
    """Two rows for the same canonical name → pick the highest-confidence
    record's universal IDs."""
    kg.upsert(
        canonical_name="peerc", h3_r10_cell="c1", category="pome",
        estimated_t_per_month=10_000.0, confidence=0.4,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
        wikidata_qid="Q_old",
    )
    kg.upsert(
        canonical_name="peerc", h3_r10_cell="c2", category="pome",
        estimated_t_per_month=12_000.0, confidence=0.9,
        tonnage_source="public_registry_lookup", citation="multi",
        sources=["bodyb", "bodya"], run_ref="r2",
        wikidata_qid="Q1684141",
        opencorporates_id="my/197801006236",
    )

    ids = kg.universal_ids_for_canonical_name("PeerC", category="pome")
    assert ids["wikidata_qid"] == "Q1684141"
    assert ids["opencorporates_id"] == "my/197801006236"
    assert ids["gleif_lei"] is None
    assert ids["ror_id"] is None


def test_universal_ids_for_canonical_name_no_match_returns_all_none(kg):
    ids = kg.universal_ids_for_canonical_name("does not exist", category="pome")
    assert ids == {
        "wikidata_qid": None,
        "opencorporates_id": None,
        "gleif_lei": None,
        "ror_id": None,
    }


def test_universal_ids_for_canonical_name_skips_records_without_ids(kg):
    """A record whose universal-ID columns are all NULL must not be picked
    when an ID-bearing record exists for the same name."""
    kg.upsert(
        canonical_name="peerc", h3_r10_cell="c1", category="pome",
        estimated_t_per_month=10_000.0, confidence=0.95,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r1",
    )
    kg.upsert(
        canonical_name="peerc", h3_r10_cell="c2", category="pome",
        estimated_t_per_month=5_000.0, confidence=0.3,
        tonnage_source="scaled_estimate", citation=None,
        sources=[], run_ref="r2",
        wikidata_qid="Q1684141",
    )
    ids = kg.universal_ids_for_canonical_name("peerc", category="pome")
    assert ids["wikidata_qid"] == "Q1684141"
