"""Specialist routing — category → SpecialistAgent instance (memoised)."""
from __future__ import annotations

import re
from functools import cache

from src.agentic_layer.specialists._base import SpecialistAgent

KNOWN_SPECIALIST_CATEGORIES: tuple[str, ...] = (
    "pome",
    "poultry",
    "food_waste",
    "municipal_organic",
    "agro_industrial",
    "horeca_basin",
)


# ─── P9 · A1 ─────────────────────────────────────────────────────────────────
# When a category sits at strict-zero quota, the strict-quota filter alone
# is not enough: upstream classifiers can mis-label palm mills as
# `agro_industrial` (the closest non-zero category) and bypass the filter.
# Run 20260530T221941Z shipped 11 palm-named mills under `agro_industrial`
# despite POME=0. The platform now drops any candidate whose name matches
# the exclusion regex for an excluded category, *regardless* of what
# `optimizer_category` upstream assigned. Tokens are intentionally broad
# (English + Malay) so name-based leaks like "Kilang Sawit" or "Reban
# Ayam" are caught even when the LLM categoriser routes them elsewhere.

EXCLUSION_NAME_PATTERNS: dict[str, re.Pattern[str]] = {
    "pome": re.compile(
        r"\b(palm|sawit|kilang\s*sawit|oil\s*palm|ffb|cpo|bodyb|bodya|"
        r"palm\s*oil\s*mill|kelapa\s*sawit|fruit\s*bunch)\b",
        re.IGNORECASE,
    ),
    "poultry": re.compile(
        r"\b(poultry|chicken|ayam|broiler|layer\s*farm|reban|telur|"
        r"egg\s*farm|hatchery|kalkun|turkey\s*farm)\b",
        re.IGNORECASE,
    ),
}


def name_matches_excluded_category(
    candidate_name: str, excluded_category: str
) -> bool:
    """Return True if ``candidate_name`` belongs to an excluded category
    based on its tokens.

    Used by ``site_scout_agent._filter_strict_zero_quota`` as a name-based
    second pass on top of the `optimizer_category` field check, so a
    palm mill labelled `agro_industrial` upstream is still excluded
    when POME quota is zero.
    """
    pattern = EXCLUSION_NAME_PATTERNS.get((excluded_category or "").strip().lower())
    if pattern is None:
        return False
    return bool(pattern.search(candidate_name or ""))


@cache
def get_specialist_for(optimizer_category: str | None) -> SpecialistAgent | None:
    """Return the matching specialist for ``optimizer_category`` or None
    when no specialist owns this category (the legacy LLM rubric stays in
    control in that case)."""
    if not optimizer_category:
        return None
    key = optimizer_category.strip().lower()
    # Imports are local to avoid a heavy import chain at package load
    if key == "pome":
        from src.agentic_layer.specialists.pome_specialist import PomeSpecialist
        return PomeSpecialist()
    if key == "poultry":
        from src.agentic_layer.specialists.poultry_specialist import PoultrySpecialist
        return PoultrySpecialist()
    if key == "food_waste":
        from src.agentic_layer.specialists.food_waste_specialist import FoodWasteSpecialist
        return FoodWasteSpecialist()
    if key == "municipal_organic":
        from src.agentic_layer.specialists.municipal_organic_specialist import (
            MunicipalOrganicSpecialist,
        )
        return MunicipalOrganicSpecialist()
    if key == "agro_industrial":
        from src.agentic_layer.specialists.agro_industrial_specialist import (
            AgroIndustrialSpecialist,
        )
        return AgroIndustrialSpecialist()
    if key == "horeca_basin":
        from src.agentic_layer.specialists.horeca_basin_specialist import (
            HorecaBasinSpecialist,
        )
        return HorecaBasinSpecialist()
    # A3 — a dynamically-generated expert: a generated corpus pack exists for
    # this category, so bind the config-driven GenericFeedstockSpecialist.
    if _is_generated_category(key):
        from src.agentic_layer.specialists._generic_specialist import (
            GenericFeedstockSpecialist,
        )
        return GenericFeedstockSpecialist(key)
    return None


def _is_generated_category(key: str) -> bool:
    """True if `key` is backed by an A3 generated corpus pack (``generated: true``)."""
    try:
        from src.agentic_layer.config.keyword_corpus import load_corpus

        corpus = load_corpus().get(key)
        return bool(corpus and corpus.raw.get("generated"))
    except Exception:  # noqa: BLE001 — corpus issues must not break resolution
        return False


def supported_feedstock_categories() -> tuple[str, ...]:
    """All categories with a working specialist: the hand-written ones plus any
    A3 generated experts currently on disk."""
    generated: list[str] = []
    try:
        from src.agentic_layer.config.keyword_corpus import load_corpus

        for cat, corpus in load_corpus().categories.items():
            if corpus.raw.get("generated") and cat not in KNOWN_SPECIALIST_CATEGORIES:
                generated.append(cat)
    except Exception:  # noqa: BLE001
        pass
    return KNOWN_SPECIALIST_CATEGORIES + tuple(sorted(generated))


def is_supported_feedstock(category: str | None) -> bool:
    return bool(category) and category.strip().lower() in supported_feedstock_categories()


def reset_factory_cache() -> None:
    """Test helper — clear the memoised specialist instances so tests can
    re-load after editing corpus YAMLs."""
    get_specialist_for.cache_clear()
