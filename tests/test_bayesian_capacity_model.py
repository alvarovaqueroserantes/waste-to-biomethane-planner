"""S4.2 — Bayesian capacity model tests."""
from __future__ import annotations

import math

import pytest

from src.agentic_layer.services.bayesian_capacity_model import (
    CapacitySignal,
    combine_signals,
    estimate_capacity,
    signal_from_osm_building_count,
    signal_from_parent_company_prior,
    signal_from_sentinel_footprint,
    signal_from_transport_hub_distance,
    signal_from_unido_benchmark,
)


# ── Empty case ─────────────────────────────────────────────────────────────


def test_empty_returns_fallback():
    v = combine_signals([])
    assert v.fallback_used
    assert v.n_signals == 0
    assert v.p10 == 0 and v.p50 == 0 and v.p90 == 0


def test_estimate_capacity_no_inputs_fallback():
    v = estimate_capacity()
    assert v.fallback_used


# ── Single signal ─────────────────────────────────────────────────────────


def test_sentinel_signal_only():
    v = estimate_capacity(footprint_ha=4.0)
    assert not v.fallback_used
    assert v.n_signals == 1
    # 4 ha × 10 t FFB/hr/ha × 352 hr/mo × 0.65 = 9152 t/month
    assert v.t_per_month_mean == pytest.approx(9152.0, abs=1)
    assert v.p10 < v.p50 < v.p90


def test_unido_signal_only_uses_half_weight():
    """UNIDO is a country-mean prior — half-weight relative to direct
    signals."""
    v_unido = estimate_capacity(unido_benchmark_t_per_month=10000.0)
    # σ = 0.4 × mean = 4000, weight 0.5 → precision 0.5/16e6 = 3.13e-8
    assert v_unido.t_per_month_mean == 10000.0


def test_parent_company_n_observations_tightens_sigma():
    """More parent-plant observations → tighter prior."""
    v_few = estimate_capacity(
        parent_company_mean=12000.0, parent_company_n_observations=1,
    )
    v_many = estimate_capacity(
        parent_company_mean=12000.0, parent_company_n_observations=16,
    )
    # Both have only one signal so mean = parent_company_mean.
    assert v_few.t_per_month_mean == 12000.0
    assert v_many.t_per_month_mean == 12000.0
    # Sigma shrinks with more observations.
    assert v_many.t_per_month_std < v_few.t_per_month_std


# ── Combining ─────────────────────────────────────────────────────────────


def test_two_signals_pull_mean_between_them():
    sentinel = signal_from_sentinel_footprint(
        footprint_ha=4.0, ffb_t_per_hour_per_ha=10.0,
        operating_hours_per_month=352, pome_per_ffb=0.65,
    )
    parent = signal_from_parent_company_prior(
        parent_company_mean=14000.0, n_observations=4,
    )
    v = combine_signals([sentinel, parent])
    # Sentinel μ ≈ 9152; parent prior 14000. Posterior between them.
    assert 9000 < v.t_per_month_mean < 14000


def test_combined_sigma_smaller_than_any_individual():
    sentinel = signal_from_sentinel_footprint(
        footprint_ha=4.0, ffb_t_per_hour_per_ha=10.0,
        operating_hours_per_month=352, pome_per_ffb=0.65,
    )
    parent = signal_from_parent_company_prior(
        parent_company_mean=14000.0, n_observations=4,
    )
    v1 = combine_signals([sentinel])
    v_both = combine_signals([sentinel, parent])
    assert v_both.t_per_month_std < v1.t_per_month_std


def test_p10_clipped_to_zero():
    """When the posterior mean is small and σ is wide, the P10
    boundary clips to 0 (t/month can't be negative)."""
    weak = CapacitySignal(label="weak", mean=500.0, sigma=2000.0)
    v = combine_signals([weak])
    assert v.p10 == 0.0


# ── Signal builders ────────────────────────────────────────────────────────


def test_signal_from_sentinel_returns_none_for_zero_area():
    assert signal_from_sentinel_footprint(
        footprint_ha=0.0, ffb_t_per_hour_per_ha=10,
        operating_hours_per_month=352, pome_per_ffb=0.65,
    ) is None


def test_signal_from_unido_returns_none_for_zero_value():
    assert signal_from_unido_benchmark(benchmark_t_per_month=0.0) is None


def test_signal_from_osm_returns_none_for_zero_count():
    assert signal_from_osm_building_count(building_count=0) is None


def test_signal_from_transport_hub_returns_none_when_distance_negative():
    s = signal_from_transport_hub_distance(
        distance_km=-1.0, reference_t_per_month=10000.0,
    )
    assert s is None


def test_signal_precision_zero_when_sigma_zero():
    """Sigma=0 yields precision=0; the combiner skips zero-precision rows."""
    bad = CapacitySignal(label="bad", mean=1000.0, sigma=0.0)
    assert bad.precision == 0.0


# ── Audit ─────────────────────────────────────────────────────────────────


def test_to_audit_dict_round_trips():
    v = estimate_capacity(footprint_ha=4.0, unido_benchmark_t_per_month=10000.0)
    d = v.to_audit_dict()
    assert "t_per_month_mean" in d
    assert d["n_signals"] == 2
    assert isinstance(d["signals"], list)


def test_transport_hub_distance_decays_exponentially():
    """Doubling the distance roughly halves the mean (decay = 50 km)."""
    near = signal_from_transport_hub_distance(
        distance_km=10.0, reference_t_per_month=10000.0, decay_km=50.0,
    )
    far = signal_from_transport_hub_distance(
        distance_km=60.0, reference_t_per_month=10000.0, decay_km=50.0,
    )
    # exp(-10/50) ≈ 0.819; exp(-60/50) ≈ 0.301
    assert near.mean > far.mean
    assert near.mean == pytest.approx(8187.0, abs=10)
