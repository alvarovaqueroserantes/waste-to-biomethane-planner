"""
Monte Carlo risk engines for WTB financial validation.

This module exposes two layers:
- `StochasticRiskEngine`: lightweight vectorized hot-loop evaluator used inside ALNS.
- `MonteCarloSensitivityEngine`: run-level post-optimization stress test that writes
  `sensitivity_pareto.json` for the final business case.
"""
from __future__ import annotations

import json
import os
from typing import Any

import numpy as np

from src.config.logger import get_logger
from src.config.runtime import RunContext, build_legacy_run_context
from src.config.settings import read_json_file

logger = get_logger("MonteCarloEngine")


def volatilities_from_confidence(avg_confidence: float) -> dict[str, float]:
    """Map average SiteScout candidate confidence to Monte Carlo volatility params.

    Implements Conformal Prediction scaling: high evidence quality → tight bands,
    low evidence quality (lack of web data) → wide bands that expand P10/P90 spread
    and make the Risk Agent's causal chains more credible.

    Confidence bands:
      ≥ 0.80  — web-verified sources  → tight volatility
      0.50–0.80 — partial evidence    → baseline (existing defaults)
      ≤ 0.39  — no web evidence       → exploded volatility (0-shot hallucination risk)
    """
    c = float(max(0.0, min(1.0, avg_confidence)))

    tight = {"capex_variance": 0.10, "revenue_variance": 0.10, "opex_variance": 0.08,
             "biomass_variance": 0.05, "carbon_variance": 0.20}
    medium = {"capex_variance": 0.15, "revenue_variance": 0.18, "opex_variance": 0.12,
              "biomass_variance": 0.10, "carbon_variance": 0.30}
    wide = {"capex_variance": 0.30, "revenue_variance": 0.35, "opex_variance": 0.25,
            "biomass_variance": 0.40, "carbon_variance": 0.45}

    if c >= 0.80:
        return dict(tight)
    if c <= 0.39:
        return dict(wide)
    if c >= 0.50:
        t = (c - 0.50) / 0.30
        return {k: round(medium[k] + t * (tight[k] - medium[k]), 4) for k in medium}
    t = (c - 0.39) / 0.11
    return {k: round(wide[k] + t * (medium[k] - wide[k]), 4) for k in medium}


