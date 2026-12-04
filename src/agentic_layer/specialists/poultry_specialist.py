"""Poultry specialist — broiler / layer manure tonnage estimator.

Tier resolution mirrors the POME shape:
1. Explicit volume in evidence.
2. Public-registry lookup (DVS — stubbed for now).
3. Scaled estimate using default bird-count proxy × per-bird factor.

Routing: looks at candidate name tokens to decide broiler vs layer mix.
"""
from __future__ import annotations

from typing import Any

from src.agentic_layer.specialists._base import (
    SpecialistAgent,
    TonnageTier,
    TonnageVerdict,
)


def _layer_share_from_name(name: str | None) -> float | None:
    """Return 1.0 for layer-only farms, 0.0 for broiler-only, else None."""
    if not name:
        return None
    lower = str(name).lower()
    if any(tok in lower for tok in ("layer", "egg", "telur")):
        return 1.0
    if any(tok in lower for tok in ("broiler", "meat", "daging")):
        return 0.0
    return None


class PoultrySpecialist(SpecialistAgent):
    optimizer_category = "poultry"

    def estimate_tonnage(
        self,
        candidate: dict[str, Any],
        *,
        evidence_items: list[dict[str, Any]] | None = None,
        llm_verdict: dict[str, Any] | None = None,
    ) -> TonnageVerdict:
        # ── Tier 1 ────────────────────────────────────────────────────
        explicit, citation = self._scan_evidence_for_explicit_volume(evidence_items)
        if explicit is not None:
            clamped, warnings = self._constitutional_clamp(explicit)
            return TonnageVerdict(
                estimated_t_per_month=clamped,
                tier=TonnageTier.WEB_EVIDENCE_CITED,
                confidence=0.85,
                citation=citation,
                method_detail="regex match for 't/day' or 't/month' in evidence snippet",
                inputs={"raw_extracted_value": explicit, "raw_units": "t/month"},
                factor_block={},
                warnings=tuple(warnings),
            )

        # ── Tier 3 — scaled estimate (DVS factor × proxy bird count) ──
        factors = self._factor_block()
        op_proxy = self._operator_proxy_block()
        if not factors or not op_proxy:
            return TonnageVerdict(
                estimated_t_per_month=None,
                tier=TonnageTier.NO_INFO_EXTRACTED,
                confidence=0.20,
                citation=None,
                method_detail="Poultry corpus missing tonnage_factors / default_operator_proxy",
                inputs={},
                factor_block=factors,
            )
        broiler_kg = float(factors.get("broiler_kg_litter_per_bird_per_year", 30))
        layer_kg = float(factors.get("layer_kg_manure_per_bird_per_year", 50))
        layer_share_name = _layer_share_from_name(
            candidate.get("company_name") or candidate.get("name")
        )
        layer_share = (
            layer_share_name if layer_share_name is not None
            else float(op_proxy.get("default_layer_share", 0.30))
        )
        bird_count = float(op_proxy.get("default_bird_count", 50_000))

        blended_kg_per_bird_per_year = (
            layer_share * layer_kg + (1.0 - layer_share) * broiler_kg
        )
        monthly_t = (bird_count * blended_kg_per_bird_per_year) / (12.0 * 1000.0)
        clamped, warnings = self._constitutional_clamp(monthly_t)
        return TonnageVerdict(
            estimated_t_per_month=clamped,
            tier=TonnageTier.SCALED_ESTIMATE,
            confidence=float(factors.get("confidence_floor", 0.45)),
            citation=str(factors.get("source", "")),
            method_detail=(
                f"{int(bird_count):,} birds × "
                f"{blended_kg_per_bird_per_year:.1f} kg/yr / 12 months / 1000 (kg→t); "
                f"layer share = {layer_share:.0%}"
            ),
            inputs={
                "bird_count": bird_count,
                "layer_share": layer_share,
                "broiler_kg_per_bird_per_year": broiler_kg,
                "layer_kg_per_bird_per_year": layer_kg,
                "layer_share_source": "name_token_match" if layer_share_name is not None else "default",
            },
            factor_block=factors,
            warnings=tuple(warnings),
        )
