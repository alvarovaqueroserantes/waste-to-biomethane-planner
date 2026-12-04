"""W14 — Tamil + Hindi polyglot secondary-language hints."""
from __future__ import annotations

import pytest

from src.agentic_layer.services.polyglot_sourcing import (
    _COUNTRY_LANGUAGE_HINTS,
    get_secondary_languages,
)


def test_countrya_secondary_languages_include_zh_ta_hi():
    secondaries = get_secondary_languages("MY")
    langs = [lang for lang, _, _ in secondaries]
    assert "zh" in langs
    assert "ta" in langs
    assert "hi" in langs


def test_countrya_shares_sum_below_100_percent():
    """Primary (Malay) is in _COUNTRY_LANGUAGE_HINTS; secondaries should
    represent additional demographic groups."""
    secondaries = get_secondary_languages("MY")
    total = sum(share for _, _, share in secondaries)
    assert total < 1.0  # not a full distribution; only secondary shares


def test_countryc_includes_three_secondaries():
    s = get_secondary_languages("SG")
    assert len(s) >= 3
    langs = [l for l, _, _ in s]
    assert "ta" in langs


def test_india_has_hindi_first():
    s = get_secondary_languages("IN")
    assert s[0][0] == "hi"


def test_unknown_country_returns_empty():
    assert get_secondary_languages("ZZ") == []


def test_none_input_returns_empty():
    assert get_secondary_languages(None) == []


def test_primary_language_hints_still_intact():
    """Backwards compat: the primary _COUNTRY_LANGUAGE_HINTS map is unchanged."""
    assert _COUNTRY_LANGUAGE_HINTS["MY"] == ("ms", "Bahasa Melayu")
    assert _COUNTRY_LANGUAGE_HINTS["SG"] == ("en", "English")
    assert _COUNTRY_LANGUAGE_HINTS["IN"] == ("en", "English")


# ── Corpus content already has ta/hi (from W2) ─────────────────────────────

def test_corpus_pome_has_tamil_and_hindi():
    from src.agentic_layer.config.keyword_corpus import get_queries

    ta_queries = get_queries("pome", lang="ta")
    hi_queries = get_queries("pome", lang="hi")
    assert len(ta_queries) > 0
    assert len(hi_queries) > 0


def test_corpus_food_waste_has_tamil_and_hindi():
    from src.agentic_layer.config.keyword_corpus import get_queries

    assert len(get_queries("food_waste", lang="ta")) > 0
    assert len(get_queries("food_waste", lang="hi")) > 0
