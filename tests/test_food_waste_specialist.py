"""Tests for the food-waste specialist (collector + catchment-population paths)."""
from __future__ import annotations

import pytest

from src.agentic_layer.specialists.food_waste_specialist import FoodWasteSpecialist
from src.agentic_layer.specialists._base import TonnageTier


def test_collector_fleet_path():
    """P8 — assertions pin the DETERMINISTIC FLOOR path. The full
    ``estimate_tonnage`` now runs KG-prior + LLM reasoning first."""
    spec = FoodWasteSpecialist()
    v = spec._deterministic_estimate(
        {"company_name": "Region A Example Town Food Waste Collector Ltd"},
    )
    # 4 trucks × 4000 kg/truck/day × 26 d / 1000 = 416 t/month
    assert v.tier == TonnageTier.SCALED_ESTIMATE
    assert v.estimated_t_per_month == pytest.approx(416.0, rel=0.05)
    assert v.inputs["path"] == "collector_fleet"


def test_catchment_population_path():
    spec = FoodWasteSpecialist()
    v = spec._deterministic_estimate(
        {"company_name": "Central Kitchen Waste Treatment Plant"},
    )
    # 80000 pop × 0.4 kg/cap/day × 30 d × 0.35 capture / 1000 = 336 t/month
    assert v.estimated_t_per_month == pytest.approx(336.0, rel=0.05)
    assert v.inputs["path"] == "catchment_population"


def test_explicit_evidence_overrides():
    spec = FoodWasteSpecialist()
    ev = [{"source": "brave", "snippet": "the plant handles 1,200 tonnes/month of food waste"}]
    v = spec.estimate_tonnage(candidate={}, evidence_items=ev)
    assert v.tier == TonnageTier.WEB_EVIDENCE_CITED
    assert v.estimated_t_per_month == pytest.approx(1200.0)
