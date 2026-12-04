"""Thermodynamic predictive oracle for facility-level biomethane forecasts."""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.business_case.assumptions import load_business_case_assumptions
from src.config.logger import get_logger

logger = get_logger("ThermoOracle")


_REPO_ROOT = Path(__file__).resolve().parents[2]
_FEEDSTOCK_YIELDS_PATH = _REPO_ROOT / "config" / "feedstock_yields.yaml"


@lru_cache(maxsize=1)
def load_feedstock_yields() -> dict[str, Any]:
    """P9.A4 — Load the externalised per-category biomethane yield
    catalog (``config/feedstock_yields.yaml``).

    The catalog covers all six optimizer categories the platform
    supports today plus the 9 agro-industrial sub-types. Values are
    deliberately conservative (lower bound of published ranges) so the
    aggregate biomethane figure never inflates over the literature
    floor.
    """
    if not _FEEDSTOCK_YIELDS_PATH.is_file():
        logger.warning("feedstock_yields.yaml not found at %s — returning empty catalog", _FEEDSTOCK_YIELDS_PATH)
        return {}
    try:
        import yaml
        return yaml.safe_load(_FEEDSTOCK_YIELDS_PATH.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        logger.warning("feedstock_yields.yaml parse failed: %s", exc)
        return {}


def _category_yield_entry(category: str, sub_type: str | None = None) -> dict[str, float] | None:
    """Return the yield row for ``category`` (optionally narrowed to a
    sub_type for agro_industrial)."""
    catalog = load_feedstock_yields()
    cat_key = (category or "").strip().lower()
    if not cat_key:
        return None
    if cat_key == "agro_industrial" and sub_type:
        subtypes = catalog.get("agro_industrial_subtypes") or {}
        entry = subtypes.get(sub_type.strip().lower())
        if entry:
            return entry
    return (catalog.get("feedstock_yields") or {}).get(cat_key)


def _safe_import_rag():
    try:
        from src.agentic_layer.rag_knowledge_base import CorporateKnowledgeBase
        return CorporateKnowledgeBase
    except Exception as exc:  # pragma: no cover - defensive optional import
        logger.warning("Thermo RAG layer unavailable. Continuing with deterministic oracle. Error: %s", exc)
        return None


@dataclass(frozen=True)
class ThermoPrediction:
    predicted_biomethane_nm3_y: float
    predicted_methane_yield_nm3_ton: float
    prediction_confidence_low: float
    prediction_confidence_high: float
    thermo_quality_score: float
    blended_dry_matter_pct: float
    blended_organic_solids_pct: float
    blended_n_kg_ton: float
    source_confidence: float


class ThermoOracle:
    """Non-linear thermo oracle with Haldane-style inhibition and RAG-assisted overrides."""

    def __init__(self, thermo_registry: dict[str, Any]):
        catalog = list(thermo_registry.get("canonical_catalog", []))
        if not catalog:
            raise RuntimeError("Thermodynamic registry is empty; thermo oracle cannot be initialized.")
        self.thermo_registry = thermo_registry
        self.catalog = catalog
        self.assumptions = load_business_case_assumptions()
        self._max_quality_reference = max(float(entry.get("methane_yield_nm3_kg_os", 0.0) or 0.0) for entry in catalog) or 1.0

        rag_cls = _safe_import_rag()
        self.rag_engine = rag_cls() if rag_cls is not None else None

        # Haldane-style inhibition defaults for nitrogen-rich blends.
        self.K_i = 6.5
        self.steepness = 3.0
        self.optimal_n_target = 4.0
        self.knowledge_mode = os.getenv("WTB_THERMO_KNOWLEDGE_MODE", "regional_ground_truth").strip().lower()

    def _lookup_feedstock(self, mapped_name: str) -> dict[str, Any]:
        slug = "".join(ch if ch.isalnum() else "_" for ch in mapped_name.lower()).strip("_")
        for entry in self.catalog:
            if str(entry.get("feedstock_slug", "")) == slug:
                return entry
        for entry in self.catalog:
            if str(entry.get("feedstock_name", "")).lower() == mapped_name.lower():
                return entry
        return self.catalog[0]

    def _lookup_mapping_entry(self, client_key: str, fallback_name: str) -> dict[str, Any]:
        mapping = dict(self.thermo_registry.get("client_feedstock_mapping", {}))
        mapped = dict(mapping.get(client_key, {}))
        mapped_slug = str(mapped.get("mapped_feedstock_slug", "") or "")
        if mapped_slug:
            for entry in self.catalog:
                if str(entry.get("feedstock_slug", "")) == mapped_slug:
                    return dict(entry)
        return dict(self._lookup_feedstock(str(mapped.get("mapped_feedstock_name", fallback_name))))

    def _lookup_lab_observation(self, feedstock_slug: str) -> dict[str, Any] | None:
        for observation in self.thermo_registry.get("lab_observations", []):
            if str(observation.get("feedstock_slug", "")) == str(feedstock_slug):
                return dict(observation)
        return None

    def _sanity_clamp(self, feedstock_id: str, metric_key: str, value: float) -> float:
        thermo_assumptions = dict(self.assumptions.get("thermo", {}))
        bounds = dict(thermo_assumptions.get("sanity_bounds", {}).get(feedstock_id, {}))
        lower = bounds.get(f"{metric_key}_min")
        upper = bounds.get(f"{metric_key}_max")
        clamped = float(value)
        if lower is not None:
            clamped = max(float(lower), clamped)
        if upper is not None:
            clamped = min(float(upper), clamped)
        return clamped

    @staticmethod
    def _wet_yield_nm3_ton(entry: dict[str, Any]) -> float:
        dry_matter = float(entry.get("dry_matter_pct", 0.0) or 0.0)
        organic_solids = float(entry.get("organic_solids_pct", 0.0) or 0.0)
        methane_yield_os = float(entry.get("methane_yield_nm3_kg_os", 0.0) or 0.0)
        return methane_yield_os * dry_matter * organic_solids * 1000.0

    def _haldane_inhibition_factor(self, blended_n_kg_ton: float) -> float:
        if blended_n_kg_ton <= 0.0:
            return 1.0
        return 1.0 / (1.0 + (blended_n_kg_ton / self.K_i) ** self.steepness)

    def _synergy_boost(self, blended_n_kg_ton: float) -> float:
        return 1.0 + 0.15 * math.exp(-0.5 * ((blended_n_kg_ton - self.optimal_n_target) / 1.5) ** 2)

    def _rag_feedstock_override(self, feedstock_id: str, base_entry: dict[str, Any], *, dm_query: str, yield_query: str) -> tuple[dict[str, Any], float]:
        if not getattr(self.rag_engine, "enabled", False):
            return dict(base_entry), 0.0

        try:
            base_dm = float(base_entry.get("dry_matter_pct", 0.0) or 0.0)
            base_yield = float(base_entry.get("methane_yield_nm3_kg_os", 0.0) or 0.0)
            rag_dm = self.rag_engine.query_parameter(
                dm_query,
                fallback_value=base_dm * 100.0 if base_dm <= 1.0 else base_dm,
                min_confidence=0.70,
                max_retries=2,
            )
            rag_yield = self.rag_engine.query_parameter(
                yield_query,
                fallback_value=base_yield,
                min_confidence=0.70,
                max_retries=2,
            )
            normalized_dm = float(rag_dm) / 100.0 if float(rag_dm) > 1.0 else float(rag_dm)
            return (
                {
                    **base_entry,
                    "dry_matter_pct": self._sanity_clamp(feedstock_id, "dry_matter_pct", normalized_dm),
                    "methane_yield_nm3_kg_os": self._sanity_clamp(feedstock_id, "methane_yield_nm3_kg_os", float(rag_yield)),
                },
                0.75,
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("RAG override failed for %s. Falling back to catalog values. Error: %s", feedstock_id, exc)
            return dict(base_entry), 0.0

    def predict_for_mix(self, *, pome_tons: float, poultry_tons: float) -> ThermoPrediction:
        total_tons = float(max(0.0, pome_tons) + max(0.0, poultry_tons))
        if total_tons <= 0.0:
            return ThermoPrediction(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

        mapping = dict(self.thermo_registry.get("client_feedstock_mapping", {}))
        pome_entry = self._lookup_mapping_entry("pome", "primair slib")
        poultry_entry = self._lookup_mapping_entry("poultry", "vleeskuikenmest")

        pome_confidence = float(mapping.get("pome", {}).get("source_confidence", 0.55) or 0.55)
        poultry_confidence = float(mapping.get("poultry", {}).get("source_confidence", 0.75) or 0.75)

        pome_observation = self._lookup_lab_observation(str(pome_entry.get("feedstock_slug", "")))
        if pome_observation:
            pome_entry = {
                **pome_entry,
                "dry_matter_pct": self._sanity_clamp("pome", "dry_matter_pct", float(pome_observation.get("dry_matter_pct", pome_entry.get("dry_matter_pct", 0.0)))),
                "methane_yield_nm3_kg_os": self._sanity_clamp("pome", "methane_yield_nm3_kg_os", float(pome_observation.get("methane_yield_nm3_kg_os", pome_entry.get("methane_yield_nm3_kg_os", 0.0)))),
            }
            pome_confidence = max(pome_confidence, float(pome_observation.get("source_confidence", 0.0) or 0.0))
        else:
            pome_dm_query = (
                "What is the exact Dry Matter percentage for the carbon-rich wet organic residue feedstock according to the available laboratory and configurator documents?"
                if self.knowledge_mode == "regional_ground_truth"
                else "What is the exact Dry Matter percentage for a carbon-rich wet organic liquid residue according to the available technical configurator and laboratory documents?"
            )
            pome_yield_query = (
                "What is the methane yield or biochemical methane potential for the carbon-rich wet organic residue feedstock according to the available technical documents?"
                if self.knowledge_mode == "regional_ground_truth"
                else "What is the methane yield or biochemical methane potential for a carbon-rich wet organic liquid residue according to the available technical documents?"
            )
            pome_entry, rag_confidence = self._rag_feedstock_override(
                "pome",
                pome_entry,
                dm_query=pome_dm_query,
                yield_query=pome_yield_query,
            )
            pome_confidence = max(pome_confidence, rag_confidence)

        poultry_observation = self._lookup_lab_observation(str(poultry_entry.get("feedstock_slug", "")))
        if poultry_observation:
            poultry_entry = {
                **poultry_entry,
                "dry_matter_pct": self._sanity_clamp("poultry", "dry_matter_pct", float(poultry_observation.get("dry_matter_pct", poultry_entry.get("dry_matter_pct", 0.0)))),
                "methane_yield_nm3_kg_os": self._sanity_clamp("poultry", "methane_yield_nm3_kg_os", float(poultry_observation.get("methane_yield_nm3_kg_os", poultry_entry.get("methane_yield_nm3_kg_os", 0.0)))),
            }
            poultry_confidence = max(poultry_confidence, float(poultry_observation.get("source_confidence", 0.0) or 0.0))
        else:
            poultry_entry, rag_confidence = self._rag_feedstock_override(
                "poultry",
                poultry_entry,
                dm_query="What is the exact Dry Matter percentage for poultry manure according to the Chemlab or manure laboratory reports?",
                yield_query="What is the biochemical methane potential or methane yield for poultry manure in the laboratory reports?",
            )
            poultry_confidence = max(poultry_confidence, rag_confidence)

        pome_weight = float(max(0.0, pome_tons)) / total_tons
        poultry_weight = float(max(0.0, poultry_tons)) / total_tons

        blended_dry_matter = (pome_weight * float(pome_entry.get("dry_matter_pct", 0.0))) + (poultry_weight * float(poultry_entry.get("dry_matter_pct", 0.0)))
        blended_organic_solids = (pome_weight * float(pome_entry.get("organic_solids_pct", 0.0))) + (poultry_weight * float(poultry_entry.get("organic_solids_pct", 0.0)))
        blended_n = (pome_weight * float(pome_entry.get("n_kg_ton", 0.0))) + (poultry_weight * float(poultry_entry.get("n_kg_ton", 0.0)))

        base_yield_ton = (pome_weight * self._wet_yield_nm3_ton(pome_entry)) + (poultry_weight * self._wet_yield_nm3_ton(poultry_entry))
        realized_yield_ton = base_yield_ton * self._synergy_boost(blended_n) * self._haldane_inhibition_factor(blended_n)

        total_biomethane = total_tons * realized_yield_ton
        source_confidence = (pome_confidence * pome_weight) + (poultry_confidence * poultry_weight)
        thermo_quality_score = max(0.0, min(1.0, (realized_yield_ton / max(base_yield_ton, 1e-6)) * (realized_yield_ton / max(self._max_quality_reference * 100.0, 1.0))))

        # Wider uncertainty band when the source confidence is weak.
        spread = max(0.10, 0.35 - (0.20 * source_confidence))
        confidence_low = realized_yield_ton * (1.0 - spread)
        confidence_high = realized_yield_ton * (1.0 + spread)

        return ThermoPrediction(
            predicted_biomethane_nm3_y=float(total_biomethane),
            predicted_methane_yield_nm3_ton=float(realized_yield_ton),
            prediction_confidence_low=float(confidence_low),
            prediction_confidence_high=float(confidence_high),
            thermo_quality_score=float(thermo_quality_score),
            blended_dry_matter_pct=float(blended_dry_matter),
            blended_organic_solids_pct=float(blended_organic_solids),
            blended_n_kg_ton=float(blended_n),
            source_confidence=float(source_confidence),
        )

    # ─── P9.A4 · Aggregate biomethane against the full tonnage envelope ───

    def predict_for_registry(
        self, candidates: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """P9.A4 — Compute the **aggregate** biomethane projection for
        the full approved-candidate registry, NOT just POME + poultry.

        The PO's audit caught a factor-100 inconsistency where the
        plant-level biomethane figure (~690 K Nm³/y, POME-only) was
        presented alongside the aggregate envelope tonnage (~3.4 M t/y
        across all 6 categories). The two numbers shared no input.
        ``predict_for_registry`` closes that gap: it consumes the same
        candidate list the DCF aggregates over, applies the per-category
        yield catalog at ``config/feedstock_yields.yaml``, and returns a
        single number that is dimensionally consistent with the
        envelope.

        For each candidate it uses:
          • ``specialist_audit.inputs.subtype`` for agro_industrial when
            present (so a slaughterhouse and a dairy aren't averaged)
          • the category default otherwise
          • the wet-basis Nm³/t conversion the legacy path uses

        Returns ``{predicted_biomethane_nm3_y, per_category, per_tier,
        registry_total_tons, methodology}``. Failure modes (missing yields,
        zero tonnage) emit zeros with an explanation note instead of
        raising — so the report renders honestly even on a degraded run.
        """
        if not candidates:
            return self._empty_aggregate_result(reason="no candidates")

        catalog = load_feedstock_yields()
        if not (catalog.get("feedstock_yields") or {}):
            return self._empty_aggregate_result(reason="feedstock_yields.yaml missing or empty")

        per_category: dict[str, dict[str, Any]] = {}
        per_tier: dict[str, float] = {}
        registry_total_tons = 0.0
        biomethane_total = 0.0
        coverage_tons = 0.0  # tonnage we had a yield row for

        for c in candidates:
            t_per_month = float(c.get("estimated_waste_tons_monthly") or 0.0)
            if t_per_month <= 0:
                continue
            t_per_year = t_per_month * 12.0
            category = str(c.get("optimizer_category") or c.get("category") or "").strip().lower()
            sub_type = ((c.get("specialist_audit") or {}).get("inputs") or {}).get("subtype")
            entry = _category_yield_entry(category, sub_type)
            if entry is None:
                # No yield row — count the tonnage but contribute 0 to
                # biomethane. The methodology block surfaces this.
                cat_block = per_category.setdefault(
                    category or "unknown",
                    {"t_per_year": 0.0, "biomethane_nm3_y": 0.0, "yield_source": "missing"},
                )
                cat_block["t_per_year"] += t_per_year
                registry_total_tons += t_per_year
                per_tier[c.get("tonnage_source") or "no_info_extracted"] = (
                    per_tier.get(c.get("tonnage_source") or "no_info_extracted", 0.0) + t_per_year
                )
                continue

            yield_per_t = self._wet_yield_nm3_ton(entry)
            biomethane = t_per_year * yield_per_t
            registry_total_tons += t_per_year
            coverage_tons += t_per_year
            biomethane_total += biomethane
            cat_block = per_category.setdefault(
                category,
                {"t_per_year": 0.0, "biomethane_nm3_y": 0.0,
                 "yield_per_t": round(yield_per_t, 2),
                 "yield_source": entry.get("source", "")},
            )
            cat_block["t_per_year"] += t_per_year
            cat_block["biomethane_nm3_y"] += biomethane
            per_tier[c.get("tonnage_source") or "no_info_extracted"] = (
                per_tier.get(c.get("tonnage_source") or "no_info_extracted", 0.0) + t_per_year
            )

        coverage = (coverage_tons / registry_total_tons) if registry_total_tons > 0 else 0.0
        # Round for display.
        for cat_block in per_category.values():
            cat_block["t_per_year"] = round(cat_block["t_per_year"], 0)
            cat_block["biomethane_nm3_y"] = round(cat_block["biomethane_nm3_y"], 0)
        per_tier = {k: round(v, 0) for k, v in per_tier.items()}

        return {
            "predicted_biomethane_nm3_y": round(biomethane_total, 0),
            "registry_total_tons_per_year": round(registry_total_tons, 0),
            "yield_coverage_share": round(coverage, 4),
            "per_category": per_category,
            "per_tier": per_tier,
            "methodology": (
                "Aggregate biomethane = sum over approved candidates of "
                "(annual tonnage × per-category Nm³/t from "
                "config/feedstock_yields.yaml). Sub-type detail is used "
                "for agro_industrial when the specialist tagged a "
                "sub_type. yield_coverage_share indicates the fraction "
                "of registry tonnage with a known yield row (the rest "
                "contributes 0 to the headline figure)."
            ),
        }

    @staticmethod
    def _empty_aggregate_result(*, reason: str) -> dict[str, Any]:
        return {
            "predicted_biomethane_nm3_y": 0.0,
            "registry_total_tons_per_year": 0.0,
            "yield_coverage_share": 0.0,
            "per_category": {},
            "per_tier": {},
            "methodology": f"P9.A4: aggregate biomethane not computed ({reason}).",
        }

    # ─── End P9.A4 ──────────────────────────────────────────────────────

    def predict_facility_yield(self, pome_tons: float, poultry_tons: float) -> dict[str, Any]:
        prediction = self.predict_for_mix(pome_tons=pome_tons, poultry_tons=poultry_tons)
        return {
            "predicted_biomethane_nm3_y": prediction.predicted_biomethane_nm3_y,
            "methane_yield_nm3_ton": prediction.predicted_methane_yield_nm3_ton,
            "confidence_interval": prediction.prediction_confidence_high - prediction.prediction_confidence_low,
            "thermo_quality_score": prediction.thermo_quality_score,
            "toxicity_penalty_active": bool(prediction.blended_n_kg_ton > self.K_i),
        }

    def predict_blend(
        self,
        carbon_rich_tons: float,
        nitrogen_rich_tons: float,
        *,
        carbon_rich_type: str = "pome",
        nitrogen_rich_type: str = "poultry",
    ) -> dict[str, Any]:
        """Generic feedstock blend prediction accepting dynamic type names.

        Maps carbon_rich_type / nitrogen_rich_type strings to catalog entries via
        _lookup_mapping_entry(), falling back to POME/Poultry defaults when a type
        is not in the registry. Preserves the existing predict_facility_yield() API.

        Args:
            carbon_rich_tons: Annual wet tonnes of carbon-rich feedstock.
            nitrogen_rich_tons: Annual wet tonnes of nitrogen-rich co-substrate.
            carbon_rich_type: Catalog key for the carbon-rich slot (e.g. "sugar_cane_bagasse").
            nitrogen_rich_type: Catalog key for the nitrogen-rich slot (e.g. "pig_slurry").

        Returns:
            Same dict schema as predict_facility_yield() plus feedstock_types field.
        """
        # Resolve catalog entries for the declared types, falling back to POME/Poultry defaults
        c_key = str(carbon_rich_type or "pome").lower().replace(" ", "_").replace("-", "_")
        n_key = str(nitrogen_rich_type or "poultry").lower().replace(" ", "_").replace("-", "_")

        mapping = dict(self.thermo_registry.get("client_feedstock_mapping", {}))

        # Try the declared type first, then the standard POME/Poultry fallback
        if c_key in mapping:
            carbon_entry = self._lookup_mapping_entry(c_key, "primair slib")
        else:
            carbon_entry = self._lookup_mapping_entry("pome", "primair slib")
            logger.debug("predict_blend: carbon_rich_type=%r not in mapping, falling back to pome", c_key)

        if n_key in mapping:
            nitrogen_entry = self._lookup_mapping_entry(n_key, "vleeskuikenmest")
        else:
            nitrogen_entry = self._lookup_mapping_entry("poultry", "vleeskuikenmest")
            logger.debug("predict_blend: nitrogen_rich_type=%r not in mapping, falling back to poultry", n_key)

        # Re-use predict_for_mix by temporarily binding the resolved entries via slot names
        # predict_for_mix drives its lookup through the registry keys "pome"/"poultry" — we
        # patch a minimal thermo_registry view in-flight rather than duplicating the math.
        original_mapping = self.thermo_registry.get("client_feedstock_mapping", {})
        patched_mapping = {
            **original_mapping,
            "pome": {
                **dict(original_mapping.get("pome", {})),
                "mapped_feedstock_slug": str(carbon_entry.get("feedstock_slug", "")),
                "mapped_feedstock_name": str(carbon_entry.get("feedstock_name", "")),
            },
            "poultry": {
                **dict(original_mapping.get("poultry", {})),
                "mapped_feedstock_slug": str(nitrogen_entry.get("feedstock_slug", "")),
                "mapped_feedstock_name": str(nitrogen_entry.get("feedstock_name", "")),
            },
        }
        original_registry = self.thermo_registry
        try:
            self.thermo_registry = {**original_registry, "client_feedstock_mapping": patched_mapping}
            prediction = self.predict_for_mix(pome_tons=carbon_rich_tons, poultry_tons=nitrogen_rich_tons)
        finally:
            self.thermo_registry = original_registry

        return {
            "predicted_biomethane_nm3_y": prediction.predicted_biomethane_nm3_y,
            "methane_yield_nm3_ton": prediction.predicted_methane_yield_nm3_ton,
            "confidence_interval": prediction.prediction_confidence_high - prediction.prediction_confidence_low,
            "thermo_quality_score": prediction.thermo_quality_score,
            "toxicity_penalty_active": bool(prediction.blended_n_kg_ton > self.K_i),
            "blended_n_kg_ton": prediction.blended_n_kg_ton,
            "feedstock_types": {"carbon_rich": c_key, "nitrogen_rich": n_key},
        }
