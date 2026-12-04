"""ExpertFactory — the platform creates its own feedstock expert (A3).

When A2 surfaces a feedstock type with no specialist, this meta-agent **invents
one** — no hardcoded region or country. Because a specialist is data-driven (a
discovery-keyword pack + ``tonnage_factors`` + ``constitutional_bound`` read by
:class:`~src.agentic_layer.specialists._generic_specialist.GenericFeedstockSpecialist`),
"creating an expert" means drafting + persisting a generated corpus pack and
clearing the caches so the rest of the platform immediately resolves it.

Two drafting tiers (mirroring A2): a deterministic **template** (free, for
shadow / zero-spend) and an opt-in **LLM** draft (region-aware keywords, OSM
tags, a representative tonnage, and a constitutional band). Every draft is
**guardrailed** (snake_case category, never shadow a canonical category, sane
positive bounds under a global ceiling) before it is written.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from src.agentic_layer.config import keyword_corpus
from src.agentic_layer.specialists._factory import (
    KNOWN_SPECIALIST_CATEGORIES,
    reset_factory_cache,
)
from src.config.logger import get_logger

logger = get_logger("Swarm.ExpertFactory")

LLMComplete = Callable[[str], str]

# Guardrails.
GLOBAL_MAX_T_PER_MONTH = 50_000.0
_DEFAULT_SCALED_T_PER_MONTH = 150.0
_DEFAULT_MAX_T_PER_MONTH = 5_000.0
_NITROGEN_HINTS = ("manure", "slurry", "litter", "dung", "poultry", "cattle", "swine", "dairy")
_SNAKE_RE = re.compile(r"[^a-z0-9]+")


def _to_snake(value: str) -> str:
    return _SNAKE_RE.sub("_", str(value).strip().lower()).strip("_")


@dataclass(frozen=True)
class DynamicSpecialistSpec:
    """A generated expert: a discovery-keyword pack + tonnage model."""

    category: str
    synonyms: list[str]
    thermo_role: str  # "carbon_rich" | "nitrogen_rich"
    scaled_estimate_t_per_month: float
    bound_min_t_per_month: float
    bound_max_t_per_month: float
    osm_tags: list[str] = field(default_factory=list)
    nace_codes: list[str] = field(default_factory=list)
    rationale: str = ""
    source: str = "template"
    region_context: dict[str, Any] = field(default_factory=dict)
    # New AD-specific fields
    bmp_nm3_per_t_vs: float | None = None
    c_n_ratio: float | None = None
    inhibitor_risks: list[str] = field(default_factory=list)

    def to_corpus_yaml(self) -> dict[str, Any]:
        """Serialize to the canonical discovery-keyword pack schema (+ provenance)."""
        return {
            "schema_version": "1.0.0",
            "category": self.category,
            "optimizer_category": self.category,
            "target_id": f"{self.category}_target",
            "thermo_role": self.thermo_role,
            "collection_alias": f"{self.category}_sources",
            "priority_weight": 0.5,
            "generated": True,
            "generated_provenance": {
                "generated_at": datetime.now(UTC).isoformat(),
                "source": self.source,
                "region_context": self.region_context,
                "rationale": self.rationale,
            },
            "osm_tags": list(self.osm_tags),
            "nace_codes": list(self.nace_codes),
            "languages": {"en": {"synonyms": list(self.synonyms), "exclusions": []}},
            "tonnage_factors": {
                "scaled_estimate_t_per_month": self.scaled_estimate_t_per_month,
                "confidence_floor": 0.35,
                "source": f"generated:{self.source}",
            },
            "constitutional_bound": {
                "tonnage_t_per_month_min": self.bound_min_t_per_month,
                "tonnage_t_per_month_max": self.bound_max_t_per_month,
            },
            "ad_parameters": {
                "bmp_nm3_per_t_vs": self.bmp_nm3_per_t_vs,
                "c_n_ratio": self.c_n_ratio,
                "inhibitor_risks": list(self.inhibitor_risks),
            },
        }


_LLM_PROMPT = """You are a biomass / anaerobic-digestion feedstock engineer.
Design a discovery + estimation profile for the organic-waste feedstock type "{category}" (region context: {region}).

