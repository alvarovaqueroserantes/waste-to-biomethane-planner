"""Per-category specialist-agent layer for the WTB feedstock pipeline.

Each specialist estimates `estimated_waste_tons_monthly` for candidates in
its category using a 4-tier resolution ladder:

1. Web-evidence cited (regex-match `X t/day|month|year` in evidence snippets)
2. Public-registry lookup (BODYB, DVS, AgencyH — when an enricher matches)
3. Scaled-estimate fallback (corpus YAML `tonnage_factors` × `default_operator_proxy`)
4. No-info-extracted (returns None — the legacy LLM rubric path stays in control)

Specialists plug into the existing `_qualify_candidate` flow as a post-LLM
hook: when the LLM returns `tonnage_source ∈ {no_info_extracted, scaled_estimate}`,
the matching specialist re-estimates and overrides with sourced citations.
"""
from __future__ import annotations

from src.agentic_layer.specialists._base import (
    SpecialistAgent,
    TonnageTier,
    TonnageVerdict,
)
from src.agentic_layer.specialists._factory import (
    EXCLUSION_NAME_PATTERNS,
    KNOWN_SPECIALIST_CATEGORIES,
    get_specialist_for,
    name_matches_excluded_category,
)

__all__ = [
    "SpecialistAgent",
    "TonnageTier",
    "TonnageVerdict",
    "get_specialist_for",
    "KNOWN_SPECIALIST_CATEGORIES",
    "EXCLUSION_NAME_PATTERNS",
    "name_matches_excluded_category",
]
