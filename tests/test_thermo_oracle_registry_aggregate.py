"""P9.A4 — ThermoOracle registry-aggregate biomethane tests.

The PO's audit flagged that the plant-level biomethane figure
(~690 K Nm³/y, POME + poultry only) was presented alongside the
aggregate envelope tonnage (~3.4 M t/y across 6 categories). The two
shared no input basis (factor-100 inconsistency).

After P9.A4 the ThermoOracle exposes ``predict_for_registry`` which
consumes the same approved-candidate list the DCF aggregates against
and emits an aggregate biomethane figure that is dimensionally
consistent with the envelope. The plant-level number is preserved as
``facility_predictions``; the new figure sits beside it under
``registry_aggregate``.

These tests pin:

  • Catalog loads correctly with all 6 categories
  • Sub-type lookup for agro_industrial works
  • Aggregate calculation across all 6 categories produces a number
    consistent with peer-reviewed per-category yields
  • Empty registry / missing yields surface honest zeros + reasons
"""
from __future__ import annotations

import pytest

from src.business_case.thermo_oracle import (
    ThermoOracle,
    _category_yield_entry,
    load_feedstock_yields,
)


# ── Catalog ───────────────────────────────────────────────────────────────


def test_feedstock_yields_catalog_loads():
    cat = load_feedstock_yields()
    assert cat, "config/feedstock_yields.yaml is missing or empty"
    assert "feedstock_yields" in cat
    yields = cat["feedstock_yields"]
    for required in ("pome", "poultry", "food_waste", "municipal_organic",
                     "agro_industrial", "horeca_basin"):
        assert required in yields, f"{required} missing from catalog"
        entry = yields[required]
        # Sanity-check ranges of the yield coefficients.
        assert 0.10 <= entry["methane_yield_nm3_kg_os"] <= 0.60
        assert 0.0 < entry["dry_matter_pct"] <= 1.0
        assert 0.0 < entry["organic_solids_pct"] <= 1.0
        assert entry.get("source"), f"{required} lacks a citation"


def test_subtype_lookup_for_agro_industrial():
    """When a sub_type is given, the specialised row is returned;
    otherwise the category default applies."""
    slaughter = _category_yield_entry("agro_industrial", "slaughterhouse")
    default = _category_yield_entry("agro_industrial", None)
    assert slaughter is not None and default is not None
    # Slaughterhouse has higher methane yield + much higher N (it's the
    # most carbon-dense agro sub-type).
    assert slaughter["methane_yield_nm3_kg_os"] >= default["methane_yield_nm3_kg_os"]
    assert slaughter["n_kg_ton"] > default["n_kg_ton"]


def test_unknown_category_returns_none():
    assert _category_yield_entry("not_a_category", None) is None
    assert _category_yield_entry("", None) is None


# ── ThermoOracle.predict_for_registry ─────────────────────────────────────


def _minimal_oracle() -> ThermoOracle:
    """Build a ThermoOracle with the minimum registry the constructor
    needs — we only test the new registry-aggregate path which uses the
    catalog, not the legacy POME/poultry mapping."""
    return ThermoOracle(thermo_registry={
        "canonical_catalog": [{
            "feedstock_slug": "stub",
            "methane_yield_nm3_kg_os": 0.3,
            "dry_matter_pct": 0.2,
            "organic_solids_pct": 0.85,
        }],
        "client_feedstock_mapping": {},
    })


def _candidate(t_per_month: float, category: str, *,
               tier: str = "scaled_estimate", subtype: str | None = None) -> dict:
    audit = {}
    if subtype:
        audit = {"inputs": {"subtype": subtype}}
    return {
        "estimated_waste_tons_monthly": t_per_month,
        "optimizer_category": category,
        "tonnage_source": tier,
        "specialist_audit": audit,
    }


def test_aggregate_across_six_categories():
    oracle = _minimal_oracle()
    candidates = [
        _candidate(1000, "pome"),
        _candidate(500, "poultry"),
        _candidate(800, "food_waste"),
        _candidate(600, "municipal_organic"),
        _candidate(400, "agro_industrial"),
        _candidate(200, "horeca_basin"),
    ]
    out = oracle.predict_for_registry(candidates)
    assert out["registry_total_tons_per_year"] == sum(c["estimated_waste_tons_monthly"] for c in candidates) * 12
    assert out["predicted_biomethane_nm3_y"] > 0
    # Every category we passed should appear in the breakdown
    assert set(out["per_category"].keys()) == {
        "pome", "poultry", "food_waste", "municipal_organic",
        "agro_industrial", "horeca_basin",
    }
    # Coverage should be 100% since every candidate has a catalog row
    assert out["yield_coverage_share"] == 1.0


