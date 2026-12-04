"""Deterministic CI-score calculator for the business-case run."""
from __future__ import annotations

from typing import Any


def _compute_ci_projection(
    *,
    ci_defaults: dict[str, Any],
    assumptions: dict[str, Any],
    total_biomass_tons: float,
    mean_feedstock_transport_km: float,
    hub_to_gateway_km: float,
    heat_offset_pct: float,
    poultry_mix_ratio: float,
) -> dict[str, Any]:
    default_feedstock_distance = float(ci_defaults.get("default_feedstock_transport_distance_km", 75.0))
    default_gateway_distance = float(ci_defaults.get("default_lng_transport_distance_km", 200.0))

    methane_slip_component = float(ci_defaults.get("relative_methane_emissions_gco2e_mj", 5.05))
    feedstock_transport_component = float(ci_defaults.get("relative_feedstock_transport_gco2e_mj", 2.48)) * (
        (mean_feedstock_transport_km or default_feedstock_distance) / max(default_feedstock_distance, 1e-6)
    )
    gateway_transport_component = float(ci_defaults.get("relative_lng_transport_gco2e_mj", 0.33)) * (
        (hub_to_gateway_km or default_gateway_distance) / max(default_gateway_distance, 1e-6)
    )
    electricity_component = float(ci_defaults.get("relative_electricity_gco2e_mj", 8.10))
    heating_component = float(ci_defaults.get("relative_heating_gco2e_mj", 2.38)) * max(0.0, 1.0 - heat_offset_pct)
    co2_capture_component = float(
        ci_defaults.get(
            "relative_co2_capture_gco2e_mj",
            assumptions.get("ci", {}).get("default_co2_capture_credit_gco2e_mj", -40.0),
        )
    )
    manure_credit_component = float(
        ci_defaults.get(
            "manure_credit_gco2e_mj",
            assumptions.get("ci", {}).get("default_manure_credit_gco2e_mj", -54.0),
        )
    ) * float(max(0.0, poultry_mix_ratio))

    projected_score = (
        methane_slip_component
        + feedstock_transport_component
        + gateway_transport_component
        + electricity_component
        + heating_component
        + co2_capture_component
        + manure_credit_component
    )

    thresholds = assumptions.get("ci", {}).get("marketability_thresholds", {})
    premium_threshold = float(thresholds.get("premium", -30.0))
    low_carbon_threshold = float(thresholds.get("low_carbon", 0.0))
    if projected_score <= premium_threshold:
        band = "premium_negative"
        hint = "Eligible for premium low-carbon biomethane positioning."
    elif projected_score <= low_carbon_threshold:
        band = "low_carbon"
        hint = "Commercially attractive low-carbon positioning."
    else:
        band = "baseline"
        hint = "Further logistics or thermal optimization needed for premium CI positioning."

    return {
        "projected_ci_score_gco2e_mj": float(projected_score),
        "marketability_band": band,
        "premium_eligibility_hint": hint,
        "thresholds": {
            "premium_gco2e_mj": premium_threshold,
            "low_carbon_gco2e_mj": low_carbon_threshold,
        },
        "breakdown": {
            "methane_slip_gco2e_mj": float(methane_slip_component),
            "feedstock_transport_gco2e_mj": float(feedstock_transport_component),
            "lng_cng_transport_gco2e_mj": float(gateway_transport_component),
            "electricity_gco2e_mj": float(electricity_component),
            "heating_gco2e_mj": float(heating_component),
            "co2_capture_credit_gco2e_mj": float(co2_capture_component),
            "manure_credit_gco2e_mj": float(manure_credit_component),
        },
        "inputs": {
            "total_biomass_tons": float(total_biomass_tons),
            "mean_feedstock_transport_km": float(mean_feedstock_transport_km),
            "hub_to_gateway_km": float(hub_to_gateway_km),
            "heat_offset_pct": float(heat_offset_pct),
            "poultry_mix_ratio": float(poultry_mix_ratio),
        },
    }


def project_ci_score(
    *,
    ci_defaults: dict[str, Any],
    assumptions: dict[str, Any],
    total_biomass_tons: float,
    mean_feedstock_transport_km: float,
    hub_to_gateway_km: float,
    heat_offset_pct: float,
    poultry_mix_ratio: float,
) -> dict[str, Any]:
    return _compute_ci_projection(
        ci_defaults=ci_defaults,
        assumptions=assumptions,
        total_biomass_tons=total_biomass_tons,
        mean_feedstock_transport_km=mean_feedstock_transport_km,
        hub_to_gateway_km=hub_to_gateway_km,
        heat_offset_pct=heat_offset_pct,
        poultry_mix_ratio=poultry_mix_ratio,
    )


def estimate_ci_economics(
    *,
    ci_defaults: dict[str, Any],
    assumptions: dict[str, Any],
    total_biomass_tons: float,
    mean_feedstock_transport_km: float,
    hub_to_gateway_km: float,
    heat_offset_pct: float,
    poultry_mix_ratio: float,
    physical_net_carbon_credits_tons: float,
    co2_price_eur_ton: float,
) -> dict[str, Any]:
    """
    Translate the deterministic CI model into an economic signal usable inside ALNS.

    The hot-loop keeps the physically grounded carbon-credit volume derived from transport
    emissions vs avoided methane, then scales its financial value by the projected CI-score.
    This aligns route selection with the same CI model used later in the canonical projector.
    """
    ci_projection = _compute_ci_projection(
        ci_defaults=ci_defaults,
        assumptions=assumptions,
        total_biomass_tons=total_biomass_tons,
        mean_feedstock_transport_km=mean_feedstock_transport_km,
        hub_to_gateway_km=hub_to_gateway_km,
        heat_offset_pct=heat_offset_pct,
        poultry_mix_ratio=poultry_mix_ratio,
    )

    projected_score = float(ci_projection["projected_ci_score_gco2e_mj"])
    premium_threshold = float(ci_projection["thresholds"]["premium_gco2e_mj"])
    scale_base = max(abs(premium_threshold), 1.0)

    # Negative CI increases the monetisable value of the physically computed carbon credits,
    # while a poor positive CI discounts it and can even turn it into a climate-tax drag.
    ci_market_multiplier = max(0.10, min(2.00, 1.0 + ((-projected_score) / scale_base) * 0.50))
    effective_carbon_credits_tons = float(physical_net_carbon_credits_tons) * ci_market_multiplier
    estimated_carbon_revenue_eur = effective_carbon_credits_tons * float(co2_price_eur_ton)

    return {
        **ci_projection,
        "physical_net_carbon_credits_tons": float(physical_net_carbon_credits_tons),
        "ci_market_multiplier": float(ci_market_multiplier),
        "effective_carbon_credits_tons": float(effective_carbon_credits_tons),
        "estimated_carbon_revenue_eur": float(estimated_carbon_revenue_eur),
        "co2_price_eur_ton": float(co2_price_eur_ton),
    }
