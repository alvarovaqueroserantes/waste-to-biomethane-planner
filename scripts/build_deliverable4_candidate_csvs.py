#!/usr/bin/env python
"""Export per-location candidate CSVs for deliverable 4.

For every location run, read its approved_candidate_registry.json and emit a
single wide CSV with one row per candidate. Every field captured by SiteScout
is preserved — top-level scalars, flattened sub-dicts (location_identity,
provenance_bundle, priority_components, verification, sar_verification,
tonnage_seasonality), list-summary columns (kg_links, evidence_items,
qualification_warning, matched_queries) and per-month seasonality indices.

Outputs:
  reports/deliverable/csv/<slug>_candidates.csv
  reports/deliverable/csv/_column_legend.md
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = PROJECT_ROOT / "data" / "scenarios"
OUT_DIR = PROJECT_ROOT / "reports" / "deliverable" / "csv"

RUN_SPECS: list[tuple[str, str]] = [
    ("example_operator_example_example_site",        "Run 1 — Example Operator Example Site"),
    ("example_town_plant",             "Run 2 — Example Site C"),
    ("example_operator_example_example_town",      "Run 3 — Example Site B"),
    ("example_park_industrial_park", "Run 4 — Example Site D"),
]


def latest_completed_run(slug: str) -> Path:
    """Pick the newest run whose Phase 1 finished (has all 4 processed artefacts)."""
    for run in sorted((SCENARIOS / slug / "runs").iterdir(), reverse=True):
        proc = run / "03_processed"
        if all(
            (proc / fn).exists()
            for fn in (
                "site_selection_master_plan.json",
                "business_case_projection.json",
                "dcf_analysis.json",
                "sensitivity_pareto.json",
            )
        ):
            return run
    raise FileNotFoundError(f"No completed run under {SCENARIOS/slug}")


def _scalar(v: Any) -> Any:
    """Coerce a non-collection JSON value into a CSV-friendly scalar."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float, str)):
        return v
    return json.dumps(v, ensure_ascii=False)


def _join(values: Iterable[Any], sep: str = "|") -> str:
    return sep.join(str(v) for v in values if v is not None and str(v) != "")


# ─── Column definitions (ordered for readability) ────────────────────────────────

# Top-level scalar fields preserved verbatim (renamed only where ambiguous).
TOP_LEVEL_SCALARS = [
    # Identity
    "candidate_id", "company_name", "category", "qualified_category", "optimizer_category",
    "thermo_role", "matched_target_id",
    # Geography
    "lat", "lon", "distance_km", "district", "province", "location_label",
    # Discovery
    "source_type", "provider", "synthetic_fallback",
    # Tonnage
    "estimated_waste_tons_monthly", "tonnage_source", "tonnage_citation",
    # Contact / enrichment
    "phone", "website", "hours_text", "rating", "reviews_count",
    "main_image_url", "is_claimed", "evidence_link",
    "enrichment_source", "enrichment_at",
    # Scoring
    "waste_relevance_score", "confidence_score", "priority_score",
    "treatability", "handling_difficulty", "contact_priority",
    "scoring_mode", "scoring_error", "reasoning",
    # Dedup + governance
    "dedup_cluster_id", "dedup_confidence", "is_duplicate", "duplicate_of",
    "critique_was_revised",
    # Promotion
    "approval_state", "promote_to_optimizer",
]

# Flat sub-dicts: dotted prefix → list of keys to include.
LOCATION_IDENTITY_KEYS = [
    "legal_name", "industry_label", "industry_code", "feedstock_category",
    "thermo_role", "address_line", "locality", "region", "country_iso2", "postal_code",
    "latitude", "longitude",
    "geocode_confidence", "geocode_source", "geocode_method",
    "bbox_membership", "duplicate_of",
]

PROVENANCE_KEYS = [
    "primary_source", "provenance_strength",
]

PRIORITY_COMPONENT_KEYS = [
    "waste_relevance_score", "confidence_score", "geocode_confidence",
    "provenance_strength", "thermo_role_match", "proximity_score",
    "tonnage_calibration_prior", "dedup_penalty", "qualification_warning_penalty",
    "evidence_strength", "_score_raw", "_score_clamped",
]

VERIFICATION_KEYS = [
    "satellite_match", "detected_footprint_m2", "image_id", "captured_at",
    "thumbnail_url", "verification_method", "notes",
]

