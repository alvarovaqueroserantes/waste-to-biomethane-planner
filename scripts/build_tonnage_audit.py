#!/usr/bin/env python
"""G7 — TONNAGE_AUDIT.md generator.

For the latest Example Site run (specialist-enriched), emit a per-candidate
audit report:

  1. Anchor worked-example (Example Operator Ltd Example Site) at the top
  2. Per-category coverage roll-up (tier breakdown)
  3. Full table — every candidate's tonnage decision + citation
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _latest_example_site_run() -> Path:
    """Fallback resolver kept for legacy callers. New callers MUST pass
    an explicit ``--run-dir`` per P9.A2."""
    runs_dir = ROOT / "data" / "scenarios" / "example_operator_example_example_site" / "runs"
    for run in sorted(runs_dir.iterdir(), reverse=True):
        if (run / "03_processed" / "site_selection_master_plan.json").exists():
            return run
    raise FileNotFoundError("No completed Example Site run found")


def _load_registry(run: Path) -> dict[str, Any]:
    # Prefer the H1/H2/H3 enriched sidecar when present (Path-B output).
    sidecar = run / "04_agentic" / "approved_candidate_registry.specialists.json"
    base    = run / "04_agentic" / "approved_candidate_registry.json"
    target  = sidecar if sidecar.exists() else base
    return json.loads(target.read_text(encoding="utf-8"))


def _format_tier(tier: str) -> str:
    return {
        "web_evidence_cited":     "Tier 1 · web_evidence_cited",
        "inventory_volume_tpd":   "Tier 1.5 · inventory_volume_tpd",
        "public_registry_lookup": "Tier 2 · public_registry_lookup",
        # H3.A — Sentinel-2 derived size proxy.
        "satellite_size_proxy":   "Tier 2.5 · satellite_size_proxy",
        "industry_code_inferred": "Tier 2.5 · industry_code_inferred",
        "scaled_estimate":        "Tier 3 · scaled_estimate",
        "density_model":          "Tier 3 · density_model",
        "no_info_extracted":      "Tier 4 · no_info_extracted",
    }.get(tier, tier)


def build(run_dir: Path | None = None) -> str:
    run = run_dir if run_dir is not None else _latest_example_site_run()
    reg = _load_registry(run)
    candidates: list[dict[str, Any]] = reg.get("candidates", []) or []

    # Coverage by tier
    tier_counts = Counter(c.get("tonnage_source") for c in candidates)
    by_category_tier = defaultdict(Counter)
    for c in candidates:
        cat = c.get("optimizer_category") or c.get("category") or "unknown"
        by_category_tier[cat][c.get("tonnage_source")] += 1

    # Anchor candidate for worked example
    anchor = next(
        (c for c in candidates if c.get("is_anchor") or "example_operator example sdn bhd example_site" in str(c.get("company_name", "")).lower()),
        None,
    )

    total_tonnage = sum(
        float(c.get("estimated_waste_tons_monthly") or 0.0) for c in candidates
    )
    null_count = sum(1 for c in candidates if not c.get("estimated_waste_tons_monthly"))

    parts: list[str] = []
    # P9.A2 — run reference is the first line so the report cannot be
    # confused with another run's audit.
    parts.append(f"# {run.name} · Tonnage Audit")
    parts.append("")
    parts.append("**Scenario:** specialist-enriched per-candidate tonnage breakdown")
    parts.append(f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    parts.append(f"**Run dir:** `{run.relative_to(ROOT)}`")
    parts.append(f"**Candidate count:** {len(candidates)}")
    parts.append(f"**Total estimated tonnage:** {total_tonnage:,.0f} t/month")
    parts.append(f"**Null-tonnage rows:** {null_count} ({(null_count / max(len(candidates),1)) * 100:.1f} %)")
    parts.append("")

    # ── 1. Anchor worked example ───────────────────────────────────────
    parts.append("## 1. Anchor worked example — Example Operator Ltd Example Site")
    parts.append("")
    if anchor is None:
        parts.append("_Anchor candidate not found in registry._")
    else:
        sa = anchor.get("specialist_audit") or {}
        parts.append(f"- **candidate_id**: `{anchor.get('candidate_id')}`")
        parts.append(f"- **lat, lon**: {anchor.get('lat')}, {anchor.get('lon')}")
        parts.append(f"- **category / optimizer_category**: {anchor.get('category')} / {anchor.get('optimizer_category')}")
        parts.append(f"- **estimated_waste_tons_monthly**: **{anchor.get('estimated_waste_tons_monthly')}** t/month")
        parts.append(f"- **tonnage_source (tier)**: {_format_tier(anchor.get('tonnage_source', ''))}")
        parts.append(f"- **confidence_score**: {anchor.get('confidence_score')}")
        parts.append(f"- **tonnage_citation**: {anchor.get('tonnage_citation') or '_(none)_'}")
        parts.append("")
        if sa:
            parts.append("### Specialist audit trail")
            parts.append("")
            parts.append(f"- **tier**: {sa.get('tier')}")
            parts.append(f"- **method_detail**: `{sa.get('method_detail')}`")
            parts.append(f"- **inputs**:")
            parts.append("    ```json")
            parts.append("    " + json.dumps(sa.get("inputs", {}), indent=4).replace("\n", "\n    "))
            parts.append("    ```")
            parts.append(f"- **factor_block**:")
            parts.append("    ```json")
            parts.append("    " + json.dumps(sa.get("factor_block", {}), indent=4).replace("\n", "\n    "))
            parts.append("    ```")
            if sa.get("warnings"):
                parts.append(f"- **warnings**: {sa.get('warnings')}")
            parts.append("")

    # ── 2. Coverage roll-up ────────────────────────────────────────────
    parts.append("## 2. Coverage roll-up — tier × category")
    parts.append("")
    parts.append("**Overall tier distribution:**")
    parts.append("")
    parts.append("| Tier | Count | Share |")
    parts.append("|---|---:|---:|")
    n_total = len(candidates) or 1
    for tier, n in tier_counts.most_common():
        parts.append(f"| {_format_tier(tier or 'unknown')} | {n} | {n/n_total*100:.1f} % |")
    parts.append("")

    parts.append("**Per-category tier breakdown:**")
    parts.append("")
    all_tiers = sorted({t for cnt in by_category_tier.values() for t in cnt})
    header = "| Category | Total | " + " | ".join(_format_tier(t) for t in all_tiers) + " |"
    parts.append(header)
    parts.append("|" + "---|" * (2 + len(all_tiers)))
    for cat, cnt in sorted(by_category_tier.items()):
        total = sum(cnt.values())
        cells = [f"{cnt.get(t, 0)}" for t in all_tiers]
        parts.append(f"| {cat} | {total} | " + " | ".join(cells) + " |")
    parts.append("")

    # ── 3. Per-candidate table (top 50 by tonnage) ─────────────────────
    parts.append("## 3. Per-candidate audit — top 50 by tonnage")
    parts.append("")
    sorted_cands = sorted(
        candidates,
        key=lambda c: float(c.get("estimated_waste_tons_monthly") or 0.0),
        reverse=True,
    )[:50]
    parts.append("| # | Company | Category | t/month | Tier | Confidence | Citation |")
    parts.append("|---:|---|---|---:|---|---:|---|")
    for i, c in enumerate(sorted_cands, 1):
        name = (c.get("company_name") or "(unnamed)").replace("|", "\\|")[:50]
        cat = c.get("optimizer_category") or "—"
        t = c.get("estimated_waste_tons_monthly")
        t_str = f"{float(t):,.0f}" if t else "—"
        tier = c.get("tonnage_source") or "—"
        conf = c.get("confidence_score")
        conf_str = f"{float(conf):.2f}" if conf else "—"
        cite = (c.get("tonnage_citation") or "—").replace("|", "\\|")
        cite_short = (cite[:80] + "…") if len(cite) > 80 else cite
        parts.append(f"| {i} | {name} | {cat} | {t_str} | {tier} | {conf_str} | {cite_short} |")
    parts.append("")
    parts.append(f"_(showing top 50 of {len(candidates)}; full table in `csv/example_operator_example_example_site_candidates.csv`)_")
    parts.append("")

    # ── 4. Methodology footer ─────────────────────────────────────────
    parts.append("## 4. Methodology")
    parts.append("")
    parts.append("- **Tier 1 web_evidence_cited** — regex match for `X t/day|month|year` in Brave / BrightData snippets.")
    parts.append("- **Tier 1.5 inventory_volume_tpd** — Client's curated UML inventory `volume_tpd × 30`.")
    parts.append("- **Tier 2 public_registry_lookup** — BODYB Licensed Mills 2024 lookup (Haversine ≤ 0.5 km or name-Jaccard ≥ 0.6).")
    parts.append("- **Tier 2.5 industry_code_inferred** — NACE / SIC code × size proxy.")
    parts.append("- **Tier 3 scaled_estimate** — default operator proxy × BODYB factor (POME: 0.65 t/t FFB).")
    parts.append("- **Tier 3 density_model** — HORECA-basin: restaurant + hotel + household density × kg/day coefficients.")
    parts.append("- **Tier 4 no_info_extracted** — null tonnage; specialist could not resolve from any tier.")
    parts.append("")
    parts.append("Each estimate is bounded by the per-category `constitutional_bound` block in `config/discovery_keywords/<cat>.yaml`.")
    parts.append("")
    return "\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    """P9.A2 — Run-aware CLI.

    The legacy "latest Example Site run" auto-detection is preserved as a
    fallback but operators are encouraged to pass an explicit
    ``--run-dir`` so every report header carries the exact run it
    describes.
    """
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir", type=Path, default=None,
        help="Run directory to audit. When omitted, uses the latest "
             "completed Example Site run (legacy behaviour).",
    )
    parser.add_argument(
        "--out", type=Path,
        default=ROOT / "reports" / "deliverable" / "TONNAGE_AUDIT.md",
        help="Output file path. Defaults to reports/deliverable/TONNAGE_AUDIT.md.",
    )
    args = parser.parse_args(argv)

    body = build(args.run_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(body, encoding="utf-8")
    rel = args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out
    print(f"wrote {rel}  ({len(body):,} chars)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
