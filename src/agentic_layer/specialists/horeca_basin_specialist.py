"""HORECA-basin specialist — multi-input venue + basin aggregator.

The legacy W10 ``horeca_basin_builder.build_basin_candidate`` produced
density-model estimates for aggregated basins. P8 wraps that path inside
an ``IntelligentSpecialistAgent`` so every venue (hotel, hawker centre,
restaurant cluster) also gets an LLM brief that explains the venue mix
+ catchment + capture share.

When invoked on a pre-aggregated basin row from W10 the legacy
density-model verdict is preserved verbatim (W10 is the source of
truth for those rows); when invoked on an ad-hoc HORECA candidate
surfaced by Brave / BrightData, the full intelligent pipeline runs.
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


class HorecaBasinSpecialist(IntelligentSpecialistAgent):
    optimizer_category = "horeca_basin"

    def estimate_tonnage(
        self,
        candidate: dict[str, Any],
        *,
        evidence_items: list[dict[str, Any]] | None = None,
        llm_verdict: dict[str, Any] | None = None,
    ) -> TonnageVerdict:
        # Special path — pre-aggregated basin row from W10. We honour W10
        # verbatim (it already ran the density model end-to-end) and skip
        # the intelligent pipeline.
        if candidate.get("source_type") == "aggregated_basin":
            pre = candidate.get("estimated_waste_tons_monthly")
            if isinstance(pre, (int, float)) and pre > 0:
                reasoning = (
                    f"**W10 pre-aggregated basin.** The candidate is an "
                    f"aggregated HORECA basin emitted by the W10 builder, "
                    f"which already ran the full density model "
                    f"({candidate.get('restaurant_count', '?')} restaurants, "
                    f"{candidate.get('hotel_count', '?')} hotels, "
                    f"{candidate.get('household_count', '?')} households). "
                    f"The pre-aggregated estimate of "
                    f"**{float(pre):,.0f} t/month** is preserved verbatim — "
                    f"re-running the density model here would duplicate "
                    f"work and risk drift."
                )
                return TonnageVerdict(
                    estimated_t_per_month=float(pre),
                    tier=TonnageTier.DENSITY_MODEL,
                    confidence=float(candidate.get("confidence_score") or 0.55),
                    citation=str(candidate.get("collection_cost_profile") or "")
                    + " (horeca_basin_builder W10)",
                    method_detail="pre-aggregated basin row — pass-through",
                    inputs={
                        "restaurant_count": candidate.get("restaurant_count"),
                        "hotel_count": candidate.get("hotel_count"),
                        "household_count": candidate.get("household_count"),
                    },
                    factor_block=self._factor_block(),
                    reasoning=reasoning,
                )
        # All other shapes go through the full intelligent pipeline.
        return super().estimate_tonnage(
            candidate,
            evidence_items=evidence_items,
            llm_verdict=llm_verdict,
        )

    # ── Step 4 · LLM reasoning prompt ──────────────────────────────────

    def _llm_reasoning_prompt(self) -> str:
        return (
            "**HORECA BASIN (HOTEL + RESTAURANT + CAFE + INSTITUTIONAL "
            "KITCHEN BASIN).** The candidate is either a single venue "
            "(hotel, hawker centre, mall food court, central kitchen) or "
            "a basin aggregate the discovery layer surfaced.\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  WASTE COMPOSITION & AD SUITABILITY\n"
            "═══════════════════════════════════════════════════════════\n"
            "HoReCa waste is typically: ~50% food scraps (BMP 300-450 Nm³/t VS, C:N 14-18) + "
            "~40% FOG — Fats, Oils, Grease (BMP 550-650 Nm³/t VS, C:N 25-30, excellent AD co-substrate) + "
            "~10% packaging/solids (non-digestible, must be removed).\n"
            "FOG from grease traps is HIGHLY valuable for AD — it is the highest BMP substrate in the HoReCa mix. "
            "Co-digestion of FOG with food scraps improves methane yield by 20-35%. "
            "Pre-treatment: grease trap pumping, screening, and homogenisation required.\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  GREASE TRAP PROXY (superior to room-count for FOG)\n"
            "═══════════════════════════════════════════════════════════\n"
            "If the listing mentions grease trap size or pumping frequency, USE IT:\n"
            "  • Pumping frequency weekly → medium generator (~60-120 t FOG/month)\n"
            "  • Grease trap >5,000 L capacity → large generator (>200 t FOG/month)\n"
            "  • 'Approved Grease Trap Pumper' licensing → systematic commercial collection\n"
            "Prefer this proxy over generic room-count estimates when available.\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  REASONING CHECKLIST\n"
            "═══════════════════════════════════════════════════════════\n"
            "  • Identify the venue mix: how many restaurants, hotel "
            "rooms, households does this basin cover?\n"
            "  • Per-venue daily kg estimates — restaurants ≈ 25 kg/day, "
            "hotel rooms ≈ 1.2 kg/day per occupied room, households ≈ "
            "0.4 kg/day. Apply each.\n"
            "  • CAPTURE SHARE (evidence-gated, do NOT use 30-50% flat):\n"
            "    - If listing mentions food waste sorting, ISO 14001 certification, or AgencyH Tier-1 status → use 50%\n"
            "    - If tourist-facing hotel district (beach resort, CBD) → use 45% (higher disposal discipline)\n"
            "    - Default SE Asia urban: 30%\n"
            "    - Rural or peri-urban: 20%\n"
            "  • TOURIST vs. LOCAL DISTINCTION:\n"
            "    - Tourist-facing hotel district: throughput volatility ±40% (peak/off-peak)\n"
            "    - Local residential/industrial basin: throughput volatility ±20%\n"
            "    - Apply peak-season multiplier when calculating max monthly throughput.\n"
            "  • Seasonality: tourist seasons + Ramadan + CNY swing "
            "monthly throughput ±25%.\n\n"
            "PROVENANCE RULES:\n"
            "  • Use `density_model` tier when you derive the number "
            "from venue counts × per-venue rates.\n"
            "  • Use `scaled_estimate` when you only have catchment "
            "population (downgrade confidence).\n"
            "  • Hard upper bound: 2,000 t/month per basin "
            "(constitutional clamp)."
        )

    # ── Step 5 · deterministic floor — legacy density-model logic ──────

    def _deterministic_estimate(self, candidate: dict[str, Any]) -> TonnageVerdict:
        corp = self._load_corpus_block()
        coef = corp.get("density_coefficients", {})
        op_proxy = corp.get("default_operator_proxy", {})
        factors = corp.get("tonnage_factors", {})
        if not coef or not op_proxy:
            return TonnageVerdict(
                estimated_t_per_month=None,
                tier=TonnageTier.NO_INFO_EXTRACTED,
                confidence=0.20,
                citation=None,
                method_detail="HORECA corpus missing density coefficients / proxy",
                inputs={},
                factor_block=factors,
            )
        restaurants = float(op_proxy.get("default_restaurants_per_basin", 80))
        hotel_rooms = float(op_proxy.get("default_hotel_rooms_per_basin", 400))
        households = float(op_proxy.get("default_household_count_per_basin", 4_000))
        daily_kg = (
            restaurants * float(coef.get("restaurant_kg_per_day", 25))
            + hotel_rooms * float(coef.get("hotel_kg_per_room_per_day", 1.2))
            + households * float(coef.get("household_kg_per_day", 0.4))
        )
        monthly_t = (daily_kg * 30.0) / 1000.0
        clamped, warnings = self._constitutional_clamp(monthly_t)
        return TonnageVerdict(
            estimated_t_per_month=clamped,
            tier=TonnageTier.DENSITY_MODEL,
            confidence=float(factors.get("confidence_floor", 0.55)),
            citation=str(factors.get("source", "")),
            method_detail=(
                f"density model: {restaurants:.0f} restaurants × kg/day + "
                f"{hotel_rooms:.0f} hotel rooms × kg/day + "
                f"{households:.0f} households × kg/day"
            ),
            inputs={
                "restaurant_count": restaurants,
                "hotel_rooms": hotel_rooms,
                "household_count": households,
                "coefficients": coef,
            },
            factor_block=factors,
            warnings=tuple(warnings),
        )