class StochasticRiskEngine:
    """Vectorized stochastic evaluator for the ALNS hot-loop objective scoring."""

    # Baseline volatilities used when no confidence information is available
    _BASELINE_VOLATILITIES = {
        "capex": 0.20,
        "energy": 0.15,
        "biomass": 0.10,
        "carbon": 0.30,
    }

    def __init__(
        self,
        samples: int = 200,
        risk_aversion_alpha: float = 1.2,
        seed: int = 42,
        confidence: float | None = None,
    ):
        self.samples = max(8, int(samples))
        self.alpha = float(risk_aversion_alpha)
        self.seed = int(seed)
        if confidence is not None:
            scaled = volatilities_from_confidence(float(confidence))
            self.volatilities = {
                "capex": scaled["capex_variance"],
                "energy": scaled["revenue_variance"],
                "biomass": scaled["biomass_variance"],
                "carbon": scaled["carbon_variance"],
            }
        else:
            self.volatilities = dict(self._BASELINE_VOLATILITIES)
        rng = np.random.default_rng(self.seed)
        self.noise_capex = np.clip(rng.normal(1.0, self.volatilities["capex"], self.samples), 0.25, 3.0).astype(
            np.float32
        )
        self.noise_energy = np.clip(rng.normal(1.0, self.volatilities["energy"], self.samples), 0.25, 3.0).astype(
            np.float32
        )
        self.noise_biomass = np.clip(rng.normal(1.0, self.volatilities["biomass"], self.samples), 0.10, 2.0).astype(
            np.float32
        )
        self.noise_co2 = np.clip(rng.normal(1.0, self.volatilities["carbon"], self.samples), 0.10, 3.0).astype(
            np.float32
        )

    def evaluate_rar(self, metrics: dict[str, Any]) -> tuple[float, dict[str, Any]]:
        """Return carbon-aware risk-adjusted score plus summary statistics."""
        npv_capex = float(metrics.get("npv_capex", 0.0) or 0.0)
        npv_revenue = float(metrics.get("npv_revenue", 0.0) or 0.0)
        npv_opex = float(metrics.get("npv_opex", 0.0) or 0.0)
        npv_heat_savings = float(metrics.get("npv_heat_savings", 0.0) or 0.0)
        npv_gateway_bonus = float(metrics.get("npv_gateway_bonus", 0.0) or 0.0)
        npv_carbon_credits_tons = float(metrics.get("npv_carbon_credits_tons", 0.0) or 0.0)
        npv_carbon_revenue_eur = metrics.get("npv_carbon_revenue_eur")
        co2_price_eur_ton = float(metrics.get("co2_price_eur_ton", 0.0) or 0.0)
        applied_tax = float(metrics.get("applied_tax", 0.24) or 0.24)
        w_roi = float(metrics.get("w_roi", 0.7) or 0.7)
        w_opex = float(metrics.get("w_opex", 0.3) or 0.3)

        capex_v = np.maximum(npv_capex * self.noise_capex, 1e-6)
        revenue_v = np.maximum(npv_revenue * self.noise_energy * self.noise_biomass, 0.0)
        opex_v = np.maximum(npv_opex * self.noise_biomass, 0.0)
        heat_sav_v = np.maximum(npv_heat_savings * self.noise_energy, 0.0)
        gateway_bonus_v = np.maximum(npv_gateway_bonus * self.noise_biomass, 0.0)
        if npv_carbon_revenue_eur is not None:
            carbon_revenue_v = float(npv_carbon_revenue_eur) * self.noise_co2
        else:
            carbon_revenue_v = (npv_carbon_credits_tons * co2_price_eur_ton) * self.noise_co2

        net_profit_v = revenue_v - opex_v + heat_sav_v + gateway_bonus_v + carbon_revenue_v
        roi_v = (net_profit_v / capex_v) * 100.0
        post_tax_profit_v = np.where(net_profit_v > 0.0, net_profit_v * (1.0 - applied_tax), net_profit_v)
        post_tax_roi_v = (post_tax_profit_v / capex_v) * 100.0
        composite_v = (w_roi * post_tax_roi_v) + (w_opex * roi_v)

        mu_score = float(np.mean(composite_v))
        sigma_score = float(np.std(composite_v))
        rar_score = float(mu_score - (self.alpha * sigma_score))

        stats = {
            "terminal_biomass_tons": float(metrics.get("terminal_biomass", 0.0) or 0.0),
            "terminal_c_n_mix_ratio": float(metrics.get("terminal_mix_ratio", 0.0) or 0.0),
            "npv_projected_capex_eur": float(np.mean(capex_v)),
            "npv_projected_opex_eur": float(np.mean(opex_v)),
            "npv_projected_revenue_eur": float(np.mean(revenue_v)),
            "npv_carbon_revenue_eur": float(np.mean(carbon_revenue_v)),
            "net_carbon_credits_tons": float(npv_carbon_credits_tons),
            "npv_net_profit_eur": float(np.mean(net_profit_v)),
            "npv_roi_pct": float(np.mean(roi_v)),
            "npv_post_tax_profit_eur": float(np.mean(post_tax_profit_v)),
            "npv_post_tax_roi_pct": float(np.mean(post_tax_roi_v)),
            "stochastic_metrics": {
                "post_tax_roi_P10": float(np.percentile(post_tax_roi_v, 10)),
                "post_tax_roi_P50": float(np.percentile(post_tax_roi_v, 50)),
                "post_tax_roi_P90": float(np.percentile(post_tax_roi_v, 90)),
                "capex_P10_optimistic": float(np.percentile(capex_v, 10)),
                "capex_P90_pessimistic": float(np.percentile(capex_v, 90)),
                "carbon_revenue_P10": float(np.percentile(carbon_revenue_v, 10)),
                "carbon_revenue_P90": float(np.percentile(carbon_revenue_v, 90)),
                "rar_score": rar_score,
                "risk_alpha": float(self.alpha),
                "roi_volatility_sigma": sigma_score,
                "simulations_run": int(self.samples),
            },
        }
        return rar_score, stats


