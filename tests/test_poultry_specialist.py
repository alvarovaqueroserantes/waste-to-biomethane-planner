"""Tests for the poultry specialist — broiler vs layer routing."""
from __future__ import annotations

import pytest

from src.agentic_layer.specialists.poultry_specialist import PoultrySpecialist
from src.agentic_layer.specialists._base import TonnageTier


def test_default_proxy_returns_scaled_estimate():
    spec = PoultrySpecialist()
    v = spec.estimate_tonnage(
        candidate={"company_name": "Some Poultry Farm"},
        evidence_items=[],
    )
    # Default 50k birds × blended 36 kg/yr (30% layer share at 50 kg + 70% broiler at 30 kg)
    # = 50000 × 36 / 12 / 1000 = 150 t/month
    assert v.tier == TonnageTier.SCALED_ESTIMATE
    assert v.estimated_t_per_month == pytest.approx(150.0, rel=0.05)


def test_layer_only_farm_uses_layer_factor():
    spec = PoultrySpecialist()
    v = spec.estimate_tonnage(
        candidate={"company_name": "Sunny Egg Farm (Layer)"},
        evidence_items=[],
    )
    # 100% layer × 50 kg/yr × 50k birds / 12 / 1000 = 208.3 t/month
    assert v.tier == TonnageTier.SCALED_ESTIMATE
    assert v.estimated_t_per_month == pytest.approx(208.3, rel=0.05)
    assert v.inputs["layer_share"] == 1.0


def test_broiler_only_farm_uses_broiler_factor():
    spec = PoultrySpecialist()
    v = spec.estimate_tonnage(
        candidate={"company_name": "Ladang Ayam Broiler ABC"},
        evidence_items=[],
    )
    # 100% broiler × 30 kg/yr × 50k birds / 12 / 1000 = 125 t/month
    assert v.estimated_t_per_month == pytest.approx(125.0, rel=0.05)
    assert v.inputs["layer_share"] == 0.0


def test_explicit_evidence_overrides():
    spec = PoultrySpecialist()
    ev = [{"source": "brave", "snippet": "Farm produces 80 tonnes of litter per month"}]
    v = spec.estimate_tonnage(candidate={}, evidence_items=ev)
    assert v.tier == TonnageTier.WEB_EVIDENCE_CITED
    assert v.estimated_t_per_month == pytest.approx(80.0)