The region context is a dictionary containing regional keys, e.g. 'country_code' (ISO2), 'climate_zone' (e.g., tropical, temperate), and 'regulatory_regime' (e.g., AgencyH, EPA).

CANONICAL REFERENCE EXAMPLE (POME - palm oil mill effluent):
{{
  "synonyms": ["palm oil mill", "crude palm oil extraction", "CPO factory"],
  "thermo_role": "carbon_rich",
  "osm_tags": ["industrial=port", "man_made=wastewater_plant"],
  "nace_codes": ["10.41"],
  "scaled_estimate_t_per_month": 1500.0,
  "min_t_per_month": 200.0,
  "max_t_per_month": 10000.0,
  "bmp_nm3_per_t_vs": 300.0,
  "c_n_ratio": 18.0,
  "inhibitor_risks": ["phenolics", "high acidity"],
  "rationale": "Sourced from median palm mill processing capacity of 30 t FFB/hour operating 20 hours/day, assuming 0.65 t POME produced per t FFB processed under BODYB 2024 standards."
}}

Return ONLY a valid JSON object matching the schema above. Rationale must be ≤ 50 words explaining the biogeochemical basis for the estimate and the primary data source.
"""


class ExpertFactory:
    """Drafts, guardrails, persists and registers generated feedstock experts."""

    def __init__(
        self,
        *,
        use_llm: bool = False,
        llm_complete: LLMComplete | None = None,
        output_dir: Path | None = None,
    ) -> None:
        self._use_llm = bool(use_llm)
        self._llm_complete = llm_complete
        self._output_dir = output_dir  # defaults lazily to keyword_corpus.generated_dir()

    # ── drafting ────────────────────────────────────────────────────────────────

    def _template_spec(
        self, category: str, region_context: dict[str, Any]
    ) -> DynamicSpecialistSpec:
        words = category.replace("_", " ").strip()
        thermo = "nitrogen_rich" if any(h in category for h in _NITROGEN_HINTS) else "carbon_rich"
        return DynamicSpecialistSpec(
            category=category,
            synonyms=[words, f"{words} facility", f"{words} plant", f"{words} site"],
            thermo_role=thermo,
            scaled_estimate_t_per_month=_DEFAULT_SCALED_T_PER_MONTH,
            bound_min_t_per_month=0.0,
            bound_max_t_per_month=_DEFAULT_MAX_T_PER_MONTH,
            rationale="template draft (no LLM) — operator review recommended",
            source="template",
            region_context=region_context,
        )

    def _llm_spec(
        self, category: str, region_context: dict[str, Any]
    ) -> DynamicSpecialistSpec | None:
        complete = self._llm_complete or _default_llm_complete()
        if complete is None:
            return None
        prompt = _LLM_PROMPT.format(category=category, region=region_context or "unknown")
        try:
            raw = complete(prompt)
        except Exception as exc:  # noqa: BLE001
            logger.warning("ExpertFactory LLM draft failed for %s: %s", category, exc)
            return None
        data = _extract_json_object(raw)
        if not data:
            return None
        synonyms = [str(s).strip() for s in data.get("synonyms", []) if str(s).strip()]
        if not synonyms:
            synonyms = [category.replace("_", " ")]
        thermo = str(data.get("thermo_role") or "").strip().lower()
        if thermo not in {"carbon_rich", "nitrogen_rich"}:
            thermo = (
                "nitrogen_rich" if any(h in category for h in _NITROGEN_HINTS) else "carbon_rich"
            )
        return DynamicSpecialistSpec(
            category=category,
            synonyms=synonyms[:8],
            thermo_role=thermo,
            scaled_estimate_t_per_month=_as_float(
                data.get("scaled_estimate_t_per_month"), _DEFAULT_SCALED_T_PER_MONTH
            ),
            bound_min_t_per_month=_as_float(data.get("min_t_per_month"), 0.0),
            bound_max_t_per_month=_as_float(data.get("max_t_per_month"), _DEFAULT_MAX_T_PER_MONTH),
            osm_tags=[str(t).strip() for t in data.get("osm_tags", []) if str(t).strip()][:8],
            nace_codes=[str(c).strip() for c in data.get("nace_codes", []) if str(c).strip()][:6],
            rationale=str(data.get("rationale") or "")[:500],
            source="llm",
            region_context=region_context,
            bmp_nm3_per_t_vs=_as_float(data.get("bmp_nm3_per_t_vs"), None) if data.get("bmp_nm3_per_t_vs") is not None else None,
            c_n_ratio=_as_float(data.get("c_n_ratio"), None) if data.get("c_n_ratio") is not None else None,
            inhibitor_risks=[str(r).strip() for r in data.get("inhibitor_risks", []) if str(r).strip()][:6],
        )

    @staticmethod
    def _guardrail(spec: DynamicSpecialistSpec) -> DynamicSpecialistSpec:
        """Clamp a draft into a sane, safe band before it is persisted."""
        lo = max(0.0, spec.bound_min_t_per_month)
        hi = min(GLOBAL_MAX_T_PER_MONTH, max(spec.bound_max_t_per_month, lo + 1.0))
        scaled = min(hi, max(lo, spec.scaled_estimate_t_per_month))
        synonyms = spec.synonyms or [spec.category.replace("_", " ")]
        from dataclasses import replace

        return replace(
            spec,
            synonyms=synonyms,
            scaled_estimate_t_per_month=round(scaled, 2),
            bound_min_t_per_month=round(lo, 2),
            bound_max_t_per_month=round(hi, 2),
        )

    # ── create ──────────────────────────────────────────────────────────────────

    def _dir(self) -> Path:
        return self._output_dir or keyword_corpus.generated_dir()

    def exists(self, category: str) -> bool:
        return (self._dir() / f"{_to_snake(category)}.yaml").exists()

    def create(
        self,
        category: str,
        *,
        region_context: dict[str, Any] | None = None,
        overwrite: bool = False,
    ) -> DynamicSpecialistSpec | None:
        """Create + register a generated expert for ``category``. Returns the
        spec, or None if skipped (a canonical category, or already generated)."""
        key = _to_snake(category)
        region_context = region_context or {}
        if not key:
            return None
        if key in KNOWN_SPECIALIST_CATEGORIES:
            logger.info("Skipping expert creation for canonical category %s", key)
            return None
        if self.exists(key) and not overwrite:
            logger.info("Expert for %s already generated — skipping.", key)
            return None

        spec = (
            self._llm_spec(key, region_context) if self._use_llm else None
        ) or self._template_spec(key, region_context)
        spec = self._guardrail(spec)
        self._persist(spec)
        # Make the new expert immediately resolvable everywhere.
        keyword_corpus.reset_cache()
        reset_factory_cache()
        logger.info(
            "Created generated expert '%s' (%s, %.0f t/mo, band %.0f-%.0f).",
            key,
            spec.source,
            spec.scaled_estimate_t_per_month,
            spec.bound_min_t_per_month,
            spec.bound_max_t_per_month,
        )
        return spec

    def _persist(self, spec: DynamicSpecialistSpec) -> Path:
        out_dir = self._dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{spec.category}.yaml"
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(yaml.safe_dump(spec.to_corpus_yaml(), sort_keys=False), encoding="utf-8")
        os.replace(tmp, path)
        return path


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    text = str(raw or "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _default_llm_complete() -> LLMComplete | None:
    try:
        from src.agentic_layer.claude_provider import build_utility_model

        model = build_utility_model(temperature=0.1)

        def _complete(prompt: str) -> str:
            result = model.invoke(prompt)
            return getattr(result, "content", str(result))

        return _complete
    except Exception as exc:  # noqa: BLE001
        logger.warning("ExpertFactory LLM unavailable: %s", exc)
        return None


__all__ = ["DynamicSpecialistSpec", "ExpertFactory"]
