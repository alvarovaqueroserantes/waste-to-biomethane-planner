"""Tests for the H1.B/C evidence-enrichment pipeline."""
from __future__ import annotations

import pytest

from src.agentic_layer.services.evidence_enrichment import (
    EnrichedEvidence,
    enrich_evidence_blob,
    parse_structured_verdict,
)


# ── Header round-trip ────────────────────────────────────────────────────────

def test_explicit_tonnage_blob_round_trips():
    blob = "Mill produces 300 tonnes per day of POME at https://op.example.com/x"
    result = enrich_evidence_blob(
        blob,
        candidate={"company_name": "Test Mill"},
        category="pome",
        search_callback=None,
        enable_pdf_extraction=False,
        enable_active_research=False,
    )
    assert isinstance(result, EnrichedEvidence)
    parsed = parse_structured_verdict(result.blob)
    assert parsed is not None
    assert parsed.grade == "contains_explicit_tonnage"
    assert parsed.t_per_month == 9000.0  # 300 × 30


def test_proxy_blob_round_trips_with_ffb():
    blob = "Mill rated 60 t FFB per hour. (https://op.example.com/2023.html)"
    result = enrich_evidence_blob(
        blob,
        candidate={"company_name": "Test Mill"},
        category="pome",
        search_callback=None,
        enable_pdf_extraction=False,
        enable_active_research=False,
    )
    parsed = parse_structured_verdict(result.blob)
    assert parsed is not None
    assert parsed.grade == "contains_capacity_proxy"
    assert parsed.ffb_t_per_hour == 60.0


# ── FLARE active re-search ──────────────────────────────────────────────────

def test_flare_triggered_on_generic_listing():
    blob = "Google Maps — Some Op. Rating 4.5. Address: 123 Main."
    calls: list[str] = []

    def search(q: str):
        calls.append(q)
        return [
            {
                "title": "Annual Report",
                "url": "https://op.example.com/ar.html",
                "description": "Rated 45 t FFB per hour with biogas plant.",
            }
        ]

    result = enrich_evidence_blob(
        blob,
        candidate={"company_name": "Some Op"},
        category="pome",
        search_callback=search,
        enable_pdf_extraction=False,
    )
    assert result.research_hops_used == 1
    assert len(calls) == 1
    # After re-search, the verdict should upgrade.
    parsed = parse_structured_verdict(result.blob)
    assert parsed.grade in {"contains_capacity_proxy", "contains_explicit_tonnage"}


def test_flare_not_triggered_when_already_have_tonnage():
    blob = "Mill produces 200 tonnes per day at https://op.example.com"
    calls: list[str] = []

    def search(q: str):
        calls.append(q)
        return []

    result = enrich_evidence_blob(
        blob,
        candidate={"company_name": "Some Op"},
        category="pome",
        search_callback=search,
        enable_pdf_extraction=False,
    )
    # Already CONTAINS_EXPLICIT_TONNAGE → no FLARE hop.
    assert result.research_hops_used == 0
    assert len(calls) == 0


def test_flare_disabled_by_flag():
    blob = "Google Maps — Some Op. Rating 4.5. Address: 123 Main."
    calls: list[str] = []

    def search(q: str):
        calls.append(q)
        return []

    result = enrich_evidence_blob(
        blob,
        candidate={"company_name": "Some Op"},
        category="pome",
        search_callback=search,
        enable_active_research=False,
        enable_pdf_extraction=False,
    )
    assert result.research_hops_used == 0
    assert calls == []


def test_flare_handles_exception_gracefully():
    blob = "Google Maps — Some Op. Rating 4.5. Address: 123 Main."

    def search(q: str):
        raise RuntimeError("simulated brave failure")

    result = enrich_evidence_blob(
        blob,
        candidate={"company_name": "Some Op"},
        category="pome",
        search_callback=search,
        enable_pdf_extraction=False,
    )
    # Doesn't crash; warning logged.
    assert result.research_hops_used == 1
    assert any("re_search_failed" in w for w in result.warnings)


# ── PDF URL detection ────────────────────────────────────────────────────────

def test_pdf_urls_extracted_from_blob():
    from src.agentic_layer.services.evidence_enrichment import _extract_pdf_urls
    blob = (
        "See report at https://a.com/x.pdf and https://b.com/y.html "
        "and https://c.com/z.PDF (and a dup https://a.com/x.pdf)"
    )
    urls = _extract_pdf_urls(blob)
    assert "https://a.com/x.pdf" in urls
    assert "https://c.com/z.PDF" in urls
    assert "https://b.com/y.html" not in urls
    # De-duplication
    assert len([u for u in urls if u == "https://a.com/x.pdf"]) == 1


# ── Verdict header parsing ───────────────────────────────────────────────────

def test_parse_structured_verdict_returns_none_when_absent():
    assert parse_structured_verdict("just some blob, no headers") is None
    assert parse_structured_verdict(None) is None
    assert parse_structured_verdict("") is None


def test_parse_structured_verdict_extracts_all_fields():
    header = (
        "[H1_VERDICT grade=contains_capacity_proxy ffb_t_per_hour=45.0 "
        "confidence=0.75 source=retrieval_evaluator "
        "citation_url=https://x.com/y.pdf]"
    )
    parsed = parse_structured_verdict(header)
    assert parsed is not None
    assert parsed.grade == "contains_capacity_proxy"
    assert parsed.ffb_t_per_hour == 45.0
    assert parsed.confidence == 0.75
    assert parsed.citation_url == "https://x.com/y.pdf"


def test_parse_structured_verdict_with_pdf_header():
    header = (
        "[H1_VERDICT grade=contains_explicit_tonnage t_per_month=8000.0 "
        "confidence=0.85 source=retrieval_evaluator]\n"
        "[H1_PDF url=https://x.com/report.pdf t_per_month=8000.0 page=42 method=regex_explicit]"
    )
    parsed = parse_structured_verdict(header)
    assert parsed.pdf_t_per_month == 8000.0
    assert parsed.pdf_citation_url == "https://x.com/report.pdf"
    assert parsed.pdf_page == 42
    assert parsed.pdf_method == "regex_explicit"
