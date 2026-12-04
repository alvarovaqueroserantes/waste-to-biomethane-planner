"""Specialist-agent base class + tonnage verdict types.

The contract every specialist follows is `estimate_tonnage(candidate, *,
evidence_items, llm_verdict) -> TonnageVerdict`. The verdict carries the
estimated tonnes/month, the resolution tier, a confidence band, and a
citation — enough to reproduce the number from cold (no hidden state).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from src.agentic_layer.config.keyword_corpus import load_corpus
from src.config.logger import get_logger

logger = get_logger("SpecialistAgent")


# ── Tonnage resolution tiers (in priority order) ────────────────────────────

class TonnageTier(str, Enum):
    """Resolution tier for a tonnage estimate. Higher tier (lower string
    distance to `web_evidence_cited`) implies stronger provenance."""

    WEB_EVIDENCE_CITED       = "web_evidence_cited"
    INVENTORY_VOLUME_TPD     = "inventory_volume_tpd"
    PUBLIC_REGISTRY_LOOKUP   = "public_registry_lookup"
    # H3.A — Sentinel-2 derived size proxy. Sits between registry lookup
    # (which has direct numerical sourcing) and industry-code inference
    # (which uses NACE/SIC code × size proxy).
    SATELLITE_SIZE_PROXY     = "satellite_size_proxy"
    INDUSTRY_CODE_INFERRED   = "industry_code_inferred"
    SCALED_ESTIMATE          = "scaled_estimate"
    DENSITY_MODEL            = "density_model"
    NO_INFO_EXTRACTED        = "no_info_extracted"


# Tiers that the specialist may OVERRIDE on a candidate (others are
# considered already-resolved with stronger provenance).
OVERRIDEABLE_TIERS: frozenset[str] = frozenset({
    TonnageTier.NO_INFO_EXTRACTED.value,
    TonnageTier.SCALED_ESTIMATE.value,
    # Note: industry_code_inferred is overrideable IF the specialist can
    # produce a registry-backed estimate; the specialist itself decides.
})


@dataclass(frozen=True)
class TonnageVerdict:
    """Output of a specialist's `estimate_tonnage` call.

    `estimated_t_per_month` is None when the specialist couldn't resolve
    the candidate at any tier (in which case `tier == NO_INFO_EXTRACTED`).

    P8 — adds two narrative fields the qualify path surfaces directly
    onto the candidate's ``reasoning`` so the audit log stops looking
    "deterministic": ``reasoning`` (rich McKinsey-style brief) and
    ``provenance_trail`` (ordered list of {step, source, detail} dicts
    describing every signal the verdict consumed).
    """
    estimated_t_per_month: float | None
    tier: TonnageTier
    confidence: float
    citation: str | None
    method_detail: str
    inputs: dict[str, Any] = field(default_factory=dict)
    factor_block: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    # P8 — narrative outputs used by `_apply_specialist_override` to
    # replace (not append) the candidate's reasoning when the specialist
    # produces a meaningful brief.
    reasoning: str = ""
    provenance_trail: tuple[dict[str, Any], ...] = ()

    def to_audit_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier.value,
            "estimated_t_per_month": (
                round(float(self.estimated_t_per_month), 1)
                if self.estimated_t_per_month is not None
                else None
            ),
            "confidence": round(float(self.confidence), 3),
            "citation": self.citation,
            "method_detail": self.method_detail,
            "inputs": self.inputs,
            "factor_block": self.factor_block,
            "warnings": list(self.warnings),
            "reasoning": self.reasoning,
            "provenance_trail": [dict(step) for step in self.provenance_trail],
        }


# ── Regex patterns for Tier-1 evidence scanning ─────────────────────────────

# Matches "X t/day", "X tonnes/month", "X tons per year", "X tpd", etc.
# Captures the numeric value and the time unit. Tolerates commas, decimals,
# spaces and a few unit abbreviations.
_VOLUME_REGEX = re.compile(
    r"""
    (?P<value>\d{1,3}(?:[,\d]{0,9})?(?:\.\d+)?)        # 1 — 999,999,999.99
    \s*
    (?:tonnes?|tons?|metric\stons?|t)\b                # tonne / tonnes / ton / tons / metric tons / t
    (?:\s+of\s+\w+(?:\s+\w+){0,3})?                    # optional "of <substance>"  (up to 4 tokens)
    \s*
    (?:per|/|a)?\s*
    (?P<unit>day|d|month|mo|year|yr|annum|a)\b         # time unit
    """,
    re.IGNORECASE | re.VERBOSE,
)

# "X tpd" / "X tpm" / "X tpy" shorthand
_VOLUME_SHORTHAND_REGEX = re.compile(
    r"\b(?P<value>\d{1,3}(?:[,\d]{0,9})?(?:\.\d+)?)\s*(?P<unit>tpd|tpm|tpy)\b",
    re.IGNORECASE,
)

_UNIT_TO_MULTIPLIER = {
    # → tonnes/month
    "day":   30.0,
    "d":     30.0,
    "month": 1.0,
    "mo":    1.0,
    "year":  1.0 / 12.0,
    "yr":    1.0 / 12.0,
    "annum": 1.0 / 12.0,
    "a":     1.0 / 12.0,
    "tpd":   30.0,
    "tpm":   1.0,
    "tpy":   1.0 / 12.0,
}


def scan_evidence_for_explicit_volume(
    evidence_items: list[dict[str, Any]] | None,
) -> tuple[float | None, str | None]:
    """Tier-1 regex scan over a list of evidence items. Returns
    ``(t_per_month, citation)`` for the first item whose ``snippet`` carries an
    explicit volume (e.g. "40 t/day"), else ``(None, None)``.

    Module-level so callers outside the specialist (e.g. the Google Place
    Details enricher) can reuse the *same* extraction rules instead of
    duplicating the regexes. Each evidence item is a dict with at least
    ``snippet`` and optionally ``url`` / ``source``.
    """
    if not evidence_items:
        return None, None
    for item in evidence_items:
        snippet = str(item.get("snippet") or "")
        if not snippet:
            continue
        match = _VOLUME_REGEX.search(snippet) or _VOLUME_SHORTHAND_REGEX.search(snippet)
        if not match:
            continue
        raw_value = match.group("value").replace(",", "")
        try:
            value = float(raw_value)
        except ValueError:
            continue
        unit = match.group("unit").lower()
        multiplier = _UNIT_TO_MULTIPLIER.get(unit)
        if multiplier is None:
            continue
        t_per_month = value * multiplier
        citation = (
            str(item.get("url") or "").strip()
            or f"evidence[{item.get('source', '?')}]:{snippet[:120]}"
        )
        return t_per_month, citation
    return None, None


# ── Base class ──────────────────────────────────────────────────────────────

class SpecialistAgent:
    """Abstract base. Subclasses set ``optimizer_category`` and implement
    ``estimate_tonnage``. The base provides shared helpers: corpus loading,
    constitutional clamping, evidence regex scanning."""

    optimizer_category: str = ""

    # ── Public surface ─────────────────────────────────────────────────

    def estimate_tonnage(
        self,
        candidate: dict[str, Any],
        *,
        evidence_items: list[dict[str, Any]] | None = None,
        llm_verdict: dict[str, Any] | None = None,
    ) -> TonnageVerdict:
        raise NotImplementedError(
            f"{type(self).__name__} must implement estimate_tonnage()"
        )

    # ── Shared helpers ─────────────────────────────────────────────────

    def _load_corpus_block(self) -> dict[str, Any]:
        """Return the corpus YAML payload for this specialist's category.

        Falls back to an empty dict if the corpus doesn't know the
        category (specialist still emits NO_INFO_EXTRACTED in that case).
        """
        corp = load_corpus().get(self.optimizer_category)
        if corp is None:
            return {}
        return corp.raw

    def _factor_block(self) -> dict[str, Any]:
        return self._load_corpus_block().get("tonnage_factors", {}) or {}

    def _operator_proxy_block(self) -> dict[str, Any]:
        return self._load_corpus_block().get("default_operator_proxy", {}) or {}

    def _constitutional_bound_block(self) -> dict[str, Any]:
        return self._load_corpus_block().get("constitutional_bound", {}) or {}

    def _constitutional_clamp(self, value: float) -> tuple[float, list[str]]:
        """Clamp an estimate to the per-category band. Returns the clamped
        value plus any warnings if a clamp happened. The full
        Constitutional Critic still runs downstream — this helper just
        ensures the specialist never proposes a wildly out-of-band number."""
        block = self._constitutional_bound_block()
        warnings: list[str] = []
        clamped = float(value)
        lo = block.get("tonnage_t_per_month_min")
        hi = block.get("tonnage_t_per_month_max")
        if lo is not None and clamped < float(lo):
            warnings.append(
                f"specialist_clamp_floor: {clamped:.0f} → {float(lo):.0f}"
            )
            clamped = float(lo)
        if hi is not None and clamped > float(hi):
            warnings.append(
                f"specialist_clamp_ceiling: {clamped:.0f} → {float(hi):.0f}"
            )
            clamped = float(hi)
        return clamped, warnings

    def _scan_evidence_for_explicit_volume(
        self, evidence_items: list[dict[str, Any]] | None,
    ) -> tuple[float | None, str | None]:
        """Tier-1 regex scan. Returns (t_per_month, citation_url|None)
        or (None, None) if nothing matched. Delegates to the module-level
        :func:`scan_evidence_for_explicit_volume` so external callers share
        the exact same extraction rules."""
        return scan_evidence_for_explicit_volume(evidence_items)
