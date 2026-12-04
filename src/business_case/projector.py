"""Run-level business-case projection builder."""
from __future__ import annotations

import json
from statistics import mean
from typing import Any

from src.business_case.assumptions import load_business_case_assumptions
from src.business_case.ci_score import project_ci_score
from src.business_case.registry_builder import BusinessContextRegistryBuilder, ThermoFeedstockRegistryBuilder
from src.business_case.thermo_oracle import ThermoOracle
from src.config.logger import get_logger
from src.config.runtime import RunContext, build_legacy_run_context
from src.config.settings import read_json_file

logger = get_logger("BusinessCaseProjector")


class BusinessCaseProjector:
    """Compose run-level business, thermo and CI projections after ALNS convergence."""

    def __init__(self, run_context: RunContext | None = None):
        self.run_context = run_context or build_legacy_run_context()
        self.master_plan_path = self.run_context.processed_dir / "site_selection_master_plan.json"
        self.business_registry_path = self.run_context.interim_dir / "business_context_registry.json"
        self.thermo_registry_path = self.run_context.interim_dir / "thermo_feedstock_registry.json"
        self.sensitivity_path = self.run_context.processed_dir / "sensitivity_pareto.json"
        self.output_path = self.run_context.processed_dir / "business_case_projection.json"

    def _load_or_build_registries(self) -> tuple[dict[str, Any], dict[str, Any]]:
        if self.business_registry_path.exists():
            business_registry = read_json_file(self.business_registry_path, default={})
        else:
            business_registry = BusinessContextRegistryBuilder(self.run_context).execute()
        if self.thermo_registry_path.exists():
            thermo_registry = read_json_file(self.thermo_registry_path, default={})
        else:
            thermo_registry = ThermoFeedstockRegistryBuilder(self.run_context).execute()
        return business_registry, thermo_registry

    @staticmethod
    def _facility_capture(facility: dict[str, Any]) -> tuple[float, float]:
        thermo_context = facility.get("thermo_context", {})
        return (
            float(thermo_context.get("captured_pome_tons", 0.0) or 0.0),
            float(thermo_context.get("captured_poultry_tons", 0.0) or 0.0),
        )

    def _predict_registry_aggregate(self, oracle: ThermoOracle) -> dict[str, Any]:
        """P9.A4 — Compute the aggregate biomethane projection against
        the full approved-candidate registry.

        Prefers the post-enrichment registry when present so the figure
        reflects the latest specialist verdicts (post-P8 reprocessing).
        Falls back to the staged registry, then to an empty result with
        a clear ``reason``.
        """
        registry_candidates = [
            self.run_context.run_dir / "exports" / "approved_candidate_registry_enriched.json",
            self.run_context.run_dir / "04_agentic" / "approved_candidate_registry.specialists.json",
            self.run_context.run_dir / "04_agentic" / "approved_candidate_registry.json",
        ]
        registry_path = next((p for p in registry_candidates if p.is_file()), None)
        if registry_path is None:
            return ThermoOracle._empty_aggregate_result(reason="no approved-candidate registry on disk")
        try:
            payload = read_json_file(registry_path, default={})
        except Exception:  # noqa: BLE001
            return ThermoOracle._empty_aggregate_result(reason=f"registry parse failed: {registry_path}")
        candidates = (payload or {}).get("candidates") or []
        result = oracle.predict_for_registry(candidates)
        # Stamp the source so the report can render it.
        result["registry_source"] = str(
            registry_path.relative_to(self.run_context.run_dir.parents[3])
            if registry_path.is_relative_to(self.run_context.run_dir.parents[3])
            else registry_path
        )
        return result

    def execute(self) -> dict[str, Any]:
        master_plan = read_json_file(self.master_plan_path, default={})
        if not master_plan:
            raise FileNotFoundError(f"Master plan not found at {self.master_plan_path}.")

        business_registry, thermo_registry = self._load_or_build_registries()
        assumptions = load_business_case_assumptions()
        oracle = ThermoOracle(thermo_registry)

        facilities = list(master_plan.get("facilities", []))
        thermo_predictions = []
        for facility in facilities:
            pome_tons, poultry_tons = self._facility_capture(facility)
            prediction = oracle.predict_for_mix(pome_tons=pome_tons, poultry_tons=poultry_tons)
            thermo_payload = {
                "predicted_biomethane_nm3_y": prediction.predicted_biomethane_nm3_y,
                "predicted_methane_yield_nm3_ton": prediction.predicted_methane_yield_nm3_ton,
                "prediction_confidence_low": prediction.prediction_confidence_low,
                "prediction_confidence_high": prediction.prediction_confidence_high,
                "thermo_quality_score": prediction.thermo_quality_score,
                "blended_dry_matter_pct": prediction.blended_dry_matter_pct,
                "blended_organic_solids_pct": prediction.blended_organic_solids_pct,
                "blended_n_kg_ton": prediction.blended_n_kg_ton,
                "source_confidence": prediction.source_confidence,
                "captured_pome_tons": pome_tons,
                "captured_poultry_tons": poultry_tons,
            }
            facility["thermo_context"] = thermo_payload
            thermo_predictions.append(thermo_payload)

        total_predicted_biomethane = float(
            sum(item["predicted_biomethane_nm3_y"] for item in thermo_predictions)
        )
        mean_thermo_quality = float(
            mean(item["thermo_quality_score"] for item in thermo_predictions)
        ) if thermo_predictions else 0.0
        confidence_low = float(
            sum(item["prediction_confidence_low"] for item in thermo_predictions)
        )
        confidence_high = float(
            sum(item["prediction_confidence_high"] for item in thermo_predictions)
        )

        financial_projection = dict(master_plan.get("financial_projection", {}))
        hub = next((facility for facility in facilities if facility.get("is_tda_topological_anchor")), facilities[0] if facilities else {})
        heat_offset_pct = float(
            financial_projection.get("heat_offset_pct", 0.0)
            or financial_projection.get("waste_heat_offset_pct", 0.0)
            or 0.0
        )
        poultry_mix_ratio = float(financial_projection.get("c_n_mix_ratio", 0.0))
        ci_projection = project_ci_score(
            ci_defaults=dict(business_registry.get("ci_defaults", {})),
            assumptions=assumptions,
            total_biomass_tons=float(financial_projection.get("total_biomass_tons", 0.0)),
            mean_feedstock_transport_km=float(
                financial_projection.get(
                    "mean_feedstock_transport_km",
                    mean(
                        [
                            float(facility.get("distance_to_named_site_km", 0.0) or 0.0)
                            for facility in facilities
                        ]
                    )
                    if facilities
                    else 0.0,
                )
            ),
            hub_to_gateway_km=float(hub.get("distance_to_energy_gateway_km", 0.0) or 0.0),
            heat_offset_pct=heat_offset_pct,
            poultry_mix_ratio=poultry_mix_ratio,
        )

        business_case_summary = {
            "post_tax_roi_pct": float(financial_projection.get("post_tax_roi_pct", financial_projection.get("roi_pct", 0.0))),
            "post_tax_profit_eur": float(financial_projection.get("post_tax_profit_eur", financial_projection.get("net_profit_eur", 0.0))),
            "projected_ci_score_gco2e_mj": float(ci_projection["projected_ci_score_gco2e_mj"]),
            "electricity_price_eur_mwh": float(business_registry.get("pricing_context", {}).get("electricity_price_eur_mwh", 0.0)),
            "heat_offset_pct": float(heat_offset_pct),
            "hub_inside_sez": bool(hub.get("is_inside_sez", False)),
            "marketability_band": str(ci_projection["marketability_band"]),
            "predicted_biomethane_nm3_y": total_predicted_biomethane,
            "thermo_quality_score": mean_thermo_quality,
            "prediction_confidence_low_nm3_y": confidence_low,
            "prediction_confidence_high_nm3_y": confidence_high,
        }

        master_plan["business_case_summary"] = business_case_summary
        master_plan["ci_score_projection"] = ci_projection
        master_plan["thermo_projection"] = {
            "predicted_biomethane_nm3_y": total_predicted_biomethane,
            "thermo_quality_score": mean_thermo_quality,
            "prediction_confidence_low_nm3_y": confidence_low,
            "prediction_confidence_high_nm3_y": confidence_high,
            "facility_predictions": thermo_predictions,
        }
        with open(self.master_plan_path, "w", encoding="utf-8") as file_obj:
            json.dump(master_plan, file_obj, indent=4)

        # P9.A4 — Aggregate biomethane projection against the full
        # approved-candidate envelope (all 6 categories, not just POME +
        # poultry). The PO's audit flagged that the plant-level
        # biomethane figure and the aggregate envelope tonnage shared no
        # input basis (factor-100 inconsistency). This block consumes
        # the SAME candidate registry the DCF aggregates against.
        registry_aggregate_biomethane = self._predict_registry_aggregate(oracle)

        projection = {
            "summary": business_case_summary,
            "pricing_context": business_registry.get("pricing_context", {}),
            "tax_arbitrage_projection": master_plan.get("tax_arbitrage_projection", {}),
            "ci_score_projection": ci_projection,
            "carbon_certificate": {
                "projected_ci_score_gco2e_mj": float(ci_projection["projected_ci_score_gco2e_mj"]),
                "marketability_band": str(ci_projection["marketability_band"]),
                "premium_eligibility_hint": str(ci_projection["premium_eligibility_hint"]),
            },
            "thermo_projection": {
                "predicted_biomethane_nm3_y": total_predicted_biomethane,
                "thermo_quality_score": mean_thermo_quality,
                "prediction_confidence_low_nm3_y": confidence_low,
                "prediction_confidence_high_nm3_y": confidence_high,
                "facility_predictions": thermo_predictions,
                "assumption_model_version": thermo_registry.get("assumption_model_version"),
                # P9.A4 — full envelope figure beside the plant-level number.
                "registry_aggregate": registry_aggregate_biomethane,
            },
            "assumption_model_version": assumptions.get("assumption_model_version"),
        }
        if self.sensitivity_path.exists():
            projection["sensitivity_pareto"] = read_json_file(self.sensitivity_path, default={})

        # ── DCF Analysis (non-blocking) ───────────────────────────────────────
        # Computes IRR, NPV, payback, and 20-year cash flow series from the
        # ALNS master plan output. Failure here never blocks the pipeline.
        try:
            from src.business_case.dcf_calculator import DCFCalculator
            dcf_result = DCFCalculator(self.run_context).execute()
            projection["dcf_analysis"] = dcf_result
            # Promote key metrics into summary for fast frontend access
            if dcf_result.get("irr_pct") is not None:
                projection["summary"]["irr_pct"] = dcf_result["irr_pct"]
            if dcf_result.get("npv_eur") is not None:
                projection["summary"]["npv_eur"] = dcf_result["npv_eur"]
            if dcf_result.get("payback_years") is not None:
                projection["summary"]["payback_years"] = dcf_result["payback_years"]
        except Exception as exc:
            logger.warning("DCF analysis skipped (non-blocking): %s", exc)
            projection["dcf_analysis"] = None

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_path, "w", encoding="utf-8") as file_obj:
            json.dump(projection, file_obj, indent=2)
        logger.info("Business-case projection generated at %s.", self.output_path)
        return projection
