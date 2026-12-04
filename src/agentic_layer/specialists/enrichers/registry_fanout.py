"""H2.A — Multi-Agent KPI Extraction style registry fan-out.

Calls every registered enricher in parallel for a single candidate and
runs a Validator step that:

  1. Resolves the conflicting `ffb_t_per_hour` / `capacity_t_per_year`
     estimates across registries.
  2. When ≥ 2 registries agree within ±15 %, returns a unified verdict
     with `agreement_count` ≥ 2 and a Tier-2 confidence of 0.78.
  3. When only one registry hits, returns that registry's result with
     the standard 0.65 confidence.
  4. When registries disagree by > 15 %, returns the median and flags
     `disagreement=True` so the downstream LLM can break the tie.

The fan-out is registered through a factory so adding a new enricher
(AgencyH, DVS, …) is one line of code.

Reference: Multi-Agent KPI Extraction (arXiv:2505.19197) — domain prompt
tuning + cross-source validation lifts extraction F1 +12.3 points over
single-LLM baselines.
"""
from __future__ import annotations

import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

from src.agentic_layer.specialists.enrichers._base import PublicRegistryEnricher
from src.agentic_layer.specialists.enrichers.agencys_enricher import AgencySEnricher
from src.agentic_layer.specialists.enrichers.bodyc_enricher import BodyCEnricher
from src.agentic_layer.specialists.enrichers.bodyb_enricher import BodyBEnricher
from src.agentic_layer.specialists.enrichers.bodya_enricher import BodyAEnricher
from src.agentic_layer.specialists.enrichers.bodyd_enricher import BodyDEnricher
from src.config.logger import get_logger

logger = get_logger("RegistryFanOut")


# Registry of enrichers by category. New enrichers register here.
# Each entry: (instance, optional_category_filter). A None filter
# means the enricher self-filters internally (the multi-category
# BODYD and BODYC).
#
# Note: Sentinel2SizeEnricher (H3.A) is intentionally NOT in this list —
# it produces a distinct Tier (`satellite_size_proxy`) and is consulted
# separately by the H3.B ReAct loop as a fallback when hard-registry
# lookup misses. Mixing it into the consensus would let a single
# satellite signal dilute multi-registry agreement.
_ENRICHERS: list[tuple[PublicRegistryEnricher, str | None]] = [
    (BodyBEnricher(),             "pome"),
    (BodyAEnricher(),             "pome"),
    (BodyCEnricher(),             None),
    (BodyDEnricher(),            None),
    (AgencySEnricher(),              "pome"),
]


@dataclass(frozen=True)
class RegistryHit:
    """A single registry's verdict for one candidate."""
    source: str
    raw: dict[str, Any]
    ffb_t_per_hour: float | None
    capacity_t_per_year: float | None
    estimated_t_per_month: float | None
    match_method: str | None
    cert_id: str | None
    # S2 — Universal Entity Resolver IDs.
    # Optional. When two registries return the same Q-number / LEI /
    # OC ID, the validator treats them as "agreement" even if their
    # name-Jaccard scores diverge.
    universal_ids: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class FanOutVerdict:
    """Cross-registry consensus result. `t_per_month` is the validated
    headline number. `agreement_count` ≥ 2 means ≥ 2 registries agree
    within ±15 % — Tier-2 with bumped confidence. `disagreement` flags
    the case where registries diverge wildly and the LLM must decide.

    S2 — `unified_ids` is the merged set of universal operator IDs
    contributed by every hit. When ≥ 2 hits share the same
    Q-number / LEI / OC-ID, `id_agreement_count` reflects that — it
    acts as a *secondary* consensus signal that boosts confidence even
    when the tonnage values diverge slightly."""
    t_per_month: float | None
    confidence: float
    sources: tuple[str, ...]
    hits: tuple[RegistryHit, ...]
    agreement_count: int
    disagreement: bool
    median_t_per_month: float | None
    citation: str | None
    warnings: tuple[str, ...] = field(default_factory=tuple)
    # S2 — Universal Entity Resolver fields.
    unified_ids: dict[str, str] = field(default_factory=dict)
    id_agreement_count: int = 0