SAR_VERIFICATION_KEYS = [
    "sar_match", "image_id", "captured_at", "verification_method",
    "confidence", "notes", "asset_url",
]

SEASONALITY_KEYS = [
    "confidence", "verification_method", "peak_month", "trough_month",
    "country_iso2", "category", "notes",
]

# Final column order (used as a hint; we still take the union with whatever
# ad-hoc fields appear so nothing is silently dropped).
COLUMN_ORDER: list[str] = [
    *TOP_LEVEL_SCALARS,
    *[f"location_identity.{k}" for k in LOCATION_IDENTITY_KEYS],
    # Matched queries (list summary)
    "matched_queries", "matched_queries_count",
    # Qualification warnings (list summary)
    "qualification_warning", "qualification_warning_count",
    # Priority components
    *[f"priority_components.{k}" for k in PRIORITY_COMPONENT_KEYS],
    # Visual (S2) verification
    *[f"verification.{k}" for k in VERIFICATION_KEYS],
    # SAR (S1) verification
    *[f"sar_verification.{k}" for k in SAR_VERIFICATION_KEYS],
    # Seasonality (12 monthly index columns + meta)
    *[f"seasonality_month_{m:02d}" for m in range(1, 13)],
    *[f"tonnage_seasonality.{k}" for k in SEASONALITY_KEYS],
    # Provenance bundle
    *[f"provenance_bundle.{k}" for k in PROVENANCE_KEYS],
    "provenance_bundle.retrieval_path",
    "provenance_bundle.evidence_items_count",
    "provenance_bundle.evidence_sources",
    "provenance_bundle.evidence_max_confidence",
    "provenance_bundle.evidence_top_url",
    "provenance_bundle.evidence_top_snippet",
    "provenance_bundle.rag_passages_count",
    "provenance_bundle.graphrag_triplets_count",
    # KG links (list summary)
    "kg_links_count",
    "kg_link_predicates",
    "kg_link_object_canonical_names",
    "kg_link_avg_confidence",
]


