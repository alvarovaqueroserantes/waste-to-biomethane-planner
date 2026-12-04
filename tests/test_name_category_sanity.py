"""W13 — Name-vs-category sanity check tests."""
from __future__ import annotations

import pytest

from src.agentic_layer.services.name_category_sanity import (
    NameCategorySanityChecker,
    SanityVerdict,
    suggest_category,
)


@pytest.fixture
def checker():
    return NameCategorySanityChecker()


# ── PEERD Cocoa (Client #2 / #11) ─────────────────────────────────────────────

def test_peerd_cocoa_flagged_as_pome_mismatch(checker):
    v = checker.check("PEERD Cocoa Ltd", "pome")
    assert v.passed is False
    assert v.reason == "name_category_mismatch"
    assert "cocoa" in v.contradictory_tokens
    assert v.downgrade == pytest.approx(0.30)
    assert v.suggested_category == "cocoa_industrial"


def test_peerd_cocoa_passes_as_cocoa_industrial(checker):
    v = checker.check("PEERD Cocoa Ltd", "cocoa_industrial")
    assert v.passed is True
    assert v.downgrade == 0


# ── True positives stay true ──────────────────────────────────────────────

def test_peerj_holdings_passes_as_pome(checker):
    v = checker.check("Peer B HOLDINGS BERHAD", "pome")
    assert v.passed is True


def test_peerc_passes_as_pome(checker):
    v = checker.check("PEERC", "pome")
    assert v.passed is True


def test_example_operator_example_passes_as_pome_via_lexicon():
    """Without 'palm' in the name but no contradiction → passes by default."""
    v = NameCategorySanityChecker().check("Example Operator Ltd Example Site", "pome")
    assert v.passed is True


# ── Cross-category contradictions ─────────────────────────────────────────

def test_palm_oil_mill_flagged_as_heat_consumer():
    v = NameCategorySanityChecker().check("Palm Oil Mill ABC", "heat_consumer")
    assert v.passed is False


def test_rubber_processing_flagged_as_pome():
    v = NameCategorySanityChecker().check("Rubber Processing Plant XYZ", "pome")
    assert v.passed is False
    assert "rubber" in v.contradictory_tokens


# ── Stricter mode ──────────────────────────────────────────────────────────

def test_require_must_have_any_flags_missing_token():
    checker = NameCategorySanityChecker(require_must_have_any=True)
    v = checker.check("Random Company Ltd", "poultry")
    assert v.passed is False
    assert v.reason == "missing_expected_token"


def test_require_must_have_any_off_by_default():
    v = NameCategorySanityChecker().check("Random Company Ltd", "poultry")
    assert v.passed is True


# ── Suggestor ──────────────────────────────────────────────────────────────

def test_suggest_category_for_cocoa():
    assert suggest_category("peerd cocoa sdn bhd") == "cocoa_industrial"


def test_suggest_category_for_pharma():
    assert suggest_category("gsk pharmaceuticals") == "heat_consumer"


def test_suggest_category_for_palm():
    assert suggest_category("peerj palm oil mill") == "pome"


def test_suggest_category_returns_none_for_unknown():
    assert suggest_category("random llc") is None


# ── Defensive ──────────────────────────────────────────────────────────────

def test_empty_inputs_pass(checker):
    assert checker.check(None, None).passed is True
    assert checker.check("", "pome").passed is True
    assert checker.check("name", "").passed is True


def test_unknown_category_passes(checker):
    """Unrecognised categories should not raise; just pass through."""
    assert checker.check("some name", "does_not_exist").passed is True
