"""H1 integration tests — the qualify path lifts candidates to Tier-1
when the H1 evidence enrichment encodes a verdict into the blob."""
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
    """H2.B persistence is on by default and would otherwise leak state
    across tests. Point each test at its own tmp KG file."""
    monkeypatch.setenv("WTB_ENTITY_CAPACITY_KG_PATH", str(tmp_path / "kg.sqlite3"))
    reset_entity_capacity_kg_singleton()
    yield
    reset_entity_capacity_kg_singleton()


def _make_result(**overrides):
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


# ── Path 1: explicit tonnage from H1 header → Tier-1 ────────────────────────

def test_h1_explicit_tonnage_promotes_to_web_evidence_cited():
    blob = (
        "[H1_VERDICT grade=contains_explicit_tonnage t_per_month=8500.0 "
        "confidence=0.90 source=retrieval_evaluator "
        "citation_url=https://op.example.com/report.pdf]\n"
        "- Annual Report (https://op.example.com/report.pdf): 280 t/day."
    )
    listing = {"company_name": "Test Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    updated = _agent()._apply_specialist_override(
        result=_make_result(), listing=listing, web_evidence=blob,
    )
    assert updated.tonnage_source == "web_evidence_cited"
    assert 8000 < updated.estimated_waste_tons_monthly < 9000
    assert "example.com" in (updated.tonnage_citation or "")
    assert updated.confidence_score >= 0.85
    assert updated.specialist_audit is not None
    assert updated.specialist_audit["tier"] == "web_evidence_cited"


# ── Path 2: capacity proxy → factor scaled → Tier-1 ─────────────────────────

def test_h1_capacity_proxy_promotes_via_factor():
    blob = (
        "[H1_VERDICT grade=contains_capacity_proxy ffb_t_per_hour=60.0 "
        "confidence=0.75 source=retrieval_evaluator "
        "citation_url=https://op.example.com/2023-AR.html]"
    )
    listing = {"company_name": "Test Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    updated = _agent()._apply_specialist_override(
        result=_make_result(), listing=listing, web_evidence=blob,
    )
    assert updated.tonnage_source == "web_evidence_cited"
    # 60 t FFB/hr × 352 hr/mo × 0.65 = 13,728
    assert 13000 < updated.estimated_waste_tons_monthly < 14500
    assert updated.tonnage_citation is not None
    assert "example.com" in updated.tonnage_citation


# ── Path 3: PDF extraction t/month wins over blob value ─────────────────────

def test_h1_pdf_t_per_month_takes_precedence():
    blob = (
        "[H1_VERDICT grade=contains_explicit_tonnage t_per_month=5000.0 "
        "confidence=0.90 source=retrieval_evaluator "
        "citation_url=https://snippet.example.com]\n"
        "[H1_PDF url=https://op.example.com/AR.pdf t_per_month=11000.0 page=42 method=regex_explicit]"
    )
    listing = {"company_name": "Test Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    updated = _agent()._apply_specialist_override(
        result=_make_result(), listing=listing, web_evidence=blob,
    )
    # Specialist clamps to PomeBound 1500-30000; 11000 is in band → stays.
    assert updated.tonnage_source == "web_evidence_cited"
    assert 10000 < updated.estimated_waste_tons_monthly < 12000
    assert updated.specialist_audit.get("inputs", {}).get("pdf_method") == "regex_explicit"
    assert updated.tonnage_citation == "https://op.example.com/AR.pdf"


# ── Path 4: H1 verdict does NOT override Tier-1 LLM verdict ─────────────────

def test_h1_does_not_override_existing_llm_web_evidence_cited():
    """LLM-cited Tier-1 wins over the regex pipeline."""
    blob = (
        "[H1_VERDICT grade=contains_explicit_tonnage t_per_month=8500.0 "
        "confidence=0.90 source=retrieval_evaluator citation_url=https://x.com]"
    )
    listing = {"company_name": "Test Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    result = _make_result(
        tonnage_source="web_evidence_cited",
        estimated_waste_tons_monthly=12345.0,
        tonnage_citation="LLM extracted from Bloomberg article",
        confidence_score=0.82,
    )
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=blob,
    )
    # Preserved — same object, not the H1 number.
    assert updated.tonnage_source == "web_evidence_cited"
    assert updated.estimated_waste_tons_monthly == 12345.0
    assert "Bloomberg" in updated.tonnage_citation


