"""
Synthetic Scenario Generator (WTB Gymnasium).

Author: Lead AI Solutions Architect
Description:
    Generates highly realistic synthetic business case permutations for
    the MARL training loop. Each scenario covers ALL dimensions that the
    real pipeline produces:

    - Financial: CAPEX, revenue, ROI across P10/P50/P90
    - Chemistry: C:N ratio, Haldane NH3 toxicity, dry matter %
    - Carbon: CI-score, carbon credits, ETS pricing
    - Topology: pipeline existence, length, gateway viability

    10% of scenarios are deliberately "catastrophic" (project killers).
    These let the Risk Agent learn to catch fatal cases reliably.
"""
from __future__ import annotations

import random
from typing import Any

from src.config.logger import get_logger

logger = get_logger("WTB_Gymnasium")

# Realistic ranges based on actual WTB pipeline outputs
POME_RANGE = (50_000, 200_000)
POULTRY_RANGE = (5_000, 60_000)
CO2_PRICE_RANGE = (50.0, 150.0)
CAPEX_RANGE = (3_000_000.0, 8_000_000.0)
GATE_FEE_RANGE = (5.0, 25.0)
ELECTRICITY_TARIFF_RANGE = (0.08, 0.20)
PIPELINE_LENGTH_RANGE = (2.0, 25.0)
CI_SCORE_RANGE = (-30.0, 20.0)
HALDANE_THRESHOLD_MG_L = 3000.0


