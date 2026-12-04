"""S1 parity guard — byte-equality between the legacy
`config/discovery_keywords/*.yaml` factor blocks and the new
`config/country_packs/MY.yaml` pack.

This test is the SAFETY NET for the entire S1 refactor. As callers move
to pack-driven mode (Sprints 1.5 + 1.6), this test guarantees the
underlying values haven't drifted: every `tonnage_factors`,
`default_operator_proxy`, `constitutional_bound`, and (for HORECA)
`density_coefficients` block in the MY pack must equal its counterpart
in the corpus YAML.

If this test fails, you have a real numerical change — re-validate it
against the source citations before continuing.
"""
from __future__ import annotations

import pytest
import yaml

from src.agentic_layer.config.keyword_corpus import load_corpus
from src.agentic_layer.services.country_pack import (
    load_country_pack,
    reset_cache,
)


@pytest.fixture(autouse=True)
def _clean_caches():
    reset_cache()
    yield
    reset_cache()


def _corpus_block(category: str, block_name: str) -> dict:
    """Read a factor block straight from the corpus YAML."""
    bundle = load_corpus()
    cat = bundle.get(category)
    assert cat is not None, f"corpus missing category {category!r}"
    block = cat.raw.get(block_name, {}) or {}
    assert isinstance(block, dict), (
        f"corpus block {category}.{block_name} is not a dict"
    )
    return block


def _pack_block(category: str, block_name: str) -> dict:
    """Read the same block from the MY country pack."""
    pack = load_country_pack("MY")
    factors = pack.factors_for(category)
    assert factors is not None, f"MY pack missing category {category!r}"
    return getattr(factors, block_name)


# ── Per-category parity ─────────────────────────────────────────────────────


@pytest.mark.parametrize("category", [
    "pome", "poultry", "food_waste",
    "municipal_organic", "agro_industrial", "horeca_basin",
])
def test_tonnage_factors_byte_equal(category):
    corpus = _corpus_block(category, "tonnage_factors")
    pack = _pack_block(category, "tonnage_factors")
    assert pack == corpus, (
        f"tonnage_factors drift for {category}:\n"
        f"  corpus = {corpus}\n  pack   = {pack}"
    )


@pytest.mark.parametrize("category", [
    "pome", "poultry", "food_waste",
    "municipal_organic", "agro_industrial", "horeca_basin",
])
def test_default_operator_proxy_byte_equal(category):
    corpus = _corpus_block(category, "default_operator_proxy")
    pack = _pack_block(category, "default_operator_proxy")
    assert pack == corpus


@pytest.mark.parametrize("category", [
    "pome", "poultry", "food_waste",
    "municipal_organic", "agro_industrial", "horeca_basin",
])
def test_constitutional_bound_byte_equal(category):
    corpus = _corpus_block(category, "constitutional_bound")
    pack = _pack_block(category, "constitutional_bound")
    assert pack == corpus


def test_horeca_density_coefficients_byte_equal():
    corpus = _corpus_block("horeca_basin", "density_coefficients")
    pack = _pack_block("horeca_basin", "density_coefficients")
    assert pack == corpus


# ── Sentinel-2 size bands match the in-code constants ──────────────────────


def test_pome_sentinel_bands_match_hardcoded_constants():
    """The MY pack must encode the same 5-bucket size→throughput map
    that lives in `services/_footprint_ha_to_ffb_t_per_hour` today
    (see sentinel2_size_enricher.py:45-55).

    The function under test:
        ≤ 2 ha  → 15 t FFB/hr
        ≤ 3 ha  → 30 t FFB/hr
        ≤ 5 ha  → 45 t FFB/hr
        ≤ 7 ha  → 60 t FFB/hr
        > 7 ha  → 75 t FFB/hr
    """
    pack = load_country_pack("MY")
    bands = pack.factors_for("pome").sentinel2_size_bands
    expected_thresholds = [(2.0, 15.0), (3.0, 30.0), (5.0, 45.0),
                           (7.0, 60.0), (999.0, 75.0)]
    actual = [(b["max_ha"], b["ffb_t_per_hour"]) for b in bands]
    assert actual == expected_thresholds


def test_pome_biogas_to_ffb_constant_matches_retrieval_evaluator():
    """The MY pack must encode the 30 t FFB/hr per MW conversion
    that lives in `services/retrieval_evaluator.py:318`."""
    pack = load_country_pack("MY")
    assert pack.factors_for("pome").biogas_to_ffb["ffb_t_per_hour_per_mw"] == 30.0


def test_pome_agencys_conversion_matches_agencys_enricher():
    """The MY pack's AGENCYS registry block must carry the same conversion
    constants that live in `enrichers/agencys_enricher.py:72-73` today."""
    pack = load_country_pack("MY")
    agencys = pack.registry_by_id("agencys")
    assert agencys is not None
    assert agencys.conversion["pome_density_t_per_m3"] == 1.0
    assert agencys.conversion["pome_per_ffb"] == 0.65
    assert agencys.conversion["operating_hours_per_day"] == 16


# ── Currency & border parity with existing in-code constants ────────────────


def test_my_currency_iso_is_myr():
    """site_scout_agent.py:137 has `eur_myr_exchange_rate` default 4.70."""
    pack = load_country_pack("MY")
    assert pack.currency.iso == "MYR"
    assert pack.currency.eur_local_exchange_rate == 4.70


def test_my_border_latitude_with_countryc():
    """config/settings.py:172-183 has `WTB_BORDER_LATITUDE` defaulting to
    the SG-MY border at ~1.45 N."""
    pack = load_country_pack("MY")
    sg = pack.border_with("SG")
    assert sg is not None
    assert sg.border_latitude == 1.45
