"""Agro-industrial specialist — heterogeneous (rubber, rice, starch, sugar,
brewery, dairy, slaughterhouse, fish, tofu). Routes by name-token match;
falls back to a generic medium-facility estimate when sub-type is unclear.

P8 — upgraded to ``IntelligentSpecialistAgent``. The sub-type routing now
sits beneath an LLM reasoning step so a "DESA SELATAN BEEF LTD" row
gets a McKinsey-style brief explaining why the slaughterhouse proxy
applies (vs. the legacy "brewery default" silent fallback)."""
from __future__ import annotations

from typing import Any

from src.agentic_layer.specialists._base import (
    TonnageTier,
    TonnageVerdict,
)
from src.agentic_layer.specialists._intelligent_base import (
    IntelligentSpecialistAgent,
)

# Sub-type detection — first token match wins.
_SUBTYPE_TOKENS: list[tuple[str, tuple[str, ...]]] = [
    ("rubber",        ("rubber", "latex", "getah")),
    ("starch",        ("starch", "cassava", "tapioca", "ubi kayu")),
    ("brewery",       ("brewery", "brew", "bir")),
    ("dairy",         ("dairy", "milk", "tenusu", "susu")),
    ("slaughterhouse",("slaughter", "abattoir", "rumah sembelih", "meat processing")),
    ("rice",          ("rice mill", "padi", "beras")),
    ("sugar",         ("sugar mill", "gula", "molasses")),
    ("fish",          ("fish processing", "ikan", "seafood")),
    ("tofu",          ("tofu", "tauhu")),
]


def _detect_subtype(name: str | None) -> str | None:
    if not name:
        return None
    lower = str(name).lower()
    for subtype, tokens in _SUBTYPE_TOKENS:
        if any(t in lower for t in tokens):
            return subtype
    return None


