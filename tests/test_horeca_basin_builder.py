"""W10 — HORECA aggregated-basin builder tests."""
from __future__ import annotations

import pytest

from src.agentic_layer.services.horeca_basin_builder import (
    BasinInput,
    build_basin_candidate,
    build_basins,
)


def test_basin_emits_horeca_basin_category():
    basin = BasinInput(
        basin_id="MY-J-RegionL-Mukim_15",
        admin_level="mukim",
        centroid_lat=1.5,
        centroid_lon=103.7,
        restaurant_count=120,
        hotel_count=10,
        hotel_rooms_avg=15,
        household_count=3000,
        country_iso2="MY",
    )
    cand = build_basin_candidate(basin)
    assert cand.optimizer_category == "horeca_basin"
    assert cand.thermo_role == "nitrogen_rich"
    assert cand.source_type == "aggregated_basin"
    assert cand.tonnage_source == "density_model"


def test_basin_tonnage_estimate_uses_density_coefficients():
    """1 restaurant × 25 kg/day × 30 days / 1000 = 0.75 tons/month."""
    basin = BasinInput(
        basin_id="solo-restaurant",
        admin_level="kelurahan",
        centroid_lat=1.0, centroid_lon=21.07366,
        restaurant_count=1,
    )
    cand = build_basin_candidate(basin)
    assert cand.estimated_waste_tons_monthly == pytest.approx(0.75)


def test_basin_tonnage_aggregates_components():
    basin = BasinInput(
        basin_id="mixed",
        admin_level="mukim",
        centroid_lat=1.5, centroid_lon=20.65958,
        restaurant_count=10,        # 10 × 25 = 250 kg/d
        fast_food_count=5,          # 5 × 18  = 90
        cafe_count=20,              # 20 × 8  = 160
        hotel_count=2,
        hotel_rooms_avg=50,         # 2 × 50 × 1.2 = 120
        household_count=1000,       # 1000 × 0.4 = 400
    )
    # Total daily kg = 250+90+160+120+400 = 1020
    # Monthly tons = 1020 × 30 / 1000 = 30.6
    cand = build_basin_candidate(basin)
    assert cand.estimated_waste_tons_monthly == pytest.approx(30.6)


def test_basin_confidence_capped_at_06_for_density_model():
    """Constitutional Critic enforces a 0.6 confidence ceiling on
    density_model rows."""
    basin = BasinInput(
        basin_id="huge", admin_level="district",
        centroid_lat=1.0, centroid_lon=21.07366,
        restaurant_count=10_000,
    )
    cand = build_basin_candidate(basin)
    assert cand.confidence_score <= 0.6


def test_basin_candidate_id_is_stable():
    a = build_basin_candidate(BasinInput(
        basin_id="abc", admin_level="mukim",
        centroid_lat=1.0, centroid_lon=21.07366,
        restaurant_count=5,
    ))
    b = build_basin_candidate(BasinInput(
        basin_id="abc", admin_level="mukim",
        centroid_lat=1.0, centroid_lon=21.07366,
        restaurant_count=5,
    ))
    assert a.candidate_id == b.candidate_id


def test_basin_to_candidate_dict_roundtrips():
    basin = BasinInput(
        basin_id="json-test", admin_level="mukim",
        centroid_lat=1.0, centroid_lon=21.07366,
        restaurant_count=5,
    )
    d = build_basin_candidate(basin).to_candidate_dict()
    assert d["optimizer_category"] == "horeca_basin"
    assert d["collection_cost_profile"] == "diffuse_pickup"
    assert d["restaurant_count"] == 5
    assert d["admin_level"] == "mukim"


def test_build_basins_emits_list_of_dicts():
    basins = [
        BasinInput(basin_id=f"b{i}", admin_level="mukim",
                   centroid_lat=1.0+i*0.01, centroid_lon=21.07366+i*0.01,
                   restaurant_count=10)
        for i in range(3)
    ]
    out = build_basins(basins)
    assert len(out) == 3
    assert all(d["optimizer_category"] == "horeca_basin" for d in out)
    assert all("candidate_id" in d for d in out)
