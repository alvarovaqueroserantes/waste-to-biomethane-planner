"""H1.A — Retrieval Evaluator (CRAG-style).

Grades a web-evidence snippet against four categories so the qualify
path can branch:

    1. `contains_explicit_tonnage`  → fast path: regex extracts a number,
       LLM only confirms unit. Caller emits Tier-1 (web_evidence_cited).
    2. `contains_capacity_proxy`    → snippet has FFB throughput / mill
       class / capacity-MW for biogas / age-of-operation. LLM converts the
       proxy → tonnage using the specialist's factor block. Caller can
       still emit Tier-1 because the citation is sourced.
    3. `generic_listing`            → snippet is a Google-Maps card or a
       directory entry with no numerical signal. Trigger active re-search
       (H1.B). On miss, fall through to specialist factor scaling (Tier-3).
    4. `noise`                      → snippet is irrelevant (different
       business, unrelated text). Skip LLM call entirely; go to specialist.

The evaluator is deterministic and CPU-only — no LLM call required —
which keeps it inside the gpt-4.1-nano TPM budget. It can be wrapped by
a small-model verifier in the future if regex precision proves too low.

Reference: CRAG (arXiv:2401.15884) — Yan et al. 2024.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from src.agentic_layer.specialists._base import (
    _VOLUME_REGEX,
    _VOLUME_SHORTHAND_REGEX,
    _UNIT_TO_MULTIPLIER,
)
from src.config.logger import get_logger

logger = get_logger("RetrievalEvaluator")


class EvidenceGrade(str, Enum):
    """CRAG-style retrieval grade for a single snippet or merged blob."""
    CONTAINS_EXPLICIT_TONNAGE = "contains_explicit_tonnage"
    CONTAINS_CAPACITY_PROXY   = "contains_capacity_proxy"
    GENERIC_LISTING           = "generic_listing"
    NOISE                     = "noise"


# ── Per-category capacity-proxy patterns ────────────────────────────────────

# POME (palm-oil mill effluent) — FFB throughput is the gold-standard proxy.
_POME_PROXY_REGEX = re.compile(
    r"""
    (?P<value>\d{1,3}(?:[,\d]{0,5})?(?:\.\d+)?)
    \s*
    (?:t(?:onnes?|ons?)?|metric\stonnes?)
    \s*
    (?:of\s+\w+\s*)?
    (?:FFB|fresh\s+fruit\s+bunch(?:es)?)?
    \s*
    (?:per|/|a)?\s*
    (?P<unit>hour|hr|h|day|d)\b
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Biogas / power-plant capacity (MW) — convertible to FFB throughput via published
# rules of thumb: 1 MW biogas ≈ 6,500 m³/day biogas ≈ 45 t POME/hr feedstock.
_BIOGAS_MW_REGEX = re.compile(
    r"""
    (?P<value>\d{1,3}(?:\.\d+)?)
    \s*
    (?P<unit>MW|MWh|megawatt(?:s)?|kW|kilowatt(?:s)?)
    \b
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Bird capacity (poultry) — house-size or flock-size proxy.
_BIRD_REGEX = re.compile(
    r"""
    (?P<value>\d{1,3}(?:,\d{3})*(?:\.\d+)?)
    \s*
    (?P<unit>birds?|broilers?|layers?|chickens?|head\sof\spoultry)
    \b
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Cattle / dairy / livestock count.
_LIVESTOCK_REGEX = re.compile(
    r"""
    (?P<value>\d{1,3}(?:,\d{3})*(?:\.\d+)?)
    \s*
    (?P<unit>head\sof\scattle|dairy\scows?|cattle|cows?|pigs?|swine)
    \b
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Production volume (litres / m³ / kL) — common in dairy, brewery, beverage.
_LIQUID_VOLUME_REGEX = re.compile(
    r"""
    (?P<value>\d{1,3}(?:[,\d]{0,9})?(?:\.\d+)?)
    \s*
    (?P<unit>kL|kilolit(?:res?|ers?)|m3|cubic\smet(?:res?|ers?)|lit(?:res?|ers?)\sof)
    \b
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Snippet-level "noise" indicators — when present in dominance, downgrade.
_NOISE_INDICATORS = (
    re.compile(r"\b(?:cookie|privacy\s+policy|terms\s+of\s+service)\b", re.IGNORECASE),
    re.compile(r"\b(?:404|page\s+not\s+found|access\s+denied)\b", re.IGNORECASE),
    re.compile(r"\b(?:lorem\s+ipsum)\b", re.IGNORECASE),
)

# Generic-listing indicators — Google-Maps card, directory pages.
_LISTING_INDICATORS = (
    re.compile(r"\bGoogle\s+Maps\b", re.IGNORECASE),
    re.compile(r"\bdirections?\b", re.IGNORECASE),
    re.compile(r"\b(?:rating|reviews?|stars)\b", re.IGNORECASE),
    re.compile(r"\b(?:phone|telephone|fax|address)\s*:", re.IGNORECASE),
)


@dataclass(frozen=True)
class EvidenceVerdict:
    """Output of the retrieval evaluator. Carries enough context that the
    downstream LLM/specialist can act without re-scanning the blob."""
    grade: EvidenceGrade
    confidence: float                       # 0..1
    extracted_t_per_month: float | None     # populated when grade=CONTAINS_EXPLICIT_TONNAGE
    extracted_proxy: dict[str, Any] | None  # populated when grade=CONTAINS_CAPACITY_PROXY
    citation_url: str | None
    citation_snippet: str | None
    reasoning: str
    warnings: tuple[str, ...] = field(default_factory=tuple)


class RetrievalEvaluator:
    """CRAG-style retrieval evaluator.

    Stateless. Subclass `evaluate(blob, *, category, candidate)` returns
    the verdict in O(len(blob)) regex scans plus a small amount of
    bookkeeping. No LLM call is required — the upstream qualify path may
    invoke an LLM to *act on* the verdict, but the grade itself is
    deterministic so it stays cheap.
    """

    NOISE_DENSITY_THRESHOLD = 2  # ≥2 noise patterns → call it noise
    LISTING_DENSITY_THRESHOLD = 2

    def evaluate(
        self,
        blob: str | None,
        *,
        category: str | None = None,
        candidate: dict[str, Any] | None = None,
    ) -> EvidenceVerdict:
        if not blob or not blob.strip():
            return EvidenceVerdict(
                grade=EvidenceGrade.NOISE,
                confidence=1.0,
                extracted_t_per_month=None,
                extracted_proxy=None,
                citation_url=None,
                citation_snippet=None,
                reasoning="empty or missing evidence blob",
            )

        # Trim to a sane scan window so we don't run regex on a 100KB blob.
        sample = blob[:8000]

        # 1. Explicit tonnage in any unit (highest precedence).
        verdict = self._scan_explicit_tonnage(sample)
        if verdict is not None:
            return verdict

        # 1b. Multilingual fallback (S3.5) — when the English regex
        # missed, scan in every non-English language declared in
        # `config/multilingual/unit_synonyms.yaml`. Lets a Spanish /
        # Mandarin / CountryB / Arabic snippet produce a Tier-1
        # verdict the same way an English one does.
        verdict = self._scan_multilingual_tonnage(sample)
        if verdict is not None:
            return verdict

        # 2. Category-specific capacity proxies.
        cat = (category or "").strip().lower()
        proxy = self._scan_category_proxy(sample, category=cat)
        if proxy is not None:
            return proxy

        # 3. Noise vs generic-listing classification.
        noise_hits = sum(1 for r in _NOISE_INDICATORS if r.search(sample))
        if noise_hits >= self.NOISE_DENSITY_THRESHOLD:
            return EvidenceVerdict(
                grade=EvidenceGrade.NOISE,
                confidence=min(0.4 + 0.2 * noise_hits, 0.9),
                extracted_t_per_month=None,
                extracted_proxy=None,
                citation_url=None,
                citation_snippet=None,
                reasoning=f"{noise_hits} noise indicators (cookie/404/lorem) dominate the blob",
            )

        listing_hits = sum(1 for r in _LISTING_INDICATORS if r.search(sample))
        if listing_hits >= self.LISTING_DENSITY_THRESHOLD:
            return EvidenceVerdict(
                grade=EvidenceGrade.GENERIC_LISTING,
                confidence=min(0.5 + 0.15 * listing_hits, 0.95),
                extracted_t_per_month=None,
                extracted_proxy=None,
                citation_url=self._extract_first_url(sample),
                citation_snippet=sample[:240],
                reasoning=(
                    f"{listing_hits} directory/listing indicators (rating, "
                    "address, directions) suggest a Google-Maps card — no "
                    "extractable capacity proxy in this snippet"
                ),
            )

        # 4. Default — generic listing with no strong signal.
        return EvidenceVerdict(
            grade=EvidenceGrade.GENERIC_LISTING,
            confidence=0.4,
            extracted_t_per_month=None,
            extracted_proxy=None,
            citation_url=self._extract_first_url(sample),
            citation_snippet=sample[:240],
            reasoning="no explicit tonnage and no category proxy detected",
        )

    # ── Scanners ──────────────────────────────────────────────────────────

    def _scan_multilingual_tonnage(self, blob: str) -> EvidenceVerdict | None:
        """S3.5 — Fallback multilingual scan.

        Returns the first plausible hit across non-English languages.
        Output mirrors `_scan_explicit_tonnage` for downstream parity.
        """
        try:
            from src.agentic_layer.services.multilingual_unit_extractor import scan
        except ImportError:
            return None
        try:
            hits = scan(blob, skip_english=True)
        except Exception:  # noqa: BLE001
            return None
        if not hits:
            return None
        hit = hits[0]
        ctx_start = max(0, hit.span[0] - 80)
        ctx_end = min(len(blob), hit.span[1] + 80)
        return EvidenceVerdict(
            grade=EvidenceGrade.CONTAINS_EXPLICIT_TONNAGE,
            confidence=0.85,
            extracted_t_per_month=hit.t_per_month,
            extracted_proxy=None,
            citation_url=self._extract_url_near(blob, hit.span[0]),
            citation_snippet=blob[ctx_start:ctx_end].strip(),
            reasoning=(
                f"multilingual regex ({hit.iso_639_1}) matched "
                f"{hit.raw_match!r} → {hit.t_per_month:.0f} t/month "
                f"(unit={hit.time_unit})"
            ),
        )

    def _scan_explicit_tonnage(self, blob: str) -> EvidenceVerdict | None:
        for regex in (_VOLUME_REGEX, _VOLUME_SHORTHAND_REGEX):
            match = regex.search(blob)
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
            # Sanity floor — refuse 0 t/month or wildly malformed values.
            if t_per_month <= 0 or t_per_month > 1_000_000:
                continue
            ctx_start = max(0, match.start() - 80)
            ctx_end = min(len(blob), match.end() + 80)
            return EvidenceVerdict(
                grade=EvidenceGrade.CONTAINS_EXPLICIT_TONNAGE,
                confidence=0.90,
                extracted_t_per_month=t_per_month,
                extracted_proxy=None,
                citation_url=self._extract_url_near(blob, match.start()),
                citation_snippet=blob[ctx_start:ctx_end].strip(),
                reasoning=(
                    f"regex matched '{match.group(0)}' → {t_per_month:.0f} t/month "
                    f"(unit={unit}, multiplier={multiplier})"
                ),
            )
        return None

    def _scan_category_proxy(
        self, blob: str, *, category: str
    ) -> EvidenceVerdict | None:
        # POME — FFB throughput is the canonical proxy.
        if category == "pome":
            m = _POME_PROXY_REGEX.search(blob)
            if m:
                raw = m.group("value").replace(",", "")
                try:
                    val = float(raw)
                except ValueError:
                    return None
                unit = m.group("unit").lower()
                if unit in {"hour", "hr", "h"}:
                    ffb_t_per_hour = val
                    method = f"FFB throughput {val} t/hr (direct mill rating)"
                elif unit in {"day", "d"}:
                    # day → /hr assuming 16-hr standard mill operating window
                    ffb_t_per_hour = val / 16.0
                    method = f"{val} t FFB/day ÷ 16 hr standard window → {ffb_t_per_hour:.1f} t/hr"
                else:
                    return None
                ctx_start = max(0, m.start() - 80)
                ctx_end = min(len(blob), m.end() + 80)
                return EvidenceVerdict(
                    grade=EvidenceGrade.CONTAINS_CAPACITY_PROXY,
                    confidence=0.75,
                    extracted_t_per_month=None,
                    extracted_proxy={
                        "ffb_t_per_hour": ffb_t_per_hour,
                        "operating_hours_per_month": 352,
                        "method": method,
                    },
                    citation_url=self._extract_url_near(blob, m.start()),
                    citation_snippet=blob[ctx_start:ctx_end].strip(),
                    reasoning=f"POME FFB-throughput proxy: {method}",
                )

            # Biogas-MW proxy → infer feedstock POME via 1 MW ≈ 45 t POME/hr rule
            m = _BIOGAS_MW_REGEX.search(blob)
            if m:
                try:
                    mw = float(m.group("value"))
                except ValueError:
                    return None
                unit = m.group("unit").lower()
                if unit.startswith("kw") or "kilowatt" in unit:
                    mw /= 1000.0
                if not (0.1 <= mw <= 50.0):
                    return None
                # Calibrated against peer companies operational data: each MW of POME
                # biogas capacity corresponds to ≈ 30 t FFB/hr of upstream mill
                # throughput (typical CountryA medium-large mill). Refs:
                # Peer A Sustainability Report 2023 (9 biogas plants × ~1-2 MW),
                # Peer B Annual Report 2023 (28 biogas plants × ~1-3 MW).
                ffb_per_mw = 30.0
                ffb_t_per_hour = mw * ffb_per_mw
                ctx_start = max(0, m.start() - 80)
                ctx_end = min(len(blob), m.end() + 80)
                return EvidenceVerdict(
                    grade=EvidenceGrade.CONTAINS_CAPACITY_PROXY,
                    confidence=0.65,
                    extracted_t_per_month=None,
                    extracted_proxy={
                        "ffb_t_per_hour": ffb_t_per_hour,
                        "operating_hours_per_month": 352,
                        "method": (
                            f"{mw:.1f} MW biogas × {ffb_per_mw} t FFB/hr per MW "
                            f"(peer companies operational rule) → {ffb_t_per_hour:.0f} t FFB/hr equivalent"
                        ),
                    },
                    citation_url=self._extract_url_near(blob, m.start()),
                    citation_snippet=blob[ctx_start:ctx_end].strip(),
                    reasoning=(
                        f"biogas-MW capacity proxy: {mw:.2f} MW → "
                        f"{ffb_t_per_hour:.0f} t FFB/hr feedstock equivalent"
                    ),
                )

        # Poultry — bird-count proxy.
        if category == "poultry":
            m = _BIRD_REGEX.search(blob)
            if m:
                raw = m.group("value").replace(",", "")
                try:
                    birds = float(raw)
                except ValueError:
                    return None
                unit = m.group("unit").lower()
                if not (100 <= birds <= 5_000_000):
                    return None
                bird_kind = "broiler" if "broil" in unit else (
                    "layer" if "layer" in unit else "broiler"  # default broiler
                )
                ctx_start = max(0, m.start() - 80)
                ctx_end = min(len(blob), m.end() + 80)
                return EvidenceVerdict(
                    grade=EvidenceGrade.CONTAINS_CAPACITY_PROXY,
                    confidence=0.72,
                    extracted_t_per_month=None,
                    extracted_proxy={
                        "bird_count": birds,
                        "bird_kind": bird_kind,
                        "method": f"{birds:,.0f} {bird_kind} flock proxy",
                    },
                    citation_url=self._extract_url_near(blob, m.start()),
                    citation_snippet=blob[ctx_start:ctx_end].strip(),
                    reasoning=f"poultry bird-count proxy: {birds:,.0f} {bird_kind}",
                )

        # Agro-industrial — multi-pattern (livestock, liquid volume).
        if category == "agro_industrial":
            m = _LIVESTOCK_REGEX.search(blob)
            if m:
                raw = m.group("value").replace(",", "")
                try:
                    count = float(raw)
                except ValueError:
                    return None
                ctx_start = max(0, m.start() - 80)
                ctx_end = min(len(blob), m.end() + 80)
                return EvidenceVerdict(
                    grade=EvidenceGrade.CONTAINS_CAPACITY_PROXY,
                    confidence=0.70,
                    extracted_t_per_month=None,
                    extracted_proxy={
                        "livestock_count": count,
                        "subtype": "slaughterhouse_or_dairy",
                        "method": f"{count:,.0f} head livestock proxy",
                    },
                    citation_url=self._extract_url_near(blob, m.start()),
                    citation_snippet=blob[ctx_start:ctx_end].strip(),
                    reasoning=f"livestock-count proxy: {count:,.0f} head",
                )

            m = _LIQUID_VOLUME_REGEX.search(blob)
            if m:
                ctx_start = max(0, m.start() - 80)
                ctx_end = min(len(blob), m.end() + 80)
                return EvidenceVerdict(
                    grade=EvidenceGrade.CONTAINS_CAPACITY_PROXY,
                    confidence=0.55,
                    extracted_t_per_month=None,
                    extracted_proxy={
                        "raw_match": m.group(0),
                        "method": "liquid-volume proxy — caller must convert",
                    },
                    citation_url=self._extract_url_near(blob, m.start()),
                    citation_snippet=blob[ctx_start:ctx_end].strip(),
                    reasoning=f"liquid-volume proxy detected: {m.group(0)}",
                )

        return None

    # ── Utilities ─────────────────────────────────────────────────────────

    _URL_REGEX = re.compile(r"https?://\S+")
    _TRAILING_PUNCT = ").,;:]>\"'"

    def _clean_url(self, url: str) -> str:
        out = url
        while out and out[-1] in self._TRAILING_PUNCT:
            out = out[:-1]
        return out

    def _extract_first_url(self, blob: str) -> str | None:
        m = self._URL_REGEX.search(blob)
        return self._clean_url(m.group(0)) if m else None

    def _extract_url_near(self, blob: str, position: int) -> str | None:
        """Find the URL closest to the regex hit (look back then forward)."""
        # Look back from `position` for the nearest "URL:" marker / http(s) link.
        window_start = max(0, position - 600)
        prefix = blob[window_start:position]
        # Scan back for last URL pattern in prefix.
        candidates = list(self._URL_REGEX.finditer(prefix))
        if candidates:
            return self._clean_url(candidates[-1].group(0))
        # Fall through to first URL after position.
        suffix = blob[position : position + 600]
        m = self._URL_REGEX.search(suffix)
        return self._clean_url(m.group(0)) if m else None


# Module-level singleton — stateless so safe to reuse.
_evaluator_singleton: RetrievalEvaluator | None = None


def get_retrieval_evaluator() -> RetrievalEvaluator:
    global _evaluator_singleton
    if _evaluator_singleton is None:
        _evaluator_singleton = RetrievalEvaluator()
    return _evaluator_singleton
