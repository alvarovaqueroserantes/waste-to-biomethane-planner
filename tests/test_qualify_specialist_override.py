"""Integration test for the G3 post-LLM specialist hook in _qualify_candidate."""
from __future__ import annotations

import pytest

from src.agentic_layer.site_scout_agent import (
    SiteScoutAgent,
    QualifiedDiscoveryCandidate,
)
from src.agentic_layer.services.entity_capacity_kg import (
    reset_entity_capacity_kg_singleton,
)


@pytest.fixture(autouse=True)
def _isolated_kg(tmp_path, monkeypatch):
    """H2.B persistence is on by default and would otherwise leak prior
    test runs into the seed-on-load path of these G3 tests."""
    monkeypatch.setenv("WTB_ENTITY_CAPACITY_KG_PATH", str(tmp_path / "kg.sqlite3"))
    reset_entity_capacity_kg_singleton()
    yield
    reset_entity_capacity_kg_singleton()


def _make_result(**overrides):
    """Build a baseline LLM verdict for testing."""
    defaults = dict(
        company_name="Test Mill",
        category="pome",
        estimated_waste_tons_monthly=None,
        tonnage_source="no_info_extracted",
        tonnage_citation=None,
        waste_relevance_score=0.9,
        treatability="high",
        handling_difficulty="medium",
        contact_priority="high",
        confidence_score=0.5,
        reasoning="Initial LLM verdict",
    )
    defaults.update(overrides)
    return QualifiedDiscoveryCandidate(**defaults)


def _agent() -> SiteScoutAgent:
    return SiteScoutAgent.__new__(SiteScoutAgent)


# ── Override path ───────────────────────────────────────────────────────────

def test_specialist_overrides_no_info_extracted():
    result = _make_result()
    listing = {
        "company_name": "Example Operator Ltd Example Site",
        "lat": 10.5,
        "lon": 20.5,
        "category": "pome",
    }
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=None,
    )
    assert updated.tonnage_source == "public_registry_lookup"
    assert updated.estimated_waste_tons_monthly is not None
    assert 10_000 < updated.estimated_waste_tons_monthly < 11_000
    assert updated.confidence_score >= 0.65
    assert updated.specialist_audit is not None
    assert "BODYB" in (updated.tonnage_citation or "")


def test_specialist_overrides_scaled_estimate():
    """A weak LLM scaled_estimate also gets overridden when specialist has stronger data."""
    result = _make_result(
        tonnage_source="scaled_estimate",
        estimated_waste_tons_monthly=5000.0,
        confidence_score=0.30,
    )
    listing = {
        "company_name": "Example Operator Ltd Example Site",
        "lat": 10.5, "lon": 20.5,
        "category": "pome",
    }
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=None,
    )
    assert updated.tonnage_source == "public_registry_lookup"
    assert updated.confidence_score > 0.30  # lifted by specialist floor


# ── Preserved-tier path ─────────────────────────────────────────────────────

def test_specialist_does_not_override_inventory_volume_tpd():
    """Client-curated data wins — specialist must not touch it."""
    result = _make_result(
        tonnage_source="inventory_volume_tpd",
        estimated_waste_tons_monthly=4500.0,
        confidence_score=0.55,
    )
    listing = {
        "company_name": "Example Operator Ltd Example Site",
        "lat": 10.5, "lon": 20.5,
        "category": "pome",
    }
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=None,
    )
    assert updated.tonnage_source == "inventory_volume_tpd"
    assert updated.estimated_waste_tons_monthly == 4500.0
    assert updated.specialist_audit is None


def test_specialist_does_not_override_llm_web_evidence_cited():
    """An LLM-cited number wins over specialist regex (LLM has more context)."""
    result = _make_result(
        tonnage_source="web_evidence_cited",
        estimated_waste_tons_monthly=7500.0,
        confidence_score=0.80,
        tonnage_citation="Brave snippet: '250 tonnes per day' from operator's annual report",
    )
    listing = {
        "company_name": "Example Operator Ltd Example Site",
        "lat": 10.5, "lon": 20.5,
        "category": "pome",
    }
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=None,
    )
    assert updated.tonnage_source == "web_evidence_cited"
    assert updated.estimated_waste_tons_monthly == 7500.0


# ── No-specialist path ──────────────────────────────────────────────────────

def test_unknown_category_leaves_result_unchanged():
    result = _make_result(category="textile_recycling")  # not a known specialist
    listing = {"company_name": "Textile Co", "lat": 1.0, "lon": 1.0}
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=None,
    )
    assert updated is result  # exact same object


# ── Web-evidence blob is parsed ─────────────────────────────────────────────

def test_specialist_picks_up_inline_web_evidence_blob():
    """When the qualify path passes a flat web_evidence string, the
    specialist's regex helper should pull the tonnage out."""
    result = _make_result(
        tonnage_source="no_info_extracted",
        estimated_waste_tons_monthly=None,
    )
    listing = {"company_name": "Random Mill", "lat": 5.0, "lon": 100.0, "category": "pome"}
    blob = "Annual report cites 300 tonnes per day of POME effluent."
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=blob,
    )
    assert updated.tonnage_source == "web_evidence_cited"
    # 300 t/day × 30 = 9000 t/month, well within bound
    assert updated.estimated_waste_tons_monthly == pytest.approx(9000.0)
