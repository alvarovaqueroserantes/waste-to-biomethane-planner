"""POME specialist — palm-oil mill effluent tonnage estimator.

Tier resolution:
1. Explicit volume in evidence snippets (regex scan).
2. Public registry lookup via BODYB enricher (FFB throughput from the
   BODYB Licensed Mills CSV → × BODYB POME-generation factor).
3. Scaled estimate using corpus-default operator proxy × BODYB factor.

Reference: BODYB Annual Report 2024 §3.2 — CountryA POME generation
factor of 0.65 m³/t FFB (≈ 0.65 t/t FFB at POME density ≈ 1.0).
"""
from __future__ import annotations

from typing import Any

from src.agentic_layer.specialists._base import (
    SpecialistAgent,
    TonnageTier,
    TonnageVerdict,
)


class PomeSpecialist(SpecialistAgent):
    optimizer_category = "pome"

    def estimate_tonnage(
        self,
        candidate: dict[str, Any],
        *,
        evidence_items: list[dict[str, Any]] | None = None,
        llm_verdict: dict[str, Any] | None = None,
    ) -> TonnageVerdict:
        # ── Tier 1 — explicit volume in evidence ──────────────────────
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

        # ── Tier 2 — public-registry lookup (H2.A multi-registry fan-out) ─
        # Calls BODYB + BODYA + BODYC + BODYD + AGENCYS in parallel and validates
        # cross-source agreement. Falls back to legacy single-BODYB lookup
        # when WTB_H2_REGISTRY_FANOUT is disabled.
        factors = self._factor_block()
        if not factors:
            return TonnageVerdict(
                estimated_t_per_month=None,
                tier=TonnageTier.NO_INFO_EXTRACTED,
                confidence=0.20,
                citation=None,
                method_detail="POME corpus missing tonnage_factors block",
                inputs={},
                factor_block={},
            )
        ffb_factor = float(factors.get("pome_t_per_t_ffb", 0.65))

        try:
            from src.agentic_layer.env_utils import configure_env_bool
            fanout_enabled = configure_env_bool("WTB_H2_REGISTRY_FANOUT", True)
        except Exception:
            fanout_enabled = True

        if fanout_enabled:
            try:
                from src.agentic_layer.specialists.enrichers.registry_fanout import (
                    get_registry_fanout,
                )
                fanout_verdict = get_registry_fanout().lookup(candidate)
            except Exception:
                fanout_verdict = None
            if fanout_verdict is not None and fanout_verdict.t_per_month is not None:
                clamped, clamp_warnings = self._constitutional_clamp(
                    float(fanout_verdict.t_per_month)
                )
                warnings = list(fanout_verdict.warnings) + clamp_warnings
                return TonnageVerdict(
                    estimated_t_per_month=clamped,
                    tier=TonnageTier.PUBLIC_REGISTRY_LOOKUP,
                    confidence=float(fanout_verdict.confidence),
                    citation=fanout_verdict.citation or str(factors.get("source", "")),
                    method_detail=(
                        f"H2.A registry fan-out ({fanout_verdict.agreement_count}-source "
                        f"agreement across {len(fanout_verdict.sources)} hits): "
                        f"median={fanout_verdict.median_t_per_month:.0f} t/month"
                    ),
                    inputs={
                        "agreement_count": fanout_verdict.agreement_count,
                        "sources": list(fanout_verdict.sources),
                        "median_t_per_month": fanout_verdict.median_t_per_month,
                        "disagreement": fanout_verdict.disagreement,
                        # S2 — Surface universal IDs into the audit so they
                        # flow downstream to `_kg_persist_candidate` and
                        # populate the new wikidata_qid / opencorporates_id /
                        # gleif_lei / ror_id columns on `entity_capacity_kg`.
                        "unified_ids": dict(getattr(fanout_verdict, "unified_ids", {}) or {}),
                        "id_agreement_count": getattr(fanout_verdict, "id_agreement_count", 0),
                    },
                    factor_block=factors,
                    warnings=tuple(warnings),
                )

        # Legacy single-BODYB Tier-2 — kept as the safety net when fan-out
        # is disabled or returns no hits in any registry.
        try:
            from src.agentic_layer.specialists.enrichers.bodyb_enricher import (
                BodyBEnricher,
            )
            proxy = BodyBEnricher().lookup(candidate)
        except Exception:
            proxy = None

        if proxy and proxy.get("ffb_t_per_hour"):
            ffb_per_hr = float(proxy["ffb_t_per_hour"])
            ops_hrs = float(proxy.get("operating_hours_per_month", 352))
            monthly_t = ffb_per_hr * ops_hrs * ffb_factor
            clamped, warnings = self._constitutional_clamp(monthly_t)
            return TonnageVerdict(
                estimated_t_per_month=clamped,
                tier=TonnageTier.PUBLIC_REGISTRY_LOOKUP,
                confidence=float(factors.get("confidence_ceiling_with_registry_lookup", 0.65)),
                citation=str(
                    proxy.get("registry_source", "")
                    + "; "
                    + str(factors.get("source", ""))
                ).strip("; "),
                method_detail=(
                    f"{ffb_per_hr:.0f} t FFB/hr × {ops_hrs:.0f} hr/mo × "
                    f"{ffb_factor:.2f} t POME/t FFB"
                ),
                inputs={
                    "ffb_t_per_hour": ffb_per_hr,
                    "operating_hours_per_month": ops_hrs,
                    "pome_t_per_t_ffb": ffb_factor,
                },
                factor_block=factors,
                warnings=tuple(warnings),
            )

        # ── Tier 2.5 — Sentinel-2 size proxy (H3.A) ───────────────────
        # Opt-in via WTB_H3_SENTINEL_SIZE_PROXY. When enabled, surfaces
        # a satellite-derived footprint → mill class → FFB throughput
        # estimate for any POME candidate the registry fan-out missed.
        try:
            from src.agentic_layer.specialists.enrichers.sentinel2_size_enricher import (
                Sentinel2SizeEnricher,
            )
            sentinel_proxy = Sentinel2SizeEnricher().lookup(candidate)
        except Exception:
            sentinel_proxy = None
        if sentinel_proxy and sentinel_proxy.get("ffb_t_per_hour"):
            ffb_per_hr = float(sentinel_proxy["ffb_t_per_hour"])
            ops_hrs = float(sentinel_proxy.get("operating_hours_per_month", 352))
            monthly_t = ffb_per_hr * ops_hrs * ffb_factor
            clamped, warnings = self._constitutional_clamp(monthly_t)
            return TonnageVerdict(
                estimated_t_per_month=clamped,
                tier=TonnageTier.SATELLITE_SIZE_PROXY,
                confidence=0.60,
                citation=str(sentinel_proxy.get("registry_source") or ""),
                method_detail=(
                    f"Sentinel-2 footprint {sentinel_proxy.get('footprint_ha', 0):.1f} ha "
                    f"({sentinel_proxy.get('mill_class', 'unknown')}): "
                    f"{ffb_per_hr:.0f} t FFB/hr × {ops_hrs:.0f} hr/mo × "
                    f"{ffb_factor:.2f} t POME/t FFB"
                ),
                inputs={
                    "ffb_t_per_hour": ffb_per_hr,
                    "operating_hours_per_month": ops_hrs,
                    "pome_t_per_t_ffb": ffb_factor,
                    "footprint_ha": sentinel_proxy.get("footprint_ha"),
                    "mill_class": sentinel_proxy.get("mill_class"),
                    "scene_id": sentinel_proxy.get("scene_id"),
                    "captured_at": sentinel_proxy.get("captured_at"),
                },
                factor_block=factors,
                warnings=tuple(warnings),
            )

        # ── Tier 3 — scaled estimate (default operator proxy) ─────────
        op_proxy = self._operator_proxy_block()
        if not op_proxy:
            return TonnageVerdict(
                estimated_t_per_month=None,
                tier=TonnageTier.NO_INFO_EXTRACTED,
                confidence=0.20,
                citation=None,
                method_detail="POME corpus missing default_operator_proxy block",
                inputs={},
                factor_block=factors,
            )
        ffb_per_hr = float(op_proxy.get("ffb_t_per_hour", 45))
        ops_hrs = float(op_proxy.get("operating_hours_per_month", 352))
        monthly_t = ffb_per_hr * ops_hrs * ffb_factor
        clamped, warnings = self._constitutional_clamp(monthly_t)
        return TonnageVerdict(
            estimated_t_per_month=clamped,
            tier=TonnageTier.SCALED_ESTIMATE,
            confidence=float(factors.get("confidence_floor", 0.40)),
            citation=str(factors.get("source", "")),
            method_detail=(
                f"default mill proxy: {ffb_per_hr:.0f} t FFB/hr × {ops_hrs:.0f} hr/mo × "
                f"{ffb_factor:.2f} t POME/t FFB"
            ),
            inputs={
                "ffb_t_per_hour": ffb_per_hr,
                "operating_hours_per_month": ops_hrs,
                "pome_t_per_t_ffb": ffb_factor,
                "proxy_source": op_proxy.get("source"),
            },
            factor_block=factors,
            warnings=tuple(warnings),
        )
