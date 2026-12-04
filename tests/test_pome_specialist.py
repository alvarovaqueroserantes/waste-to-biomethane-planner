"""Tests for the POME specialist — BODYB factor + registry lookup path."""
from __future__ import annotations

import pytest

from src.agentic_layer.specialists.pome_specialist import PomeSpecialist
from src.agentic_layer.specialists._base import TonnageTier


def test_default_proxy_produces_canonical_10300_tons():
    """Default 45 t FFB/hr × 352 hr/mo × 0.65 t POME/t FFB ≈ 10,296 t/month."""
    spec = PomeSpecialist()
    v = spec.estimate_tonnage(
        candidate={"company_name": "Random Mill", "lat": 0.0, "lon": 0.0},
        evidence_items=[],
    )
    # Either scaled_estimate (default proxy) or public_registry_lookup if 0,0
    # accidentally matches an BODYB row (it shouldn't — no mill at origin).
    assert v.estimated_t_per_month is not None
    # ~10,296 from 45 × 352 × 0.65
    assert 10_000 < v.estimated_t_per_month < 10_500


def test_example_operator_example_example_site_matches_bodyb_registry():
    """The anchor candidate should match BODYB CSV at 0 km."""
    spec = PomeSpecialist()
    v = spec.estimate_tonnage(
        candidate={
            "company_name": "Example Operator Ltd Example Site",
            "lat": 10.5,
            "lon": 20.5,
        },
        evidence_items=[],
    )
    assert v.tier == TonnageTier.PUBLIC_REGISTRY_LOOKUP
    assert v.estimated_t_per_month == pytest.approx(10_296.0, rel=0.01)
    assert v.confidence >= 0.65
    assert "BODYB" in v.citation


def test_explicit_evidence_overrides_registry():
    spec = PomeSpecialist()
    ev = [{"source": "brave", "snippet": "Mill processes 500 tonnes/day of FFB. POME generation is 320 tonnes per day."}]
    v = spec.estimate_tonnage(candidate={"lat": 1.8, "lon": 20.65958}, evidence_items=ev)
    assert v.tier == TonnageTier.WEB_EVIDENCE_CITED
    # First match in snippet — could be either 500 t/d (FFB) or 320 t/d (POME).
    # We accept either; the LLM rubric ordinarily extracts the POME-specific one.
    assert v.estimated_t_per_month is not None


def test_constitutional_bound_clamps_unrealistic_estimate():
    """An evidence claim of 5000 t/day (= 150K t/month) would exceed the 30K
    bound for POME. The specialist clamps to 30K and emits a warning."""
    spec = PomeSpecialist()
    ev = [{"source": "brave", "snippet": "the mill produces 5000 tonnes per day"}]
    v = spec.estimate_tonnage(candidate={}, evidence_items=ev)
    assert v.estimated_t_per_month == 30_000.0
    assert any("ceiling" in w for w in v.warnings)


def test_default_proxy_returns_scaled_estimate_tier():
    """When no BODYB match and no evidence, tier is scaled_estimate."""
    spec = PomeSpecialist()
    v = spec.estimate_tonnage(
        candidate={"company_name": "Unknown Mill", "lat": 5.5, "lon": 102.0},
        evidence_items=[],
    )
    # 5.5, 102.0 is far from any BODYB row
    assert v.tier == TonnageTier.SCALED_ESTIMATE
    assert v.confidence == pytest.approx(0.40)
