"""GenericFeedstockSpecialist — the runtime body of a *generated* expert (A3).

A specialist in this codebase is mostly data: the base-class machinery plus a
discovery-keyword YAML carrying ``tonnage_factors`` + ``constitutional_bound``.
So a dynamically-created expert needs **no new Python** — the
:class:`~src.agentic_layer.specialists.dynamic_factory.ExpertFactory` writes a
generated corpus pack, and this one generic class estimates tonnage for any such
category by reading that pack.

Estimation ladder (same provenance tiers as the hand-written specialists):
  1. **Tier-1 web evidence** — an explicit "40 t/day" in the candidate's
     evidence items (the specialists' shared scanner).
  2. **Scaled estimate** — the generated ``tonnage_factors.scaled_estimate_t_per_month``
     (a representative figure the factory drafted for a typical facility of this
     type), constitutionally clamped.
  3. **No info** — nothing to go on.
"""

from __future__ import annotations

from typing import Any

from src.agentic_layer.specialists._base import (
    SpecialistAgent,
    TonnageTier,
    TonnageVerdict,
    scan_evidence_for_explicit_volume,
)


class GenericFeedstockSpecialist(SpecialistAgent):
    """A config-driven specialist bound to a generated feedstock category."""

    def __init__(self, category: str) -> None:
        self.optimizer_category = category.strip().lower()

    def estimate_tonnage(
        self,
        candidate: dict[str, Any],
        *,
        evidence_items: list[dict[str, Any]] | None = None,
        llm_verdict: dict[str, Any] | None = None,
    ) -> TonnageVerdict:
        factors = self._factor_block()

        # Tier-1 — explicit volume cited in evidence.
        t_per_month, citation = scan_evidence_for_explicit_volume(evidence_items)
        if t_per_month is not None:
            clamped, warnings = self._constitutional_clamp(t_per_month)
            return TonnageVerdict(
                estimated_t_per_month=clamped,
                tier=TonnageTier.WEB_EVIDENCE_CITED,
                confidence=0.85,
                citation=citation,
                method_detail=f"generated expert '{self.optimizer_category}': cited web evidence",
                inputs={"raw_t_per_month": t_per_month},
                factor_block=factors,
                warnings=tuple(warnings),
                reasoning=(
                    f"Generated {self.optimizer_category} expert read an explicit "
                    f"tonnage from web evidence and clamped it to the category band."
                ),
            )

        # Scaled estimate — the factory's representative figure for this type.
        scaled = factors.get("scaled_estimate_t_per_month") if factors else None
        if scaled is not None:
            try:
                value = float(scaled)
            except (TypeError, ValueError):
                value = None
            if value is not None:
                clamped, warnings = self._constitutional_clamp(value)
                return TonnageVerdict(
                    estimated_t_per_month=clamped,
                    tier=TonnageTier.SCALED_ESTIMATE,
                    confidence=float(factors.get("confidence_floor", 0.4)),
                    citation=str(factors.get("source", "")) or None,
                    method_detail=(
                        f"generated expert '{self.optimizer_category}' scaled estimate: "
                        f"{value:g} t/month (representative facility)"
                    ),
                    inputs={"scaled_estimate_t_per_month": value},
                    factor_block=factors,
                    warnings=tuple(warnings),
                    reasoning=(
                        f"No explicit volume found; applied the generated "
                        f"{self.optimizer_category} expert's representative scale."
                    ),
                )

        return TonnageVerdict(
            estimated_t_per_month=None,
            tier=TonnageTier.NO_INFO_EXTRACTED,
            confidence=0.2,
            citation=None,
            method_detail=f"generated expert '{self.optimizer_category}': no evidence or factors",
            factor_block=factors or {},
        )
