"""Tests for the H2.C Self-RAG IsSup demotion rule."""
from __future__ import annotations

from src.agentic_layer.site_scout_agent import (
    SiteScoutAgent,
    QualifiedDiscoveryCandidate,
)


def _make(**overrides):
    defaults = dict(
        company_name="X", category="pome",
        estimated_waste_tons_monthly=10000.0,
        tonnage_source="web_evidence_cited",
        tonnage_citation="https://x.com",
        waste_relevance_score=0.9, treatability="high",
        handling_difficulty="medium", contact_priority="high",
        confidence_score=0.85,
        reasoning="LLM verdict",
        tonnage_support="strong",
    )
    defaults.update(overrides)
    return QualifiedDiscoveryCandidate(**defaults)


def _agent() -> SiteScoutAgent:
    return SiteScoutAgent.__new__(SiteScoutAgent)


def test_strong_support_is_preserved():
    result = _make(tonnage_support="strong")
    out = _agent()._apply_h2c_support_demotion(result)
    assert out.tonnage_source == "web_evidence_cited"
    assert out.estimated_waste_tons_monthly == 10000.0


def test_weak_support_demotes_to_scaled_estimate():
    result = _make(tonnage_support="weak")
    out = _agent()._apply_h2c_support_demotion(result)
    assert out.tonnage_source == "scaled_estimate"
    # Tonnage value is preserved — the specialist hook will run
    # afterwards if needed to overwrite.
    assert out.estimated_waste_tons_monthly == 10000.0
    assert "H2.C demotion" in out.reasoning


def test_uncited_support_demotes_to_no_info_and_nulls_value():
    result = _make(tonnage_support="uncited")
    out = _agent()._apply_h2c_support_demotion(result)
    assert out.tonnage_source == "no_info_extracted"
    assert out.estimated_waste_tons_monthly is None
    assert out.tonnage_citation is None


def test_demotion_only_fires_on_web_evidence_cited():
    """A 'weak' self-grade on an already-scaled_estimate row stays put."""
    result = _make(
        tonnage_source="scaled_estimate",
        tonnage_support="weak",
    )
    out = _agent()._apply_h2c_support_demotion(result)
    assert out.tonnage_source == "scaled_estimate"
    assert out.estimated_waste_tons_monthly == 10000.0


def test_default_support_value_is_strong():
    """Schema default keeps legacy behaviour for runs without the field."""
    result = QualifiedDiscoveryCandidate(
        company_name="X", category="pome",
        estimated_waste_tons_monthly=8000.0,
        tonnage_source="web_evidence_cited",
        tonnage_citation="https://x.com",
        waste_relevance_score=0.9, treatability="high",
        handling_difficulty="medium", contact_priority="high",
        confidence_score=0.85,
        reasoning="(legacy)",
    )
    assert result.tonnage_support == "strong"
    out = _agent()._apply_h2c_support_demotion(result)
    assert out.tonnage_source == "web_evidence_cited"
