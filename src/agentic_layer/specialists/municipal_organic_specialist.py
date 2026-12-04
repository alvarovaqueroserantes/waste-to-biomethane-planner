"""Municipal organic waste specialist (AgencyH / Alam Flora style operators).

P8 — upgraded to ``IntelligentSpecialistAgent`` so every verdict carries
LLM-generated reasoning + KG-prior provenance trail.
"""
from __future__ import annotations

from typing import Any

from src.agentic_layer.specialists._base import (
    TonnageTier,
    TonnageVerdict,
)
from src.agentic_layer.specialists._intelligent_base import (
    IntelligentSpecialistAgent,
)


class MunicipalOrganicSpecialist(IntelligentSpecialistAgent):
    optimizer_category = "municipal_organic"

    # ── Step 4 · LLM reasoning prompt ──────────────────────────────────

    def _llm_reasoning_prompt(self) -> str:
        return (
            "**MUNICIPAL ORGANIC (MRF / TRANSFER STATION / DISTRICT "
            "CONCESSION).** The candidate is a publicly-licensed waste "
            "concessionaire or a MRF (materials recovery facility) / "
            "transfer station handling the MSW organic fraction.\n\n"
            "REASONING CHECKLIST:\n"
            "  • Concession scope: which districts / mukim / wards does "
            "this operator serve? Find the catchment population.\n"
            "  • MSW per-capita rate for the country (CountryA ≈ 1.2 "
            "kg/cap/day; CountryC ≈ 1.5; CountryD ≈ 0.7).\n"
            "  • Organic share of MSW (typical 40-55 % in SE Asia, "
            "30-40 % in Europe).\n"
            "  • Diversion rate to anaerobic treatment vs landfill — "
            "this is the SINGLE biggest source of variance.\n"
            "  • Is this an aggregator (transfer station) or a "
            "treatment facility (MRF with composter / digester)?\n\n"
            "PROVENANCE RULES:\n"
            "  • Tier `public_registry_lookup` requires a AgencyH / "
            "Alam Flora / municipal concession-list match.\n"
            "  • Use the factor block when only population proxies "
            "are visible.\n"
            "  • Hard upper bound: 8 000 t/month for any single "
            "treatment facility (constitutional clamp)."
        )

    # ── Step 5 · deterministic factor floor ────────────────────────────

    def _deterministic_estimate(self, candidate: dict[str, Any]) -> TonnageVerdict:
        factors = self._factor_block()
        op_proxy = self._operator_proxy_block()
        if not factors or not op_proxy:
            return TonnageVerdict(
                estimated_t_per_month=None,
                tier=TonnageTier.NO_INFO_EXTRACTED,
                confidence=0.20,
                citation=None,
                method_detail="Municipal corpus missing factors / proxy block",
                inputs={},
                factor_block=factors,
            )

        pop = float(op_proxy.get("default_catchment_population", 200_000))
        msw_kg_day = float(factors.get("msw_kg_per_capita_per_day", 1.2))
        organic_share = float(factors.get("organic_fraction_of_msw", 0.45))
        diversion = float(factors.get("diversion_share", 0.15))
        monthly_t = (pop * msw_kg_day * 30.0 * organic_share * diversion) / 1000.0
        clamped, warnings = self._constitutional_clamp(monthly_t)
        return TonnageVerdict(
            estimated_t_per_month=clamped,
            tier=TonnageTier.SCALED_ESTIMATE,
            confidence=float(factors.get("confidence_floor", 0.45)),
            citation=str(factors.get("source", "")),
            method_detail=(
                f"district concession proxy: {pop:,.0f} pop × "
                f"{msw_kg_day:.2f} kg MSW/cap/day × 30 d × "
                f"{organic_share:.0%} organic × {diversion:.0%} diverted"
            ),
            inputs={
                "catchment_population": pop,
                "msw_kg_per_capita_per_day": msw_kg_day,
                "organic_fraction_of_msw": organic_share,
                "diversion_share": diversion,
            },
            factor_block=factors,
            warnings=tuple(warnings),
        )