def test_aggregate_uses_subtype_for_agro_industrial():
    """Sub-type lookup must produce DIFFERENT biomethane than the
    category default. Rubber-effluent (very dilute, lower yield) is a
    safe contrast: its DM × OS × methane-yield-per-kg-OS product is
    materially lower than the agro_industrial median."""
    oracle = _minimal_oracle()
    rubber_cands = [_candidate(1000, "agro_industrial", subtype="rubber")]
    generic_cands = [_candidate(1000, "agro_industrial")]
    rubber_out = oracle.predict_for_registry(rubber_cands)
    generic_out = oracle.predict_for_registry(generic_cands)
    # Rubber wet yield: 0.22 * 0.08 * 0.75 * 1000 = 13.2 Nm³/t
    # Generic agro:     0.35 * 0.22 * 0.85 * 1000 = 65.5 Nm³/t
    # Rubber must produce strictly less biomethane than the generic median.
    assert (
        rubber_out["predicted_biomethane_nm3_y"]
        < generic_out["predicted_biomethane_nm3_y"]
    )
    # And both must be > 0 (sanity).
    assert rubber_out["predicted_biomethane_nm3_y"] > 0
    assert generic_out["predicted_biomethane_nm3_y"] > 0


def test_aggregate_handles_unknown_category():
    """Tonnage from a category with no yield row contributes 0 to the
    biomethane total but still appears in registry_total_tons and gets
    a 'missing' marker."""
    oracle = _minimal_oracle()
    out = oracle.predict_for_registry([
        _candidate(500, "food_waste"),       # catalog hit
        _candidate(500, "made_up_category"),  # no catalog
    ])
    assert out["registry_total_tons_per_year"] == 12_000
    # Only the food_waste half contributes biomethane
    assert out["predicted_biomethane_nm3_y"] > 0
    # Coverage = 50% (half the tonnage was matched)
    assert out["yield_coverage_share"] == pytest.approx(0.5, abs=1e-3)
    # The unknown category surfaces with a 'missing' source flag
    assert "made_up_category" in out["per_category"]
    assert out["per_category"]["made_up_category"]["yield_source"] == "missing"


def test_aggregate_empty_registry_returns_zero():
    oracle = _minimal_oracle()
    out = oracle.predict_for_registry([])
    assert out["predicted_biomethane_nm3_y"] == 0.0
    assert "no candidates" in out["methodology"].lower()


def test_aggregate_skips_zero_tonnage_candidates():
    oracle = _minimal_oracle()
    out = oracle.predict_for_registry([
        _candidate(0, "food_waste"),
        _candidate(100, "food_waste"),
    ])
    # Only the 100-t/mo candidate counts
    assert out["registry_total_tons_per_year"] == 1200


def test_aggregate_tracks_per_tier_breakdown():
    """The per_tier block lets the report show 'biomethane comes
    X% from Tier-1 evidence' alongside the aggregate figure."""
    oracle = _minimal_oracle()
    out = oracle.predict_for_registry([
        _candidate(1000, "food_waste", tier="web_evidence_cited"),
        _candidate(2000, "food_waste", tier="scaled_estimate"),
    ])
    assert "web_evidence_cited" in out["per_tier"]
    assert "scaled_estimate" in out["per_tier"]
    # Tier breakdown should sum to the total
    assert sum(out["per_tier"].values()) == out["registry_total_tons_per_year"]


# ── Sanity: order-of-magnitude check against literature ──────────────────


def test_biomethane_order_of_magnitude_is_plausible():
    """A 1 000 t/year food-waste candidate should produce
    ~100 000-150 000 Nm³ biomethane/year — peer-reviewed range. The
    catalog values are deliberately conservative; this test guards
    against the literature floor."""
    oracle = _minimal_oracle()
    out = oracle.predict_for_registry([
        _candidate(t_per_month=1000.0 / 12.0, category="food_waste"),
    ])
    # Expected: 1000 t/year * yield_per_t (~0.46 * 0.30 * 0.92 * 1000 ≈ 127)
    # = ~127 000 Nm³/y
    assert 50_000 < out["predicted_biomethane_nm3_y"] < 200_000


def test_aggregate_dimensionally_consistent_with_envelope():
    """The yield per tonne should be 50-150 Nm³/t for food waste — the
    PO flagged 0.2 Nm³/t in the original report. This sanity-check
    guards against regressing to that broken ratio."""
    oracle = _minimal_oracle()
    out = oracle.predict_for_registry([_candidate(t_per_month=100.0, category="food_waste")])
    yield_per_t = (
        out["predicted_biomethane_nm3_y"] / out["registry_total_tons_per_year"]
    )
    assert 50 < yield_per_t < 200, (
        f"food_waste yield {yield_per_t:.1f} Nm³/t out of "
        "peer-reviewed range (50-200). Regression to the 0.2 Nm³/t bug?"
    )
