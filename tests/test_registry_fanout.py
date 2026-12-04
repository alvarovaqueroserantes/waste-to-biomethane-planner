"""Tests for the H2.A multi-registry fan-out + validator."""
from __future__ import annotations

import pytest

from src.agentic_layer.specialists.enrichers import (
    AgencySEnricher,
    BodyCEnricher,
    BodyBEnricher,
    RegistryFanOut,
    BodyAEnricher,
    BodyDEnricher,
)
from src.agentic_layer.specialists.enrichers.registry_fanout import (
    get_registry_fanout,
    source_tag,
)


@pytest.fixture
def fanout() -> RegistryFanOut:
    return RegistryFanOut()


# ── Per-enricher lookups ─────────────────────────────────────────────────────

def test_bodya_finds_peerj_example_site():
    enr = BodyAEnricher()
    proxy = enr.lookup({
        "company_name": "Peer B Holdings Example Site",
        "lat": 1.7393, "lon": 20.5, "category": "pome",
    })
    assert proxy is not None
    assert proxy["ffb_t_per_hour"] == 60.0
    assert "BODYA-CERT" in proxy["registry_source"]


def test_bodyc_finds_capacity_t_per_year():
    enr = BodyCEnricher()
    proxy = enr.lookup({
        "company_name": "Peer B Holdings Example Site",
        "lat": 1.7393, "lon": 20.5, "category": "pome",
    })
    assert proxy is not None
    assert proxy["capacity_t_per_year"] == 167000.0
    assert proxy["estimated_t_per_month"] == pytest.approx(167000 / 12.0, abs=0.1)


def test_bodyd_filters_by_category():
    enr = BodyDEnricher()
    # POME candidate: should hit a POME row
    p = enr.lookup({
        "company_name": "Peer B Example Site Mill",
        "lat": 1.7393, "lon": 20.5, "category": "pome",
    })
    assert p is not None
    assert "BODYD-PLT" in p["bodyd_license_id"]
    # Poultry candidate: should hit the broiler row
    q = enr.lookup({
        "company_name": "Ayam Mas Broiler Farm Example Site",
        "lat": 1.7841, "lon": 103.5912, "category": "poultry",
    })
    assert q is not None
    assert "BODYD-AGR" in q["bodyd_license_id"]


def test_agencys_converts_effluent_to_ffb_throughput():
    enr = AgencySEnricher()
    proxy = enr.lookup({
        "company_name": "Peer B Example Site POM",
        "lat": 1.7393, "lon": 20.5, "category": "pome",
    })
    assert proxy is not None
    # 720 m³/day × 1.0 ÷ 0.65 ÷ 16hr ≈ 69 t FFB/hr
    assert 65 < proxy["ffb_t_per_hour"] < 75
    assert proxy["effluent_m3_per_day"] == 720.0


# ── Fan-out: 5-source consensus ──────────────────────────────────────────────

def test_fanout_5_source_consensus_for_peerj_example_site(fanout):
    verdict = fanout.lookup({
        "company_name": "Peer B Holdings Example Site",
        "lat": 1.7393, "lon": 20.5,
        "category": "pome",
    })
    assert len(verdict.sources) >= 4  # at least 4 registries hit
    assert verdict.t_per_month is not None
    assert verdict.confidence >= 0.78
    # Multi-source citation
    assert "Multi-registry consensus" in (verdict.citation or "")


def test_fanout_single_source_for_example_operator_example(fanout):
    """Example Operator Example Site is only in the BODYB CSV (anchor case)."""
    verdict = fanout.lookup({
        "company_name": "Example Operator Ltd Example Site",
        "lat": 10.0298, "lon": 20.8576,
        "category": "pome",
    })
    assert verdict.t_per_month is not None
    assert verdict.agreement_count == 1
    assert verdict.confidence == 0.65
    assert any("single_source" in w for w in verdict.warnings)


def test_fanout_no_match_returns_empty(fanout):
    verdict = fanout.lookup({
        "company_name": "NonexistentRandomOp Ltd",
        "lat": 5.0, "lon": 100.0, "category": "pome",
    })
    assert verdict.t_per_month is None
    assert verdict.confidence == 0.0


def test_fanout_filters_by_category(fanout):
    """A poultry candidate must not match a POME registry row."""
    verdict = fanout.lookup({
        "company_name": "Random Poultry Farm",
        "lat": 1.7393, "lon": 20.5,  # POME mill coordinates
        "category": "poultry",
    })
    # The POME registries should NOT hit because the category filter
    # excludes them. Either no match or only category-permissive ones.
    # We don't want POME's 13K t/month leaking into a poultry candidate.
    assert verdict.t_per_month is None or verdict.t_per_month < 10000


# ── Source-tag canonical names ───────────────────────────────────────────────

def test_source_tag_naming():
    assert source_tag(BodyBEnricher()) == "bodyb"
    assert source_tag(BodyAEnricher()) == "bodya"
    assert source_tag(BodyCEnricher()) == "bodyc"
    assert source_tag(BodyDEnricher()) == "bodyd"
    assert source_tag(AgencySEnricher()) == "agencys"


# ── Validator agreement band ─────────────────────────────────────────────────

def test_validator_agreement_within_15_percent(fanout):
    """When multiple registries report numbers within ±15 % of the
    median, the agreement_count counts them all."""
    verdict = fanout.lookup({
        "company_name": "Peer B Holdings Example Site",
        "lat": 1.7393, "lon": 20.5,
        "category": "pome",
    })
    # All 5 sources should agree (the seed CSVs are self-consistent for Peer B Example Site).
    assert verdict.agreement_count >= 3
    assert not verdict.disagreement


# ── Singleton ────────────────────────────────────────────────────────────────

def test_singleton():
    a = get_registry_fanout()
    b = get_registry_fanout()
    assert a is b