class MonteCarloSensitivityEngine:
    """Run-level sensitivity engine writing P10/P50/P90 risk frontier artefacts."""

    # Default volatilities (confidence-neutral baseline)
    _DEFAULT_VOLATILITY = {
        "capex_variance": 0.15,
        "revenue_variance": 0.18,
        "opex_variance": 0.12,
        "biomass_variance": 0.10,
        "carbon_variance": 0.30,
    }

    @staticmethod
    def volatilities_from_confidence(avg_confidence: float) -> dict[str, float]:
        """Delegates to the module-level volatilities_from_confidence() function."""
        return volatilities_from_confidence(avg_confidence)

    def __init__(self, run_context: RunContext | None = None, simulations: int = 10000):
        self.run_context = run_context or build_legacy_run_context()
        self.simulations = max(16, int(simulations))
        self.master_plan_path = self.run_context.processed_dir / "site_selection_master_plan.json"
        self.output_path = self.run_context.processed_dir / "sensitivity_pareto.json"
        self.volatility = dict(self._DEFAULT_VOLATILITY)

    @staticmethod
    def _extract_baseline(master_plan: dict[str, Any]) -> dict[str, float]:
        projection = dict(master_plan.get("financial_projection", {}))
        pricing_context = dict(master_plan.get("business_case_context", {}).get("pricing_context", {}))
        return {
            "total_biomass_tons": float(projection.get("total_biomass_tons", 0.0) or 0.0),
            "projected_capex_eur": float(projection.get("projected_capex_eur", 0.0) or 0.0),
            "projected_opex_eur": float(projection.get("projected_opex_eur", 0.0) or 0.0),
            "projected_revenue_eur": float(projection.get("projected_revenue_eur", 0.0) or 0.0),
            "net_profit_eur": float(projection.get("net_profit_eur", 0.0) or 0.0),
            "post_tax_profit_eur": float(projection.get("post_tax_profit_eur", projection.get("net_profit_eur", 0.0)) or 0.0),
            "roi_pct": float(projection.get("roi_pct", 0.0) or 0.0),
            "post_tax_roi_pct": float(projection.get("post_tax_roi_pct", projection.get("roi_pct", 0.0)) or 0.0),
            "applied_tax_rate": float(projection.get("applied_tax_rate", 0.24) or 0.24),
            "net_carbon_credits_tons": float(projection.get("net_carbon_credits_tons", 0.0) or 0.0),
            "co2_price_eur_ton": float(pricing_context.get("co2_price_eur_ton", 85.0) or 85.0),
            "npv_carbon_revenue_eur": float(
                projection.get(
                    "npv_carbon_revenue_eur",
                    float(projection.get("net_carbon_credits_tons", 0.0) or 0.0) * float(pricing_context.get("co2_price_eur_ton", 85.0) or 85.0),
                )
                or 0.0
            ),
        }

    def _calibrate_volatility_from_registry(self) -> None:
        """Auto-read average candidate confidence from maps_candidate_registry.json.

        If the registry exists in the run's agentic directory, compute the mean
        confidence_score across all candidates and scale volatilities accordingly.
        Falls back to existing defaults silently if the file is absent.
        """
        try:
            registry_path = self.run_context.run_dir / "04_agentic" / "maps_candidate_registry.json"
            if not registry_path.exists():
                return
            registry = read_json_file(registry_path, default={})
            candidates = list(registry.get("candidates", []))
            scores = [
                float(c.get("confidence_score", 0.0))
                for c in candidates
                if isinstance(c, dict) and float(c.get("confidence_score", 0.0)) > 0.0
            ]
            if not scores:
                return
            avg_confidence = sum(scores) / len(scores)
            self.volatility = volatilities_from_confidence(avg_confidence)
            logger.info(
                "Monte Carlo: confidence-scaled volatilities | avg_confidence=%.3f | "
                "biomass_variance=%.3f | capex_variance=%.3f | carbon_variance=%.3f",
                avg_confidence,
                self.volatility["biomass_variance"],
                self.volatility["capex_variance"],
                self.volatility["carbon_variance"],
            )
        except Exception as exc:
            logger.warning("Monte Carlo: confidence calibration failed (non-fatal): %s", exc)

    def execute(self) -> dict[str, Any]:
        logger.info("Igniting Monte Carlo sensitivity engine with %s simulations...", self.simulations)
        if not self.master_plan_path.exists():
            raise FileNotFoundError(f"Master plan not found at {self.master_plan_path}.")

        # Auto-calibrate volatilities from SiteScout confidence scores if available
        self._calibrate_volatility_from_registry()

        master_plan = read_json_file(self.master_plan_path, default={})
        baseline = self._extract_baseline(master_plan)
        rng = np.random.default_rng(42)

        biomass = np.maximum(
            baseline["total_biomass_tons"] * np.clip(rng.normal(1.0, self.volatility["biomass_variance"], self.simulations), 0.10, 2.0),
            0.0,
        )
        capex = np.maximum(
            baseline["projected_capex_eur"] * np.clip(rng.normal(1.0, self.volatility["capex_variance"], self.simulations), 0.25, 3.0),
            1e-6,
        )
        revenue = np.maximum(
            baseline["projected_revenue_eur"] * np.clip(rng.normal(1.0, self.volatility["revenue_variance"], self.simulations), 0.25, 3.0),
            0.0,
        )
        opex = np.maximum(
            baseline["projected_opex_eur"] * np.clip(rng.normal(1.0, self.volatility["opex_variance"], self.simulations), 0.25, 3.0),
            0.0,
        )
        carbon = baseline["npv_carbon_revenue_eur"] * np.clip(
            rng.normal(1.0, self.volatility["carbon_variance"], self.simulations),
            0.10,
            3.0,
        )

        net_profit = revenue - opex + carbon
        post_tax_profit = np.where(net_profit > 0.0, net_profit * (1.0 - baseline["applied_tax_rate"]), net_profit)
        post_tax_roi = (post_tax_profit / capex) * 100.0

        pareto_front = {
            "metadata": {
                "simulations_run": int(self.simulations),
                "execution_mode": "sequential" if os.name == "nt" else "vectorized",
                "volatility_assumptions": dict(self.volatility),
            },
            "post_tax_roi_pct": {
                "P10_pessimistic": float(np.percentile(post_tax_roi, 10)),
                "P50_expected": float(np.percentile(post_tax_roi, 50)),
                "P90_optimistic": float(np.percentile(post_tax_roi, 90)),
                "standard_deviation": float(np.std(post_tax_roi)),
            },
            "projected_capex_eur": {
                "P10_optimistic": float(np.percentile(capex, 10)),
                "P50_expected": float(np.percentile(capex, 50)),
                "P90_pessimistic": float(np.percentile(capex, 90)),
            },
            "post_tax_profit_eur": {
                "P10_pessimistic": float(np.percentile(post_tax_profit, 10)),
                "P50_expected": float(np.percentile(post_tax_profit, 50)),
                "P90_optimistic": float(np.percentile(post_tax_profit, 90)),
            },
            "carbon_revenue_eur": {
                "P10_pessimistic": float(np.percentile(carbon, 10)),
                "P50_expected": float(np.percentile(carbon, 50)),
                "P90_optimistic": float(np.percentile(carbon, 90)),
            },
            "total_captured_biomass_tons": {
                "P10_pessimistic": float(np.percentile(biomass, 10)),
                "P50_expected": float(np.percentile(biomass, 50)),
                "P90_optimistic": float(np.percentile(biomass, 90)),
            },
        }

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_path, "w", encoding="utf-8") as file_obj:
            json.dump(pareto_front, file_obj, indent=4)
        logger.info("Sensitivity frontier written to %s", self.output_path)
        return pareto_front
