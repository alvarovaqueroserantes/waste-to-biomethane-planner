"""S1 — Confirm `RegistryFanOut.from_country_pack(pack)` produces the
same verdict as the legacy hardcoded fan-out for the same candidate.

This is the additive-refactor safety net: both code paths must agree
byte-for-byte on the Example Site anchor case before any caller switches over.
"""
from __future__ import annotations

import pytest

from src.agentic_layer.services.country_pack import (
    load_country_pack,
    reset_cache as reset_pack_cache,
)
from src.agentic_layer.specialists.enrichers.registry_fanout import (
    RegistryFanOut,
)


@pytest.fixture(autouse=True)
def _clean():
    reset_pack_cache()
    yield
    reset_pack_cache()


def _example_site_anchor():
    return {
        "company_name": "Example Operator Ltd Example Site",
        "lat": 10.0298, "lon": 20.8576,
        "category": "pome",
    }


def _peerj_example_site():
    return {
        "company_name": "Peer B Holdings Example Site",
        "lat": 1.7393, "lon": 20.5,
        "category": "pome",
    }


# ── Equivalence ────────────────────────────────────────────────────────────


def test_pack_driven_matches_legacy_on_example_site_anchor():
    """Same candidate must produce the same `t_per_month`,
    `confidence`, and `sources` under both code paths."""
    legacy = RegistryFanOut()
    pack = load_country_pack("MY")
    pack_driven = RegistryFanOut.from_country_pack(pack)

    legacy_verdict = legacy.lookup(_example_site_anchor())
    pack_verdict = pack_driven.lookup(_example_site_anchor())

    assert legacy_verdict.t_per_month == pack_verdict.t_per_month
    assert legacy_verdict.confidence == pack_verdict.confidence
    assert set(legacy_verdict.sources) == set(pack_verdict.sources)
    assert legacy_verdict.agreement_count == pack_verdict.agreement_count


def test_pack_driven_matches_legacy_on_peerj_5_source_consensus():
    legacy = RegistryFanOut()
    pack = load_country_pack("MY")
    pack_driven = RegistryFanOut.from_country_pack(pack)

    legacy_verdict = legacy.lookup(_peerj_example_site())
    pack_verdict = pack_driven.lookup(_peerj_example_site())

    assert legacy_verdict.t_per_month == pack_verdict.t_per_month
    assert legacy_verdict.confidence == pack_verdict.confidence
    assert set(legacy_verdict.sources) == set(pack_verdict.sources)


def test_pack_driven_loads_correct_number_of_enrichers():
    pack = load_country_pack("MY")
    pack_driven = RegistryFanOut.from_country_pack(pack)
    assert len(pack_driven._enrichers) == 5


def test_pack_driven_propagates_pome_conversion_constants():
    pack = load_country_pack("MY")
    pack_driven = RegistryFanOut.from_country_pack(pack)
    # MY pack has ops_hr=352, pome_t_per_t_ffb=0.65 — matches the
    # hardcoded class defaults.
    assert pack_driven._ops_hr_per_month == 352.0
    assert pack_driven._pome_per_ffb == 0.65


def test_pack_driven_handles_unknown_enricher_slug_gracefully():
    """A future pack referencing an enricher slug that's not in
    `_ENRICHER_CLASSES` must skip it with a warning rather than crash."""
    from dataclasses import replace
    from src.agentic_layer.services.country_pack import RegistrySpec, MatchThresholds

    pack = load_country_pack("MY")
    fake_reg = RegistrySpec(
        id="fake_unknown",
        name="Fake (does not exist)",
        enricher="this_enricher_does_not_exist",
        csv="nope.csv",
        categories=("pome",),
        match=MatchThresholds(haversine_threshold_km=0.5, name_jaccard_threshold=0.6),
    )
    patched_pack = replace(pack, registries=tuple(list(pack.registries) + [fake_reg]))
    pack_driven = RegistryFanOut.from_country_pack(patched_pack)
    # The unknown enricher must NOT be instantiated.
    assert len(pack_driven._enrichers) == 5


# ── Custom constructor params ──────────────────────────────────────────────


def test_constructor_accepts_explicit_pome_constants():
    """Direct constructor injection of POME constants (for non-MY packs)."""
    custom = RegistryFanOut(ops_hr_per_month=400.0, pome_per_ffb=0.70)
    assert custom._ops_hr_per_month == 400.0
    assert custom._pome_per_ffb == 0.70


def test_constructor_defaults_match_class_constants():
    """Default constructor preserves legacy 352 hr/mo × 0.65 t/t."""
    default = RegistryFanOut()
    assert default._ops_hr_per_month == 352.0
    assert default._pome_per_ffb == 0.65