def flatten_candidate(c: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {}

    # ── Top-level scalars
    for key in TOP_LEVEL_SCALARS:
        row[key] = _scalar(c.get(key))

    # ── location_identity sub-dict
    li = c.get("location_identity") or {}
    for k in LOCATION_IDENTITY_KEYS:
        row[f"location_identity.{k}"] = _scalar(li.get(k))

    # ── matched_queries list summary
    mq = c.get("matched_queries") or []
    row["matched_queries"] = _join(mq, sep=" | ")
    row["matched_queries_count"] = len(mq)

    # ── qualification_warning list summary
    qw = c.get("qualification_warning") or []
    row["qualification_warning"] = _join(qw, sep=" | ")
    row["qualification_warning_count"] = len(qw)

    # ── priority_components sub-dict
    pc = c.get("priority_components") or {}
    for k in PRIORITY_COMPONENT_KEYS:
        row[f"priority_components.{k}"] = _scalar(pc.get(k))

    # ── verification (Sentinel-2 visual)
    v = c.get("verification") or {}
    for k in VERIFICATION_KEYS:
        row[f"verification.{k}"] = _scalar(v.get(k))

    # ── sar_verification (Sentinel-1 SAR)
    sv = c.get("sar_verification") or {}
    for k in SAR_VERIFICATION_KEYS:
        row[f"sar_verification.{k}"] = _scalar(sv.get(k))

    # ── seasonality monthly index
    season = c.get("tonnage_seasonality") or {}
    monthly = season.get("monthly_index") or [None] * 12
    for m in range(1, 13):
        val = monthly[m - 1] if m - 1 < len(monthly) else None
        row[f"seasonality_month_{m:02d}"] = _scalar(val)
    for k in SEASONALITY_KEYS:
        row[f"tonnage_seasonality.{k}"] = _scalar(season.get(k))

    # ── provenance_bundle
    pb = c.get("provenance_bundle") or {}
    for k in PROVENANCE_KEYS:
        row[f"provenance_bundle.{k}"] = _scalar(pb.get(k))
    rp = pb.get("retrieval_path") or []
    row["provenance_bundle.retrieval_path"] = _join(rp, sep=" → ")
    ev = pb.get("evidence_items") or []
    row["provenance_bundle.evidence_items_count"] = len(ev)
    row["provenance_bundle.evidence_sources"] = _join(
        sorted({str(e.get("source", "")) for e in ev if isinstance(e, dict)}),
        sep=" | ",
    )
    confs = [float(e.get("confidence") or 0.0) for e in ev if isinstance(e, dict)]
    row["provenance_bundle.evidence_max_confidence"] = max(confs) if confs else ""
    # Top URL / snippet → pick the highest-confidence evidence item with a URL
    top = max(
        (e for e in ev if isinstance(e, dict)),
        key=lambda e: float(e.get("confidence") or 0.0),
        default=None,
    )
    row["provenance_bundle.evidence_top_url"] = _scalar(top.get("url") if top else None)
    snippet = (top.get("snippet") if top else None) or ""
    # Cap snippet at 500 chars so the CSV stays sane
    row["provenance_bundle.evidence_top_snippet"] = snippet[:500].replace("\n", " ")
    row["provenance_bundle.rag_passages_count"] = len(pb.get("rag_passages") or [])
    row["provenance_bundle.graphrag_triplets_count"] = len(pb.get("graphrag_triplets") or [])

    # ── KG links
    kg = c.get("kg_links") or []
    row["kg_links_count"] = len(kg)
    row["kg_link_predicates"] = _join(
        sorted({str(k.get("predicate", "")) for k in kg if isinstance(k, dict)}),
        sep=" | ",
    )
    row["kg_link_object_canonical_names"] = _join(
        sorted({
            str(k.get("object_canonical_name", ""))
            for k in kg if isinstance(k, dict) and k.get("object_canonical_name")
        })[:8],
        sep=" | ",
    )
    confs_kg = [float(k.get("confidence") or 0.0) for k in kg if isinstance(k, dict)]
    row["kg_link_avg_confidence"] = round(sum(confs_kg) / len(confs_kg), 4) if confs_kg else ""

    return row


def _load_financing_summary(run_dir: Path) -> dict[str, Any]:
    """Read `dcf_analysis.json` for the run and return a flat per-anchor
    financing summary that we stamp onto every candidate row (so each CSV
    is self-contained and re-joinable to the financial view).
    Returns empty dict if the DCF file is missing or pre-W19 schema."""
    dcf_path = run_dir / "03_processed" / "dcf_analysis.json"
    if not dcf_path.exists():
        return {}
    try:
        dcf = json.loads(dcf_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    fin = dcf.get("financing", {}) or {}
    dscr = (fin.get("debt_service_coverage_ratio") or {})
    stochastic_irr = dcf.get("stochastic_irr") or {}
    return {
        "anchor.scenario_key": fin.get("scenario_key"),
        "anchor.project_irr_pct": fin.get("project_irr_pct", dcf.get("irr_pct")),
        "anchor.equity_irr_pct": fin.get("equity_irr_pct"),
        "anchor.npv_eur": dcf.get("npv_eur"),
        "anchor.payback_years": dcf.get("payback_years"),
        "anchor.debt_principal_eur": fin.get("debt_principal_eur"),
        "anchor.equity_eur": fin.get("equity_eur"),
        "anchor.leverage_ratio_pct": fin.get("leverage_ratio_pct"),
        "anchor.dscr_min": dscr.get("min"),
        "anchor.dscr_mean": dscr.get("mean"),
        "anchor.stochastic_irr_p10": stochastic_irr.get("P10"),
        "anchor.stochastic_irr_p50": stochastic_irr.get("P50"),
        "anchor.stochastic_irr_p90": stochastic_irr.get("P90"),
        "anchor.dcf_schema_version": dcf.get("schema_version"),
    }


def export(slug: str, label: str) -> tuple[Path, int, list[str]]:
    run_dir = latest_completed_run(slug)
    registry = json.loads(
        (run_dir / "04_agentic" / "approved_candidate_registry.json").read_text(encoding="utf-8")
    )
    candidates = registry.get("candidates", [])
    rows = [flatten_candidate(c) for c in candidates]

    # W19 — stamp the per-anchor financing summary onto every row so each
    # CSV is self-contained and Excel-pivot-friendly. Empty strings for
    # missing fields preserve readability.
    financing_summary = _load_financing_summary(run_dir)
    for row in rows:
        for k, v in financing_summary.items():
            row[k] = "" if v is None else v

    # Union the explicit column order with any field that showed up unexpectedly
    seen = set()
    columns = []
    for col in COLUMN_ORDER:
        if col not in seen:
            columns.append(col); seen.add(col)
    for row in rows:
        for k in row.keys():
            if k not in seen:
                columns.append(k); seen.add(k)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{slug}_candidates.csv"
    with out_path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    return out_path, len(rows), columns


def write_legend(per_run_paths: list[tuple[str, Path, int]], columns: list[str]) -> None:
    sections = [
        "# Deliverable 4 — Candidate CSV Column Legend",
        "",
        "Each CSV in this directory contains **one row per approved SiteScout candidate** for the",
        "matching location. Files:",
        "",
    ]
    for label, path, count in per_run_paths:
        sections.append(f"- **{label}** — `{path.name}` ({count} candidates)")
    sections.extend([
        "",
        "All four CSVs share the same column set (union of every field observed across the four",
        "runs). The column order below mirrors the file order. Nested JSON objects from the source",
        "registry are flattened with dotted prefixes (e.g. `location_identity.geocode_source`).",
        "List-valued fields are summarised with `_count` columns plus pipe-joined string columns.",
        "",
        "## Column groups",
        "",
        "### 1. Identity",
        "- `candidate_id` — globally unique SiteScout ID (provider:lookup_path:lat:lon).",
        "- `company_name` — operator name from BrightData / Brave evidence.",
        "- `category` / `qualified_category` / `optimizer_category` — feedstock taxonomy at three pipeline stages.",
        "- `thermo_role` — `carbon_rich` (POME etc.) or `nitrogen_rich` (poultry etc.).",
        "- `matched_target_id` — equivalence-class key used by the optimizer.",
        "",
        "### 2. Geography",
        "- `lat`, `lon`, `distance_km` — WGS84 + km from anchor.",
        "- `district`, `province`, `location_label`.",
        "- `location_identity.*` — full address block (legal_name, industry_code, address_line, locality, region, country_iso2, postal_code, geocode_confidence, geocode_source, geocode_method, bbox_membership, duplicate_of).",
        "",
        "### 3. Discovery",
        "- `source_type` — e.g. `inventory_grounded`, `brightdata_dataset`, `synthetic_fallback`.",
        "- `provider` — primary data provider for the row.",
        "- `synthetic_fallback` — true if the row was synthesised because no real provider hit.",
        "- `matched_queries`, `matched_queries_count` — the keyword queries that surfaced this candidate.",
        "",
        "### 4. Tonnage",
        "- `estimated_waste_tons_monthly` — best-effort monthly waste estimate.",
        "- `tonnage_source` — provenance label for the estimate.",
        "- `tonnage_citation` — exact citation snippet if available.",
        "",
        "### 5. Contact / enrichment",
        "- `phone`, `website`, `hours_text`, `rating`, `reviews_count`, `main_image_url`, `is_claimed`, `evidence_link`, `enrichment_source`, `enrichment_at`.",
        "",
        "### 6. Scoring",
        "- `waste_relevance_score` — 0–1 feedstock-fit.",
        "- `confidence_score` — 0–1 LLM confidence (post-Constitutional-Critic).",
        "- `priority_score` — composite 0–1 score used by the Approval Gate.",
        "- `treatability`, `handling_difficulty`, `contact_priority` — qualitative LLM verdicts.",
        "- `scoring_mode`, `scoring_error` — which scoring backend ran and what (if anything) failed.",
        "- `reasoning` — LLM rationale for the score (verbatim, may include 'Constitutional critique' annotations).",
        "- `priority_components.*` — the additive components feeding `priority_score`: waste-relevance, confidence, geocode_confidence, provenance_strength, thermo_role_match, proximity_score, tonnage_calibration_prior, dedup_penalty, qualification_warning_penalty, evidence_strength, plus raw / clamped scores.",
        "",
        "### 7. Visual verification (Sentinel-2 RGB)",
        "- `verification.satellite_match` — `match` / `likely` / `uncertain` / `no_match`.",
        "- `verification.detected_footprint_m2` — pixel-area estimate of the operator footprint when available.",
        "- `verification.image_id`, `verification.captured_at`, `verification.thumbnail_url` — image used.",
        "- `verification.verification_method`, `verification.notes` — VLM (visual-language-model) verdict + rationale.",
        "",
        "### 8. SAR verification (Sentinel-1 radar)",
        "- `sar_verification.sar_match` — `likely_present` / `uncertain` / `no_signal`.",
        "- `sar_verification.confidence` — 0–1.",
        "- `sar_verification.image_id`, `sar_verification.captured_at`, `sar_verification.asset_url` — image used.",
        "- `sar_verification.verification_method`, `sar_verification.notes` — VLM rationale based on backscatter signature.",
        "",
        "### 9. Seasonality",
        "- `seasonality_month_01` … `seasonality_month_12` — multiplicative monthly waste index (1.0 = annual mean).",
        "- `tonnage_seasonality.confidence` — 0–1 confidence in the curve.",
        "- `tonnage_seasonality.verification_method` — typically `category_prior` (POME / poultry / municipal default).",
        "- `tonnage_seasonality.peak_month`, `.trough_month` — month indices (1–12).",
        "- `tonnage_seasonality.country_iso2`, `tonnage_seasonality.category`, `.notes`.",
        "",
        "### 10. Provenance bundle",
        "- `provenance_bundle.primary_source` — root provider for this candidate.",
        "- `provenance_bundle.provenance_strength` — 0–1 composite evidence strength.",
        "- `provenance_bundle.retrieval_path` — '→'-joined trail of sub-stages that retrieved this row.",
        "- `provenance_bundle.evidence_items_count` — number of evidence rows captured.",
        "- `provenance_bundle.evidence_sources` — pipe-joined unique sources (e.g. `brave_search | brightdata_dataset`).",
        "- `provenance_bundle.evidence_max_confidence` — best confidence across captured evidence.",
        "- `provenance_bundle.evidence_top_url` / `.evidence_top_snippet` — the highest-confidence evidence URL + first 500 chars of its snippet.",
        "- `provenance_bundle.rag_passages_count`, `.graphrag_triplets_count` — KG-style provenance counts.",
        "",
        "### 11. KG links (PostgresKGStore)",
        "- `kg_links_count` — number of edges this candidate participates in.",
        "- `kg_link_predicates` — pipe-joined unique predicates (e.g. `COMPETES_FOR_FEEDSTOCK_WITH | SUPPLIES_TO`).",
        "- `kg_link_object_canonical_names` — pipe-joined up-to-8 unique neighbour entities.",
        "- `kg_link_avg_confidence` — mean edge confidence.",
        "",
        "### 12. Dedup + governance",
        "- `dedup_cluster_id`, `dedup_confidence`, `is_duplicate`, `duplicate_of` — clustering decisions.",
        "- `qualification_warning`, `qualification_warning_count` — pipeline-emitted warnings.",
        "- `critique_was_revised` — true if the Constitutional Critic revised this row.",
        "",
        "### 13. Promotion",
        "- `approval_state` — `approved` / `rejected` / `needs_review` / `pending_review`.",
        "- `promote_to_optimizer` — boolean flag consumed by Phase 1.",
        "",
        "## Notes on coverage",
        "",
        "- ⚠️ **LLM provider:** Anthropic API throttled until 2026-06-01, so every `reasoning` field was generated by `gpt-4.1-nano` (OpenAI fallback). Constitutional-Critic annotations live inline in `reasoning`.",
        "- ⚠️ **Sweep coverage:** Example Site / Example Town / Example Town saturated at the 25 km tier (200-cap reached). Example Industrial Park completed all 4 tiers (25/50/75/100 km), so its CSV mixes candidates from a wider spatial envelope.",
        "- ⚠️ **Some columns are sparse:** `phone`, `website`, `rating`, `reviews_count` and several `verification.*` fields are populated only for the subset of candidates BrightData / Sentinel actually returned data for. Blank cells are intentional, not errors.",
        "- ⚠️ **`provenance_bundle.evidence_top_snippet`** is truncated to 500 characters and newlines are flattened so the CSV opens cleanly in Excel / Pandas.",
        "",
        "## Full column list",
        "",
        "```",
    ])
    sections.extend(f"  {i + 1:>3}. {col}" for i, col in enumerate(columns))
    sections.append("```")
    legend = "\n".join(sections) + "\n"
    (OUT_DIR / "_column_legend.md").write_text(legend, encoding="utf-8")


def main() -> None:
    per_run: list[tuple[str, Path, int]] = []
    last_columns: list[str] = []
    for slug, label in RUN_SPECS:
        out_path, count, columns = export(slug, label)
        per_run.append((label, out_path, count))
        last_columns = columns
        print(f"wrote {out_path.relative_to(PROJECT_ROOT)}  ({count} rows, {len(columns)} cols)")
    write_legend(per_run, last_columns)
    print(f"wrote {(OUT_DIR / '_column_legend.md').relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
