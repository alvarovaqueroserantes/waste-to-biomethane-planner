"""Tests for the H1.A CRAG-style retrieval evaluator."""
from __future__ import annotations

import pytest

from src.agentic_layer.services.retrieval_evaluator import (
    EvidenceGrade,
    RetrievalEvaluator,
    get_retrieval_evaluator,
)


@pytest.fixture
def evaluator() -> RetrievalEvaluator:
    return RetrievalEvaluator()


# ── Explicit tonnage ─────────────────────────────────────────────────────────

def test_explicit_tpd_extracts_correct_t_per_month(evaluator):
    blob = "Mill produces 250 tonnes per day of POME"
    v = evaluator.evaluate(blob, category="pome")
    assert v.grade == EvidenceGrade.CONTAINS_EXPLICIT_TONNAGE
    assert v.extracted_t_per_month == 7500.0  # 250 × 30


def test_explicit_tpm_passthrough(evaluator):
    blob = "Operator generates 4,200 tonnes per month."
    v = evaluator.evaluate(blob, category="pome")
    assert v.grade == EvidenceGrade.CONTAINS_EXPLICIT_TONNAGE
    assert v.extracted_t_per_month == 4200.0


def test_explicit_tpy_divides_by_12(evaluator):
    blob = "Annual output: 36000 tonnes per year"
    v = evaluator.evaluate(blob, category="pome")
    assert v.grade == EvidenceGrade.CONTAINS_EXPLICIT_TONNAGE
    assert v.extracted_t_per_month == pytest.approx(3000.0, abs=1)


def test_implausible_value_is_rejected(evaluator):
    """A regex-matched 5,000,000 t/day would round to 150M t/month — refuse."""
    blob = "Mill produces 5,000,000 tonnes per day of POME"  # absurd
    v = evaluator.evaluate(blob, category="pome")
    # Should NOT be CONTAINS_EXPLICIT_TONNAGE (filtered by sanity cap)
    assert v.grade != EvidenceGrade.CONTAINS_EXPLICIT_TONNAGE


# ── POME capacity proxy ──────────────────────────────────────────────────────

def test_pome_ffb_throughput_proxy(evaluator):
    blob = "Peer B mill rated at 45 t FFB per hour."
    v = evaluator.evaluate(blob, category="pome")
    assert v.grade == EvidenceGrade.CONTAINS_CAPACITY_PROXY
    assert v.extracted_proxy["ffb_t_per_hour"] == 45.0


def test_pome_biogas_mw_proxy(evaluator):
    blob = "Biogas plant rated 2.0 MW (POME methane capture)."
    v = evaluator.evaluate(blob, category="pome")
    assert v.grade == EvidenceGrade.CONTAINS_CAPACITY_PROXY
    # 2 MW × 30 t FFB/hr per MW = 60 t FFB/hr
    assert v.extracted_proxy["ffb_t_per_hour"] == pytest.approx(60.0, abs=1)


def test_pome_kw_below_minimum_rejected(evaluator):
    blob = "Site has 50 kW solar panels"  # not a biogas signal
    v = evaluator.evaluate(blob, category="pome")
    # 50 kW = 0.05 MW, below the 0.1 MW floor → no proxy emitted
    assert v.grade != EvidenceGrade.CONTAINS_CAPACITY_PROXY


# ── Poultry proxy ────────────────────────────────────────────────────────────

def test_poultry_bird_count_proxy(evaluator):
    blob = "Farm operates 200,000 broilers per cycle"
    v = evaluator.evaluate(blob, category="poultry")
    assert v.grade == EvidenceGrade.CONTAINS_CAPACITY_PROXY
    assert v.extracted_proxy["bird_count"] == 200000.0
    assert v.extracted_proxy["bird_kind"] == "broiler"


def test_poultry_layer_kind_detected(evaluator):
    blob = "Layer farm with 80,000 layers in production."
    v = evaluator.evaluate(blob, category="poultry")
    assert v.grade == EvidenceGrade.CONTAINS_CAPACITY_PROXY
    assert v.extracted_proxy["bird_kind"] == "layer"


# ── Noise / generic listing ──────────────────────────────────────────────────

def test_noise_with_cookie_404_lorem(evaluator):
    blob = "Cookie policy. 404 page not found. Privacy policy notice."
    v = evaluator.evaluate(blob, category="pome")
    assert v.grade == EvidenceGrade.NOISE


def test_generic_listing_directory_card(evaluator):
    blob = "Google Maps — Peer A Ltd Rating: 4.5 stars. Address: 123 Main St."
    v = evaluator.evaluate(blob, category="pome")
    assert v.grade == EvidenceGrade.GENERIC_LISTING


def test_empty_blob_returns_noise(evaluator):
    v = evaluator.evaluate("", category="pome")
    assert v.grade == EvidenceGrade.NOISE


def test_none_blob_returns_noise(evaluator):
    v = evaluator.evaluate(None, category="pome")
    assert v.grade == EvidenceGrade.NOISE


# ── URL extraction ───────────────────────────────────────────────────────────

def test_citation_url_is_cleaned(evaluator):
    blob = "Mill produces 300 tonnes per day of POME (https://op.example.com/x.pdf)."
    v = evaluator.evaluate(blob, category="pome")
    assert v.citation_url is not None
    # No trailing punctuation
    assert not v.citation_url.endswith(")")
    assert not v.citation_url.endswith(".")
    assert v.citation_url.startswith("https://")


# ── Singleton ────────────────────────────────────────────────────────────────

def test_singleton_returns_same_instance():
    a = get_retrieval_evaluator()
    b = get_retrieval_evaluator()
    assert a is b


# ── Long-blob safety ─────────────────────────────────────────────────────────

def test_long_blob_truncated_to_8k(evaluator):
    """An 80KB blob with the tonnage at position 50K should still
    classify, but evaluator only scans the first 8K — so it should
    NOT find the late-positioned number."""
    big = "Lorem ipsum dolor sit amet. " * 2000  # ~50KB
    blob = big + "Mill produces 250 tonnes per day. " + big
    v = evaluator.evaluate(blob, category="pome")
    # The tonnage was at ~50KB; we only scan first 8KB so we shouldn't see it.
    assert v.grade != EvidenceGrade.CONTAINS_EXPLICIT_TONNAGE


# ── Confidence band ──────────────────────────────────────────────────────────

def test_explicit_tonnage_high_confidence(evaluator):
    v = evaluator.evaluate("Mill produces 250 tonnes per day", category="pome")
    assert v.confidence >= 0.85


def test_proxy_lower_confidence_than_explicit(evaluator):
    v_explicit = evaluator.evaluate("Mill produces 250 tonnes per day", category="pome")
    v_proxy = evaluator.evaluate("Rated 45 t FFB per hour", category="pome")
    assert v_proxy.confidence < v_explicit.confidence