class AgroIndustrialSpecialist(IntelligentSpecialistAgent):
    optimizer_category = "agro_industrial"

    # ── Step 4 · LLM reasoning prompt ──────────────────────────────────

    def _llm_reasoning_prompt(self) -> str:
        return (
            "**AGRO-INDUSTRIAL (9 SUB-TYPES).** The candidate is a "
            "wet-processing agro-industrial facility. Sub-type matters "
            "massively because each has a unique waste-per-input "
            "factor and a unique constitutional ceiling. Identify the "
            "sub-type FIRST, then quote a factor.\n\n"
            "SUB-TYPE RECOGNITION (use evidence + name + matched_target_id):\n"
            "  • starch / cassava: 'starch', 'cassava', 'tapioca'\n"
            "  • brewery: 'brewery', 'brew', 'beer'\n"
            "  • dairy: 'dairy', 'milk', 'tenusu', 'susu'\n"
            "  • slaughterhouse / abattoir: 'slaughter', 'abattoir', "
            "'rumah sembelih', 'meat processing', 'beef', 'pork'\n"
            "  • rice mill: 'rice mill', 'padi', 'beras'\n"
            "  • sugar mill: 'sugar', 'gula', 'molasses'\n"
            "  • fish processing: 'fish', 'ikan', 'seafood'\n"
            "  • tofu: 'tofu', 'tauhu'\n"
            "  • rubber: 'rubber', 'latex', 'getah'\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  CORPUS MEDIAN TONNAGES (for calibration)\n"
            "═══════════════════════════════════════════════════════════\n"
            "Sub-type            | Median waste (t/m) | Ceiling (t/m)\n"
            "--------------------|--------------------|--------------\n"
            "brewery             |  600               |  5,000\n"
            "rubber effluent     | 1,200              | 10,000\n"
            "cassava/starch      |  800               |  8,000\n"
            "dairy effluent      |  400               |  3,000\n"
            "slaughterhouse      |  900               |  7,000\n"
            "rice mill (husk)    |  500               |  4,000\n"
            "sugar mill          | 2,000              | 15,000\n"
            "fish processing     |  300               |  2,500\n"
            "tofu effluent       |  150               |  1,200\n"
            "(unknown → brewery as median: 600 t/m, confidence 0.30)\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  CROSS-COUNTRY CALIBRATION NOTES\n"
            "═══════════════════════════════════════════════════════════\n"
            "  • CountryA (MY) / CountryD (ID): large-scale rubber and cassava plants, "
            "typical effluent 0.5-1.5 t waste per t input. High-moisture effluent, POME-like.\n"
            "  • Nigeria (NG) / Ghana (GH): cassava starch plants average 40-80 t/day input. "
            "Effluent CN⁻ from fresh peel is a critical AD inhibitor — flag pre-treatment need.\n"
            "  • Brazil (BR) / Argentina (AR): slaughterhouses are large-scale (>500 heads/day). "
            "Paunch manure + blood are high BMP (280 Nm³/t VS) but require NH₃ dilution.\n"
            "  • CountryE (TH): sugar mills dominate; bagasse is solid, molasses is liquid AD substrate.\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  AD INHIBITOR & TREATABILITY GUIDE PER SUB-TYPE\n"
            "═══════════════════════════════════════════════════════════\n"
            "  • dairy: Seasonal antibiotics residue inhibits methanogenesis. Flag if near winter/dry season.\n"
            "  • fish processing: High-salinity brine effluent (>15 g NaCl/L) severely inhibits AD. "
            "Freshwater dilution or halophilic inoculum required.\n"
            "  • cassava/starch: Fresh peel contains CN⁻ (cyanide) — 2-4 day detox or lime pre-treatment needed.\n"
            "  • slaughterhouse: Blood has C:N ≈ 3 (extreme nitrogen); must co-digest with high-C substrate.\n"
            "  • rubber effluent: Ammonia-tolerant stream, pH buffering often needed due to fatty acid build-up.\n"
            "  • tofu: High suspended solids (BOD 5,000+ mg/L); excellent BMP but needs screening pre-treatment.\n\n"
            "═══════════════════════════════════════════════════════════\n"
            "  WORKED EXAMPLE — Slaughterhouse\n"
            "═══════════════════════════════════════════════════════════\n"
            "  Evidence: '250 cattle/day' from web evidence.\n"
            "  Step 1: Sub-type = slaughterhouse (token: 'cattle').\n"
            "  Step 2: Factor = 0.12 t paunch+blood per head slaughtered.\n"
            "  Step 3: 250 heads/day × 0.12 t/head × 30 days = 900 t/month.\n"
            "  Step 4: AD suitability — BMP 200-280 Nm³/t VS | C:N 3-5 | requires blood:carbon co-digest.\n"
            "  Step 5: 900 t/m < ceiling 7,000 t/m → no clamp. Tier: web_evidence_cited, confidence 0.85.\n\n"
            "REASONING CHECKLIST:\n"
            "  • Quote the sub-type identification with the token(s) you "
            "matched against — if you can't identify, say so and pick "
            "the median sub-type (brewery, 600 t/m).\n"
            "  • Apply the corresponding waste-per-input factor from the "
            "corpus; show the multiplication.\n"
            "  • If a livestock-headcount or animal-throughput proxy is "
            "available (dairy cows, slaughter animals/month), use it.\n"
            "  • Cite the operator's own filings when visible.\n"
            "  • Flag any AD inhibitor risk and pre-treatment requirement.\n\n"
            "PROVENANCE RULES:\n"
            "  • Sub-type identified from evidence + name → "
            "`scaled_estimate`, confidence 0.5-0.7.\n"
            "  • Sub-type unknown → fall back to brewery median (600 t/m), "
            "confidence 0.3, explicit warning.\n"
            "  • Constitutional bound varies by sub-type — slaughterhouse "
            "ceiling is much higher than tofu."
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
                method_detail="Agro-industrial corpus missing factors / proxy block",
                inputs={},
                factor_block=factors,
            )

        subtype = _detect_subtype(candidate.get("company_name") or candidate.get("name"))
        if subtype is None:
            # Use the median sub-type (brewery) as a defensible default
            subtype = "brewery"
            subtype_source = "median_default_brewery"
        else:
            subtype_source = "name_token_match"

        monthly_t, method, used_inputs = self._compute_for_subtype(subtype, factors, op_proxy)
        if monthly_t is None:
            return TonnageVerdict(
                estimated_t_per_month=None,
                tier=TonnageTier.NO_INFO_EXTRACTED,
                confidence=0.20,
                citation=None,
                method_detail=f"unknown sub-type {subtype!r}",
                inputs={"subtype": subtype, "subtype_source": subtype_source},
                factor_block=factors,
            )
        clamped, warnings = self._constitutional_clamp(monthly_t)
        used_inputs["subtype"] = subtype
        used_inputs["subtype_source"] = subtype_source
        return TonnageVerdict(
            estimated_t_per_month=clamped,
            tier=TonnageTier.SCALED_ESTIMATE,
            confidence=float(factors.get("confidence_floor", 0.40)),
            citation=str(factors.get("source", "")),
            method_detail=method,
            inputs=used_inputs,
            factor_block=factors,
            warnings=tuple(warnings),
        )

    @staticmethod
    def _compute_for_subtype(
        subtype: str, factors: dict[str, Any], op_proxy: dict[str, Any],
    ) -> tuple[float | None, str, dict[str, Any]]:
        if subtype == "starch":
            input_t = float(op_proxy.get("starch_t_cassava_per_month", 2000))
            factor = float(factors.get("starch_t_waste_per_t_cassava", 0.6))
            return input_t * factor, f"{input_t:.0f} t cassava/mo × {factor:.2f}", {
                "input_t_per_month": input_t, "factor": factor,
            }
        if subtype == "brewery":
            input_t = float(op_proxy.get("brewery_t_grain_per_month", 1500))
            factor = float(factors.get("brewery_t_waste_per_t_grain", 0.4))
            return input_t * factor, f"{input_t:.0f} t grain/mo × {factor:.2f}", {
                "input_t_per_month": input_t, "factor": factor,
            }
        if subtype == "dairy":
            cows = float(op_proxy.get("dairy_cow_count", 600))
            kg = float(factors.get("dairy_kg_per_cow_per_day", 25))
            monthly_t = (cows * kg * 30.0) / 1000.0
            return monthly_t, f"{cows:.0f} cows × {kg:.0f} kg/cow/day × 30 d", {
                "cow_count": cows, "kg_per_cow_per_day": kg,
            }
        if subtype == "slaughterhouse":
            animals = float(op_proxy.get("slaughterhouse_animals_per_month", 8000))
            factor = float(factors.get("slaughterhouse_t_per_animal", 0.05))
            return animals * factor, f"{animals:.0f} animals/mo × {factor:.2f} t/animal", {
                "animals_per_month": animals, "factor": factor,
            }
        if subtype == "rubber":
            input_t = float(op_proxy.get("rubber_t_dry_per_month", 800))
            factor = float(factors.get("rubber_t_per_t_dry_rubber", 1.5))
            return input_t * factor, f"{input_t:.0f} t dry rubber/mo × {factor:.2f}", {
                "input_t_per_month": input_t, "factor": factor,
            }
        if subtype == "rice":
            input_t = float(op_proxy.get("rice_t_paddy_per_month", 3000))
            factor = float(factors.get("rice_mill_t_husk_per_t_paddy", 0.22))
            return input_t * factor, f"{input_t:.0f} t paddy/mo × {factor:.2f}", {
                "input_t_per_month": input_t, "factor": factor,
            }
        if subtype == "sugar":
            input_t = float(op_proxy.get("sugar_t_cane_per_month", 25000))
            factor = float(factors.get("sugar_t_bagasse_per_t_cane", 0.30))
            return input_t * factor, f"{input_t:.0f} t cane/mo × {factor:.2f}", {
                "input_t_per_month": input_t, "factor": factor,
            }
        if subtype == "fish":
            input_t = float(op_proxy.get("fish_t_input_per_month", 600))
            factor = float(factors.get("fish_processing_t_per_t_input", 0.30))
            return input_t * factor, f"{input_t:.0f} t fish input/mo × {factor:.2f}", {
                "input_t_per_month": input_t, "factor": factor,
            }
        if subtype == "tofu":
            input_t = float(op_proxy.get("tofu_t_soybean_per_month", 200))
            factor = float(factors.get("tofu_t_per_t_soybean", 5.0))
            return input_t * factor, f"{input_t:.0f} t soybean/mo × {factor:.2f}", {
                "input_t_per_month": input_t, "factor": factor,
            }
        return None, "unknown sub-type", {}