# ── Path 5: H1 verdict does NOT override inventory_volume_tpd ───────────────

def test_h1_does_not_override_clients_inventory_data():
    blob = (
        "[H1_VERDICT grade=contains_explicit_tonnage t_per_month=8500.0 "
        "confidence=0.90 source=retrieval_evaluator citation_url=https://x.com]"
    )
    listing = {"company_name": "Test Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    result = _make_result(
        tonnage_source="inventory_volume_tpd",
        estimated_waste_tons_monthly=4500.0,
        confidence_score=0.55,
    )
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=blob,
    )
    assert updated.tonnage_source == "inventory_volume_tpd"
    assert updated.estimated_waste_tons_monthly == 4500.0


# ── Path 6: NO H1 header → legacy specialist factor scaling ─────────────────

def test_no_h1_header_falls_through_to_specialist():
    blob = "Some Mill Google Maps card; no structured headers here."
    listing = {"company_name": "Test Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    updated = _agent()._apply_specialist_override(
        result=_make_result(), listing=listing, web_evidence=blob,
    )
    # Should land on scaled_estimate (default operator proxy) or
    # public_registry_lookup if the BODYB CSV has a near match.
    assert updated.tonnage_source in {"scaled_estimate", "public_registry_lookup"}
    # The H1 audit dict should NOT be present.
    if updated.specialist_audit:
        assert updated.specialist_audit.get("inputs", {}).get("h1_grade") is None


# ── Path 7: GENERIC_LISTING grade → no upgrade, falls to legacy path ────────

def test_h1_generic_listing_does_not_upgrade():
    blob = (
        "[H1_VERDICT grade=generic_listing confidence=0.40 source=retrieval_evaluator "
        "citation_url=https://maps.google.com/x]\n"
        "- Mill (https://maps.google.com/x): Address: 123 Main."
    )
    listing = {"company_name": "Test Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    updated = _agent()._apply_specialist_override(
        result=_make_result(), listing=listing, web_evidence=blob,
    )
    # Generic listing → no upgrade → falls through to legacy specialist path.
    assert updated.tonnage_source in {"scaled_estimate", "public_registry_lookup"}


# ── Constitutional clamping ─────────────────────────────────────────────────

def test_h1_clamps_out_of_band_explicit_tonnage():
    """A regex hit yielding 80,000 t/month must be clamped to the POME
    band ceiling (30,000 t/month)."""
    blob = (
        "[H1_VERDICT grade=contains_explicit_tonnage t_per_month=80000.0 "
        "confidence=0.90 source=retrieval_evaluator citation_url=https://x.com]"
    )
    listing = {"company_name": "Mega Mill", "lat": 1.0, "lon": 100.0, "category": "pome"}
    updated = _agent()._apply_specialist_override(
        result=_make_result(), listing=listing, web_evidence=blob,
    )
    assert updated.tonnage_source == "web_evidence_cited"
    # POME constitutional ceiling is 30K t/month.
    assert updated.estimated_waste_tons_monthly <= 30000.0
    warns = updated.specialist_audit.get("warnings") or []
    assert any("ceiling" in w for w in warns)


# ── Unknown category → no H1 upgrade ────────────────────────────────────────

def test_h1_unknown_category_returns_unchanged():
    blob = (
        "[H1_VERDICT grade=contains_explicit_tonnage t_per_month=8500.0 "
        "confidence=0.90 source=retrieval_evaluator citation_url=https://x.com]"
    )
    listing = {"company_name": "Whatever", "lat": 1.0, "lon": 100.0}
    result = _make_result(category="textile_recycling")
    updated = _agent()._apply_specialist_override(
        result=result, listing=listing, web_evidence=blob,
    )
    # Specialist lookup fails → returns result object unchanged.
    assert updated is result