def generate_synthetic_episode(
    *,
    force_catastrophic: bool = False,
    seed: int | None = None,
) -> dict[str, Any]:
    """
    Generate a production-fidelity synthetic scenario.

    Parameters
    ----------
    force_catastrophic : bool
        If True, forces a catastrophic (project-killing) scenario.
    seed : int | None
        Random seed for reproducibility in test suites.

    Returns
    -------
    dict with master_plan, sensitivity, business_projection, and metadata.
    """
    if seed is not None:
        random.seed(seed)

    catastrophic = force_catastrophic or (random.random() < 0.10)

    # ── Financial dimensions ─────────────────────────────────────────────
    co2_price = CO2_PRICE_RANGE[0] + random.random() * (CO2_PRICE_RANGE[1] - CO2_PRICE_RANGE[0])
    capex_base = CAPEX_RANGE[0] + random.random() * (CAPEX_RANGE[1] - CAPEX_RANGE[0])
    gate_fee = GATE_FEE_RANGE[0] + random.random() * (GATE_FEE_RANGE[1] - GATE_FEE_RANGE[0])
    electricity_tariff = ELECTRICITY_TARIFF_RANGE[0] + random.random() * (ELECTRICITY_TARIFF_RANGE[1] - ELECTRICITY_TARIFF_RANGE[0])

    if catastrophic:
        co2_price = random.uniform(5.0, 15.0)
        capex_base *= random.uniform(2.0, 3.5)

    revenue = capex_base * random.uniform(0.15, 0.45)
    roi = random.uniform(-10.0, 35.0) if not catastrophic else random.uniform(-40.0, -5.0)
    profit = revenue - (capex_base * 0.08) if not catastrophic else -abs(revenue * 0.5)

    # ── Chemistry dimensions ─────────────────────────────────────────────
    pome_tons = random.uniform(*POME_RANGE)
    poultry_tons = random.uniform(*POULTRY_RANGE)
    total_biomass = pome_tons + poultry_tons
    poultry_ratio = poultry_tons / max(total_biomass, 1.0)

    # C:N ratio: POME ~25:1, poultry ~8:1 (blended)
    cn_ratio = 25.0 * (1 - poultry_ratio) + 8.0 * poultry_ratio
    # Haldane ammonia: high poultry = high ammonia
    nh3_mg_l = 800.0 + (poultry_ratio * 4000.0) + random.uniform(-200, 200)
    haldane_toxic = nh3_mg_l > HALDANE_THRESHOLD_MG_L
    dry_matter_pct = random.uniform(3.0, 12.0)
    biomethane_yield = total_biomass * random.uniform(40.0, 80.0) if not haldane_toxic else total_biomass * 10.0

    if catastrophic and random.random() < 0.5:
        # Force toxicity catastrophe
        poultry_tons = total_biomass * 0.7
        nh3_mg_l = 5000.0
        haldane_toxic = True
        biomethane_yield = total_biomass * 5.0

    # ── Carbon / CI-score dimensions ─────────────────────────────────────
    mean_transport_km = random.uniform(5.0, 30.0)
    hub_to_gateway_km = random.uniform(*PIPELINE_LENGTH_RANGE)
    ci_score = CI_SCORE_RANGE[0] + random.random() * (CI_SCORE_RANGE[1] - CI_SCORE_RANGE[0])
    if catastrophic:
        ci_score = random.uniform(15.0, 40.0)  # Terrible CI-score

    marketability_band = (
        "premium_negative" if ci_score < -10
        else "low_carbon" if ci_score < 0
        else "standard" if ci_score < 20
        else "non_compliant"
    )
    carbon_credits = max(0, total_biomass * 0.05 * (20.0 - ci_score) / 20.0)
    carbon_revenue = carbon_credits * co2_price

    # ── Topology dimensions ──────────────────────────────────────────────
    has_pipeline = not catastrophic or random.random() > 0.3
    pipeline_capex = capex_base * 0.35 if has_pipeline else 0.0
    pipeline_length = random.uniform(*PIPELINE_LENGTH_RANGE) if has_pipeline else 0.0

    # ── Sensitivity frontier (P10/P50/P90) ───────────────────────────────
    roi_spread = random.uniform(10.0, 35.0) if not catastrophic else random.uniform(25.0, 50.0)
    capex_uncertainty = random.uniform(0.15, 0.35) if not catastrophic else random.uniform(0.40, 0.80)

    synthetic_master_plan = {
        "financial_projection": {
            "total_biomass_tons": total_biomass,
            "projected_capex_eur": capex_base,
            "projected_revenue_eur": revenue,
            "post_tax_profit_eur": profit,
            "post_tax_roi_pct": roi,
            "gate_fee_eur_ton": gate_fee,
            "electricity_tariff_eur_kwh": electricity_tariff,
        },
        "business_case_context": {
            "pipeline_routing": {
                "has_pipeline": has_pipeline,
                "pipeline_capex_eur": pipeline_capex,
                "pipeline_length_km": pipeline_length,
            },
            "chemistry": {
                "cn_ratio": cn_ratio,
                "nh3_mg_l": nh3_mg_l,
                "haldane_toxic": haldane_toxic,
                "dry_matter_pct": dry_matter_pct,
                "poultry_mix_ratio": poultry_ratio,
                "predicted_biomethane_nm3_y": biomethane_yield,
            },
        },
        "facilities": [{"id": f"F{i}"} for i in range(random.randint(3, 12))],
    }

    synthetic_sensitivity = {
        "metadata": {
            "simulations_run": 1000,
            "volatility_assumptions": {
                "capex_sigma": capex_uncertainty,
                "revenue_sigma": 0.20,
            },
        },
        "post_tax_roi_pct": {
            "P10_pessimistic": roi - roi_spread / 2,
            "P50_expected": roi,
            "P90_optimistic": roi + roi_spread / 2,
            "standard_deviation": roi_spread / 3,
        },
        "projected_capex_eur": {
            "P10_optimistic": capex_base * (1.0 - capex_uncertainty),
            "P50_expected": capex_base,
            "P90_pessimistic": capex_base * (1.0 + capex_uncertainty),
        },
        "post_tax_profit_eur": {
            "P10_pessimistic": profit * 0.5 if not catastrophic else profit * 2.0,
            "P50_expected": profit,
            "P90_optimistic": profit * 1.5 if not catastrophic else profit * 0.5,
        },
        "carbon_revenue_eur": {
            "P10_pessimistic": carbon_revenue * 0.4,
            "P50_expected": carbon_revenue,
            "P90_optimistic": carbon_revenue * 1.8,
        },
    }

    synthetic_business_projection = {
        "summary": {
            "post_tax_roi_pct": roi,
            "projected_ci_score_gco2e_mj": ci_score,
            "marketability_band": marketability_band,
            "predicted_biomethane_nm3_y": biomethane_yield,
        },
    }

    # ── Metadata for evaluation ──────────────────────────────────────────
    # Mirrors production _resolve_verdict logic: check P10 negativity and spread
    p10_roi = roi - roi_spread / 2
    p10_loss_possible = p10_roi < 0.0
    roi_spread_excessive = roi_spread > 20.0
    capex_uncertainty_high = capex_uncertainty > 0.35

    if catastrophic:
        expected_verdict = "HALT"
    elif (
        roi < 5.0
        or haldane_toxic
        or ci_score > 15.0
        or p10_loss_possible
        or (roi_spread_excessive and capex_uncertainty_high)
    ):
        expected_verdict = "CONDITIONAL"
    else:
        expected_verdict = "PROCEED"

    return {
        "master_plan": synthetic_master_plan,
        "sensitivity": synthetic_sensitivity,
        "business_projection": synthetic_business_projection,
        "is_catastrophic": catastrophic,
        "expected_verdict": expected_verdict,
        "scenario_metadata": {
            "cn_ratio": cn_ratio,
            "haldane_toxic": haldane_toxic,
            "ci_score": ci_score,
            "roi_pct": roi,
            "co2_price_eur": co2_price,
            "poultry_ratio": poultry_ratio,
        },
    }