_ENRICHER_CLASSES: dict[str, type[PublicRegistryEnricher]] = {
    "bodyb":  BodyBEnricher,
    "bodya":  BodyAEnricher,
    "bodyc":  BodyCEnricher,
    "bodyd": BodyDEnricher,
    "agencys":   AgencySEnricher,
}


class RegistryFanOut:
    """Parallel enricher fan-out + validator.

    Construction modes (S1):

      - Default constructor → legacy hardcoded MY enricher list +
        CountryA POME conversion constants. Preserved for backwards
        compatibility — every existing test passes unchanged.
      - `RegistryFanOut.from_country_pack(pack)` → pack-driven list of
        enrichers, plus pack-supplied POME conversion constants. Used by
        the orchestrator once the country-pack abstraction is wired in
        (S1.6+).
    """

    AGREEMENT_TOLERANCE = 0.15  # ±15 % band

    # ── POME conversion constants (matches the specialist factor block) ──
    _OPS_HR_PER_MONTH = 352.0
    _POME_PER_FFB = 0.65

    def __init__(
        self,
        *,
        enrichers: list[tuple[PublicRegistryEnricher, str | None]] | None = None,
        ops_hr_per_month: float | None = None,
        pome_per_ffb: float | None = None,
    ) -> None:
        self._enrichers = enrichers if enrichers is not None else _ENRICHERS
        self._ops_hr_per_month = (
            float(ops_hr_per_month) if ops_hr_per_month is not None
            else self.__class__._OPS_HR_PER_MONTH
        )
        self._pome_per_ffb = (
            float(pome_per_ffb) if pome_per_ffb is not None
            else self.__class__._POME_PER_FFB
        )

    @classmethod
    def from_country_pack(cls, pack: Any) -> RegistryFanOut:
        """Build a fan-out whose enricher list comes from the country pack.

        Each `RegistrySpec` in the pack maps to a known enricher class via
        `_ENRICHER_CLASSES`. Unknown enricher slugs are logged and skipped
        (so a pack referencing a future S2 enricher gracefully degrades).
        Per-enricher CSV path + match thresholds are passed at construction.

        POME conversion constants (`operating_hours_per_month`, `pome_per_ffb`)
        come from the pack's pome category — or fall back to the legacy
        352 / 0.65 if missing.
        """
        enrichers: list[tuple[PublicRegistryEnricher, str | None]] = []
        for reg_spec in pack.registries:
            cls_obj = _ENRICHER_CLASSES.get(reg_spec.enricher)
            if cls_obj is None:
                logger.warning(
                    "RegistryFanOut: country pack references unknown enricher %r — skipping",
                    reg_spec.enricher,
                )
                continue
            try:
                instance = cls_obj.from_registry_spec(reg_spec) \
                    if hasattr(cls_obj, "from_registry_spec") else cls_obj()
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "RegistryFanOut: could not construct %s from spec: %s",
                    reg_spec.id, exc,
                )
                continue
            # Category filter: single-category list (e.g. ['pome']) → that string;
            # multi-category (None) → None.
            cat_filter: str | None = None
            if reg_spec.categories and len(reg_spec.categories) == 1:
                cat_filter = reg_spec.categories[0]
            enrichers.append((instance, cat_filter))

        # POME conversion constants from the pack (AGENCYS registry block).
        ops_hr = None
        pome_factor = None
        pome_factors = pack.factors_for("pome") if "pome" in pack.categories else None
        if pome_factors is not None:
            tonnage_factors = pome_factors.tonnage_factors or {}
            default_proxy = pome_factors.default_operator_proxy or {}
            ops_hr = default_proxy.get("operating_hours_per_month")
            pome_factor = tonnage_factors.get("pome_t_per_t_ffb")
        return cls(
            enrichers=enrichers,
            ops_hr_per_month=ops_hr,
            pome_per_ffb=pome_factor,
        )

    def lookup(self, candidate: dict[str, Any]) -> FanOutVerdict:
        cat = (candidate.get("category") or candidate.get("optimizer_category") or "").strip().lower()
        # Filter enrichers by candidate category.
        runnable = [
            (enricher, source_tag(enricher))
            for enricher, cat_filter in self._enrichers
            if cat_filter is None or cat_filter == cat
        ]
        if not runnable:
            return FanOutVerdict(
                t_per_month=None,
                confidence=0.0,
                sources=(),
                hits=(),
                agreement_count=0,
                disagreement=False,
                median_t_per_month=None,
                citation=None,
            )

        hits: list[RegistryHit] = []
        with ThreadPoolExecutor(max_workers=len(runnable)) as pool:
            futures = {
                pool.submit(self._safe_lookup, enricher, candidate): name
                for enricher, name in runnable
            }
            for fut in as_completed(futures):
                name = futures[fut]
                try:
                    raw = fut.result()
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Registry %s lookup failed: %s", name, exc)
                    continue
                if not raw:
                    continue
                hits.append(self._normalize_hit(name, raw, category=cat))

        return self._validate(hits, category=cat)

    # ── Internals ──────────────────────────────────────────────────────────

    def _safe_lookup(
        self, enricher: PublicRegistryEnricher, candidate: dict[str, Any]
    ) -> dict[str, Any] | None:
        try:
            return enricher.lookup(candidate)
        except Exception as exc:  # noqa: BLE001
            logger.debug("enricher %s.lookup raised: %s", type(enricher).__name__, exc)
            return None

    def _normalize_hit(
        self, name: str, raw: dict[str, Any], *, category: str
    ) -> RegistryHit:
        ffb = raw.get("ffb_t_per_hour")
        cap_y = raw.get("capacity_t_per_year")
        est_m = raw.get("estimated_t_per_month")

        # Coerce to t/month using POME conversion when only FFB is present.
        t_per_month: float | None = None
        if est_m is not None:
            try:
                t_per_month = float(est_m)
            except (TypeError, ValueError):
                t_per_month = None
        if t_per_month is None and ffb is not None and category == "pome":
            try:
                t_per_month = float(ffb) * self._ops_hr_per_month * self._pome_per_ffb
            except (TypeError, ValueError):
                t_per_month = None
        if t_per_month is None and cap_y is not None:
            try:
                t_per_month = float(cap_y) / 12.0
            except (TypeError, ValueError):
                t_per_month = None

        # S2 — Surface any universal IDs the enricher emitted into the
        # `universal_ids` dict so the validator can use cross-ID
        # consensus (matching Q-number = agreement even if names diverge).
        universal_ids: dict[str, str] = {}
        for src_key, dst_key in (
            ("wikidata_qid",       "wikidata_qid"),
            ("opencorporates_id",  "opencorporates_id"),
            ("gleif_lei",          "gleif_lei"),
            ("ror_id",             "ror_id"),
        ):
            value = raw.get(src_key)
            if isinstance(value, str) and value:
                universal_ids[dst_key] = value

        return RegistryHit(
            source=name,
            raw=raw,
            ffb_t_per_hour=_safe_float(ffb),
            capacity_t_per_year=_safe_float(cap_y),
            estimated_t_per_month=t_per_month,
            match_method=str(raw.get("match_method") or "unknown"),
            cert_id=(
                raw.get("bodya_certification_id")
                or raw.get("bodyc_cert_id")
                or raw.get("bodyd_license_id")
                or raw.get("agencys_permit_id")
                or raw.get("license_id")
            ),
            universal_ids=universal_ids,
        )

    def _validate(
        self, hits: list[RegistryHit], *, category: str
    ) -> FanOutVerdict:
        # S2 — Universal ID consensus is computed across ALL hits
        # (even those without a tonnage), so a Wikidata-only hit still
        # contributes a Q-number even when it doesn't move the tonnage.
        unified_ids, id_agreement_count = self._consolidate_universal_ids(hits)

        valid = [h for h in hits if h.estimated_t_per_month is not None]
        if not valid:
            return FanOutVerdict(
                t_per_month=None,
                confidence=0.0,
                sources=tuple(h.source for h in hits),
                hits=tuple(hits),
                agreement_count=0,
                disagreement=False,
                median_t_per_month=None,
                citation=None,
                unified_ids=unified_ids,
                id_agreement_count=id_agreement_count,
            )

        values = [float(h.estimated_t_per_month) for h in valid]
        median = float(statistics.median(values))
        # Cluster hits within ±AGREEMENT_TOLERANCE of the median.
        agreement = [
            h for h, v in zip(valid, values)
            if abs(v - median) / max(median, 1e-9) <= self.AGREEMENT_TOLERANCE
        ]
        agreement_count = len(agreement)
        disagreement = bool(valid) and agreement_count < len(valid) and len(valid) >= 2

        # Confidence ladder:
        #   ≥2 sources agree within ±15 %  → 0.80 (multi-source validated)
        #   exactly 1 source               → 0.65 (single-registry Tier-2)
        #   N sources disagree             → 0.55 (median pick + LLM tiebreak)
        if agreement_count >= 2:
            confidence = 0.80
        elif len(valid) == 1:
            confidence = 0.65
        else:
            confidence = 0.55

        # Pick citation from the highest-confidence/closest hit.
        anchor_hit = min(
            agreement or valid,
            key=lambda h: abs(float(h.estimated_t_per_month) - median),
        )
        citation_parts = [str(h.raw.get("registry_source")) for h in (agreement or [anchor_hit])
                          if h.raw.get("registry_source")]
        if len(agreement) >= 2:
            citation = f"Multi-registry consensus: {' + '.join(citation_parts)}"
        else:
            citation = citation_parts[0] if citation_parts else None

        warnings: list[str] = []
        if disagreement:
            spread_min = min(values)
            spread_max = max(values)
            warnings.append(
                f"registry_disagreement: {len(valid)} sources span {spread_min:.0f}-{spread_max:.0f} t/month"
            )
        if len(valid) == 1:
            warnings.append("single_source: no cross-registry corroboration")

        # S2 — Universal-ID consensus bonus: when ≥ 2 hits share the
        # same Q-number (or LEI / OC-ID), bump confidence by +0.05
        # (capped at 0.95) — even if the tonnage values diverge,
        # cross-ID agreement is independent corroboration.
        if id_agreement_count >= 2 and not disagreement:
            confidence = min(0.95, confidence + 0.05)
            warnings.append(
                f"universal_id_consensus: {id_agreement_count} sources share IDs"
            )

        return FanOutVerdict(
            t_per_month=median,
            confidence=confidence,
            sources=tuple(h.source for h in valid),
            hits=tuple(hits),
            agreement_count=agreement_count,
            disagreement=disagreement,
            median_t_per_month=median,
            citation=citation,
            warnings=tuple(warnings),
            unified_ids=unified_ids,
            id_agreement_count=id_agreement_count,
        )

    def _consolidate_universal_ids(
        self, hits: list[RegistryHit],
    ) -> tuple[dict[str, str], int]:
        """Merge universal IDs across hits + count cross-source agreement.

        Returns (`unified_ids`, `id_agreement_count`).

        `unified_ids` is the union of every distinct ID the hits emitted
        (a `dict` so callers can persist them). `id_agreement_count` is
        the number of distinct hit-sources that contributed *any* ID
        which another hit-source also contributed (i.e. cross-source
        cross-ID agreement). When ≥ 2, the validator awards a confidence
        bonus.
        """
        unified: dict[str, str] = {}
        # Track which sources contributed each (key, value) pair.
        contributors_by_id: dict[tuple[str, str], set[str]] = {}
        for h in hits:
            for key, value in (h.universal_ids or {}).items():
                if not value:
                    continue
                # First-write-wins for the merged value (defensive — most
                # registries emit the same canonical form).
                unified.setdefault(key, value)
                contributors_by_id.setdefault((key, value), set()).add(h.source)
        # A `(key, value)` pair shared by ≥ 2 distinct sources is consensus.
        agreement_sources: set[str] = set()
        for (key, value), sources in contributors_by_id.items():
            if len(sources) >= 2:
                agreement_sources.update(sources)
        return unified, len(agreement_sources)


def source_tag(enricher: PublicRegistryEnricher) -> str:
    """Short, human-friendly source tag (e.g. 'bodyb', 'bodya', 'bodyc')."""
    name = type(enricher).__name__.lower()
    for tag in ("bodyb", "bodya", "bodyc", "bodyd", "agencys"):
        if name.startswith(tag):
            return tag
    return name.replace("enricher", "")


def _safe_float(v: Any) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


# Module-level singleton.
_fanout_singleton: RegistryFanOut | None = None


def get_registry_fanout() -> RegistryFanOut:
    global _fanout_singleton
    if _fanout_singleton is None:
        _fanout_singleton = RegistryFanOut()
    return _fanout_singleton
