"""W11 — Heat-consumer registry + clustering tests."""
from __future__ import annotations

import math

import pytest

from src.business_case.heat_consumer_registry import (
    HeatConsumerCluster,
    build_heat_consumer_context,
    haversine_km,
    heat_anchor_score,
    objective_mode_from_env,
)


def _consumer(cid: str, lat: float, lon: float, mwh: float = 5000.0) -> dict:
    return {
        "candidate_id": cid,
        "optimizer_category": "heat_consumer",
        "lat": lat,
        "lon": lon,
        "annual_thermal_mwh": mwh,
    }


def test_empty_input_returns_zero_cluster():
    cluster = build_heat_consumer_context([], hub_lat=1.5, hub_lon=103.5)
    assert cluster.size == 0
    assert cluster.weighted_mwh == 0
    assert heat_anchor_score(cluster) == 0


def test_single_consumer_inside_radius():
    consumers = [_consumer("c1", 1.51, 103.51, mwh=10_000)]
    cluster = build_heat_consumer_context(consumers, hub_lat=1.50, hub_lon=103.50, cluster_radius_km=12)
    assert cluster.size == 1
    assert cluster.weighted_mwh == pytest.approx(10_000)
    assert cluster.nearest_consumer_id == "c1"
    assert cluster.cluster_centroid_lat == pytest.approx(1.51)


def test_consumer_outside_radius_excluded_from_cluster_but_kept_as_nearest():
    consumers = [
        _consumer("inside", 1.51, 103.51, mwh=5_000),
        _consumer("outside", 2.50, 103.50, mwh=20_000),
    ]
    cluster = build_heat_consumer_context(consumers, hub_lat=1.50, hub_lon=103.50, cluster_radius_km=12)
    assert cluster.size == 1  # outside is excluded
    assert cluster.nearest_consumer_id == "inside"


def test_heat_anchor_score_drops_with_distance():
    near = HeatConsumerCluster(
        size=3, weighted_mwh=15_000, distance_to_centroid_km=1.0,
        nearest_consumer_id="x", nearest_consumer_distance_km=1.0,
        cluster_centroid_lat=1.0, cluster_centroid_lon=21.07366,
    )
    far = HeatConsumerCluster(
        size=3, weighted_mwh=15_000, distance_to_centroid_km=10.0,
        nearest_consumer_id="x", nearest_consumer_distance_km=10.0,
        cluster_centroid_lat=1.0, cluster_centroid_lon=21.07366,
    )
    assert heat_anchor_score(near) > heat_anchor_score(far)


def test_heat_anchor_score_caps_at_alpha():
    cluster = HeatConsumerCluster(
        size=100, weighted_mwh=1e9, distance_to_centroid_km=0.0,
        nearest_consumer_id="x", nearest_consumer_distance_km=0.0,
        cluster_centroid_lat=1.0, cluster_centroid_lon=21.07366,
    )
    assert heat_anchor_score(cluster, alpha=0.35) <= 0.35


def test_haversine_countryc_to_region_a_example_town():
    """SG city centre → CITYT causeway ≈ 30 km."""
    d = haversine_km(1.2966, 103.7764, 1.4555, 103.7610)
    assert 16 < d < 23  # SG to CITYT Sentral


def test_objective_mode_from_env_default(monkeypatch):
    monkeypatch.delenv("WTB_OBJECTIVE_MODE", raising=False)
    assert objective_mode_from_env() == "feedstock_first"


def test_objective_mode_from_env_heat_first(monkeypatch):
    monkeypatch.setenv("WTB_OBJECTIVE_MODE", "heat_first")
    assert objective_mode_from_env() == "heat_first"


def test_objective_mode_from_env_ignores_invalid(monkeypatch):
    monkeypatch.setenv("WTB_OBJECTIVE_MODE", "garbage")
    assert objective_mode_from_env(default="balanced") == "balanced"
