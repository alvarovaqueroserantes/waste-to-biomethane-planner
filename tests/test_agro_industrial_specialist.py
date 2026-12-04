"""Tests for the agro-industrial specialist — sub-type routing by name tokens."""
from __future__ import annotations

import pytest

from src.agentic_layer.specialists.agro_industrial_specialist import (
    AgroIndustrialSpecialist,
    _detect_subtype,
)
from src.agentic_layer.specialists._base import TonnageTier


@pytest.mark.parametrize("name,expected_subtype", [
    ("ABC Rubber Processing Plant", "rubber"),
    ("Tapioca Starch Factory Ltd", "starch"),
    ("Heineken CountryA Brewery", "brewery"),
    ("Susu Dairy Co-op", "dairy"),
    ("CITYT Slaughterhouse Abattoir", "slaughterhouse"),
    ("Padi Beras Rice Mill", "rice"),
    ("PeerJ Sugar Mill CityQ", "sugar"),
    ("Fish Processing Ltd", "fish"),
    ("Kilang Tauhu Tofu Factory", "tofu"),
    ("Generic Industrial Plant", None),
])
def test_subtype_detection(name, expected_subtype):
    assert _detect_subtype(name) == expected_subtype


def test_slaughterhouse_estimate():
    """P8 — assertions cover the DETERMINISTIC FLOOR specifically. The
    public ``estimate_tonnage`` now runs KG-prior + LLM-reasoning first;
    these tests pin the factor-math floor that backs all of them."""
    spec = AgroIndustrialSpecialist()
    v = spec._deterministic_estimate(
        {"company_name": "CITYT Slaughterhouse Abattoir"},
    )
    # 8000 animals × 0.05 t/animal = 400 t/month
    assert v.tier == TonnageTier.SCALED_ESTIMATE
    assert v.estimated_t_per_month == pytest.approx(400.0, rel=0.05)
    assert v.inputs["subtype"] == "slaughterhouse"
    assert v.inputs["subtype_source"] == "name_token_match"


def test_dairy_estimate():
    spec = AgroIndustrialSpecialist()
    v = spec._deterministic_estimate({"company_name": "Dairy Susu Co-op"})
    # 600 cows × 25 kg/cow/day × 30 d / 1000 = 450 t/month
    assert v.estimated_t_per_month == pytest.approx(450.0, rel=0.05)
    assert v.inputs["subtype"] == "dairy"


def test_unknown_subtype_falls_back_to_brewery_default():
    """Generic name → median brewery default."""
    spec = AgroIndustrialSpecialist()
    v = spec._deterministic_estimate({"company_name": "Generic Industrial Plant"})
    assert v.inputs["subtype"] == "brewery"
    assert v.inputs["subtype_source"] == "median_default_brewery"
    # 1500 t grain/mo × 0.4 = 600 t/month
    assert v.estimated_t_per_month == pytest.approx(600.0, rel=0.05)
