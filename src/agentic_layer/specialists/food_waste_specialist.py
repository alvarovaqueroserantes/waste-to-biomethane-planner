"""Industrial food-waste collector tonnage estimator.

P8 — upgraded to ``IntelligentSpecialistAgent``:

  1. KG-prior lookup (cross-run continuity)
  2. Web evidence Tier-1 (explicit volume regex)
  3. Registry enricher fan-out (AgencyH-style CSV, plug-in)
  4. LLM reasoning brief (Haiku → gpt-4.1-mini fallback)
  5. Deterministic factor floor (legacy collector / catchment paths)

Every step adds a row to the verdict's ``provenance_trail``; the LLM
brief replaces the candidate's reasoning so the audit log never reads
"Validated deterministic data sourced from official client inventory"
again on a food-waste row.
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


class FoodWasteSpecialist(IntelligentSpecialistAgent):
    optimizer_category = "food_waste"

    # ── Step 4 · LLM reasoning prompt ──────────────────────────────────

    def _llm_reasoning_prompt(self) -> str:
        return (
            "**FOOD-WASTE COLLECTOR / GENERATOR.** The candidate is "
            "either a commercial food-waste collector (truck fleet doing "
            "kerbside / commercial route pick-ups) OR a high-density "
            "food-waste generator (food court, central kitchen, school "
            "canteen network, hawker centre, large hotel cluster).\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  TRUCK-FLEET PROXY ANCHORS (for collectors)\n"
            "═══════════════════════════════════════════════════════════\n"
            "When fleet size is visible in evidence, use this ladder:\n"
            "  • 1-3 trucks  (2 t capacity, 2 trips/day, 26 working days)  →  ~104-312 t/month\n"
            "  • 4-10 trucks (2 t capacity, 2 trips/day, 26 working days)  →  ~416-1,040 t/month\n"
            "  • 11-30 trucks (3 t capacity, 2 trips/day, 26 working days) →  ~1,716-4,680 t/month\n"
            "  • > 30 trucks (scale linearly, confidence 0.55-0.70)\n"
            "If fleet size is NOT visible, ALWAYS state your truck count assumption explicitly.\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  AgencyH LICENSING TIER DEFINITIONS (CountryA)\n"
            "═══════════════════════════════════════════════════════════\n"
            "  • Tier-1 (national concession, e.g. Alam Flora, SWM Environment): >50 trucks, "
            ">5,000 t/month capacity. Use evidence tier `public_registry_lookup` if registry mentioned.\n"
            "  • Tier-2 (state-level licensed contractor): 10-50 trucks, 500-5,000 t/month.\n"
            "  • Tier-3 (small private contractor / sub-contractor): <10 trucks, <500 t/month.\n"
            "For other countries: apply analogous tier definitions based on visible scale cues.\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  INSTITUTIONAL GENERATOR PROXIES\n"
            "═══════════════════════════════════════════════════════════\n"
            "  • Hospital (>500 beds): ~25-40 t food waste/month\n"
            "  • University campus (>10,000 students): ~15-30 t/month\n"
            "  • School with canteen (<2,000 students): ~3-6 t/month\n"
            "  • Prison facility (>1,000 inmates): ~20-35 t/month\n"
            "  • Shopping mall food court (>20 stalls): ~30-80 t/month\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  AD INHIBITOR FLAG\n"
            "═══════════════════════════════════════════════════════════\n"
            "  • Food scraps from fish processing or pickle/condiment factories: HIGH salt content "
            "(NaCl > 5 g/kg) — flag salinity risk and recommend dilution or de-salting.\n"
            "  • Food scraps from bakeries or confectionery: HIGH fat content → potential FOG overload "
            "(OLR > 4 kg VS/m³/day risk). Flag HRT extension requirement.\n\n"
            "REASONING CHECKLIST — work through each before quoting a "
            "number:\n"
            "  • Generator vs. collector? Different proxies apply (truck "
            "fleet count × kg/truck/day vs. catchment population × "
            "per-capita kg/day × capture share).\n"
            "  • Are catchment fundamentals visible in evidence "
            "(population, district demographics, restaurant density)?\n"
            "  • Is the AgencyH / municipal-licensing tier visible? Apply "
            "the AgencyH tier table above — do not guess.\n"
            "  • Seasonality: Ramadan/Hari Raya / Chinese New Year / "
            "monsoon affect monthly throughput materially.\n\n"
            "PROVENANCE RULES:\n"
            "  • Tier `web_evidence_cited` requires a verbatim t/day or "
            "t/month claim with a URL.\n"
            "  • Tier `scaled_estimate` is acceptable when only the "
            "catchment proxy applies — say so explicitly.\n"
            "  • Hard upper bound: 4,000 t/month for any single "
            "collector or single basin (constitutional clamp)."
        )

    # ── Step 5 · deterministic factor floor (legacy logic) ─────────────

    def _deterministic_estimate(self, candidate: dict[str, Any]) -> TonnageVerdict:
        factors = self._factor_block()
        op_proxy = self._operator_proxy_block()
        if not factors or not op_proxy:
            return TonnageVerdict(
                estimated_t_per_month=None,
                tier=TonnageTier.NO_INFO_EXTRACTED,
                confidence=0.20,
                citation=None,
                method_detail="Food-waste corpus missing factors / proxy block",
                inputs={},
                factor_block=factors,
            )

        # Path A — collector with truck fleet (name contains "collector",
        # "kutipan", "trucks", "fleet").
        name = str(candidate.get("company_name") or "").lower()
        is_collector = any(
            tok in name for tok in ("collector", "pungut", "kutipan", "transport", "fleet")
        )
        if is_collector:
            trucks = float(op_proxy.get("default_truck_count", 4))
            kg_per_truck_day = float(op_proxy.get("default_kg_per_truck_per_day", 4000))
            monthly_t = (trucks * kg_per_truck_day * 26.0) / 1000.0
            clamped, warnings = self._constitutional_clamp(monthly_t)
            return TonnageVerdict(
                estimated_t_per_month=clamped,
                tier=TonnageTier.SCALED_ESTIMATE,
                confidence=float(factors.get("confidence_floor", 0.50)),
                citation=str(factors.get("source", "")),
                method_detail=(
                    f"collector fleet proxy: {trucks:.0f} trucks × "
                    f"{kg_per_truck_day:.0f} kg/truck/day × 26 d/mo"
                ),
                inputs={
                    "trucks": trucks,
                    "kg_per_truck_per_day": kg_per_truck_day,
                    "path": "collector_fleet",
                },
                factor_block=factors,
                warnings=tuple(warnings),
            )

        # Path B — catchment population × per-capita × capture share
        catchment = float(op_proxy.get("default_catchment_population", 80_000))
        per_capita_kg_day = float(factors.get("food_waste_kg_per_capita_per_day", 0.4))
        capture_share = float(factors.get("industrial_collector_capture_share", 0.35))
        monthly_t = (catchment * per_capita_kg_day * 30.0 * capture_share) / 1000.0
        clamped, warnings = self._constitutional_clamp(monthly_t)
        return TonnageVerdict(
            estimated_t_per_month=clamped,
            tier=TonnageTier.SCALED_ESTIMATE,
            confidence=float(factors.get("confidence_floor", 0.50)),
            citation=str(factors.get("source", "")),
            method_detail=(
                f"catchment proxy: {catchment:,.0f} pop × "
                f"{per_capita_kg_day:.2f} kg/cap/day × 30 d × "
                f"{capture_share:.0%} capture share"
            ),
            inputs={
                "catchment_population": catchment,
                "food_waste_kg_per_capita_per_day": per_capita_kg_day,
                "industrial_collector_capture_share": capture_share,
                "path": "catchment_population",
            },
            factor_block=factors,
            warnings=tuple(warnings),
        )
