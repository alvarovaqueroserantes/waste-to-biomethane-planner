#!/usr/bin/env python
"""Path-B Tier-Lift Comparison Report.

Reads:
    1. The original Example Site registry (`approved_candidate_registry.json`).
    2. The H1/H2/H3-enriched sidecar (`approved_candidate_registry.specialists.json`).

Emits:
    `reports/deliverable/PATH_B_TIER_LIFT_REPORT.md` — before/after tier
    distribution, anchor candidate, top-10 upgrades, and the headline
    metric.

Usage:
    python scripts/build_path_b_comparison.py \\
        data/scenarios/example_operator_example_example_site/runs/<run_ref>/04_agentic/approved_candidate_registry.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


TIER_DISPLAY = {
    "web_evidence_cited":     "Tier 1 · web_evidence_cited",
    "inventory_volume_tpd":   "Tier 1.5 · inventory_volume_tpd",
    "public_registry_lookup": "Tier 2 · public_registry_lookup",
    "satellite_size_proxy":   "Tier 2.5 · satellite_size_proxy",
    "industry_code_inferred": "Tier 2.5 · industry_code_inferred",
    "scaled_estimate":        "Tier 3 · scaled_estimate",
    "density_model":          "Tier 3 · density_model",
    "no_info_extracted":      "Tier 4 · no_info_extracted",
}

TIER_RANK = {
    "no_info_extracted": 0, "scaled_estimate": 1, "density_model": 1,
    "industry_code_inferred": 2, "satellite_size_proxy": 2,
    "public_registry_lookup": 3, "inventory_volume_tpd": 4,
    "web_evidence_cited": 5,
}


def _index_candidates(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = str(r.get("candidate_id") or r.get("company_name") or "?")
        out[key] = r
    return out


def _tier_breakdown(rows: list[dict[str, Any]]) -> tuple[Counter, int]:
    c = Counter(r.get("tonnage_source") or "unknown" for r in rows)
    return c, len(rows)


def _tier_table_md(label: str, counter: Counter, total: int) -> str:
    lines = [f"**{label}** ({total} candidates)"]
    lines.append("")
    lines.append("| Tier | Count | Share |")
    lines.append("|---|---:|---:|")
    # Sort by tier rank descending.
    items = sorted(counter.items(),
                   key=lambda kv: (-TIER_RANK.get(kv[0], -1), -kv[1]))
    for tier, n in items:
        display = TIER_DISPLAY.get(tier, tier)
        lines.append(f"| {display} | {n} | {n/total*100:.1f}% |")
    return "\n".join(lines)


def _upgrades(before: dict[str, dict[str, Any]],
              after: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for key in before:
        b = before[key]
        a = after.get(key)
        if not a:
            continue
        b_tier = b.get("tonnage_source") or "unknown"
        a_tier = a.get("tonnage_source") or "unknown"
        if TIER_RANK.get(a_tier, -1) > TIER_RANK.get(b_tier, -1):
            out.append({
                "candidate_id": key,
                "company_name": a.get("company_name") or b.get("company_name"),
                "category": a.get("optimizer_category") or a.get("category"),
                "before_tier": b_tier,
                "before_t": b.get("estimated_waste_tons_monthly"),
                "after_tier": a_tier,
                "after_t": a.get("estimated_waste_tons_monthly"),
                "after_citation": a.get("tonnage_citation"),
                "after_confidence": a.get("confidence_score"),
            })
    out.sort(key=lambda x: TIER_RANK.get(x["after_tier"], 0) - TIER_RANK.get(x["before_tier"], 0),
             reverse=True)
    return out


def _anchor_section(after_rows: list[dict[str, Any]]) -> str:
    """Worked example for the Example Operator anchor."""
    anchor = next(
        (r for r in after_rows
         if r.get("is_anchor")
         or "example_operator example sdn bhd example_site" in str(r.get("company_name", "")).lower()),
        None,
    )
    if anchor is None:
        return "_Anchor candidate not found in the after-registry._"
    audit = anchor.get("specialist_audit") or {}
    inputs = audit.get("inputs") or {}
    return "\n".join([
        f"- **candidate_id**: `{anchor.get('candidate_id')}`",
        f"- **company**: {anchor.get('company_name')}",
        f"- **lat, lon**: {anchor.get('lat')}, {anchor.get('lon')}",
        f"- **category / optimizer_category**: "
        f"{anchor.get('category')} / {anchor.get('optimizer_category')}",
        f"- **estimated_waste_tons_monthly**: "
        f"**{anchor.get('estimated_waste_tons_monthly')}** t/month",
        f"- **tier**: {TIER_DISPLAY.get(anchor.get('tonnage_source'), anchor.get('tonnage_source'))}",
        f"- **confidence**: {anchor.get('confidence_score')}",
        f"- **citation**: {anchor.get('tonnage_citation') or '_(none)_'}",
        f"- **specialist_audit.tier**: {audit.get('tier')}",
        f"- **specialist_audit.method_detail**: `{audit.get('method_detail')}`",
        f"- **specialist_audit.inputs**:",
        "    ```json",
        "    " + json.dumps(inputs, indent=4).replace("\n", "\n    "),
        "    ```",
    ])


def _safe_rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def build(registry_path: Path) -> str:
    before_payload = json.loads(registry_path.read_text(encoding="utf-8"))
    after_path = registry_path.with_suffix(".specialists.json")
    if not after_path.exists():
        raise SystemExit(
            f"After-sweep file not found at {after_path}. "
            "Run `scripts/apply_specialists_post_load.py` first."
        )
    after_payload = json.loads(after_path.read_text(encoding="utf-8"))

    before_rows = before_payload.get("candidates") or []
    after_rows = after_payload.get("candidates") or []
    before_idx = _index_candidates(before_rows)
    after_idx = _index_candidates(after_rows)

    b_counts, b_total = _tier_breakdown(before_rows)
    a_counts, a_total = _tier_breakdown(after_rows)

    upgrades = _upgrades(before_idx, after_idx)

    # Headline metrics
    def share(c: Counter, key: str, total: int) -> float:
        return (c.get(key, 0) / total * 100.0) if total else 0.0

    headline = (
        f"**Tier-1 (web_evidence_cited):** "
        f"{share(b_counts,'web_evidence_cited',b_total):.1f}% → "
        f"**{share(a_counts,'web_evidence_cited',a_total):.1f}%**  ·  "
        f"**Tier-1+2:** "
        f"{(share(b_counts,'web_evidence_cited',b_total) + share(b_counts,'public_registry_lookup',b_total)):.1f}% → "
        f"**{(share(a_counts,'web_evidence_cited',a_total) + share(a_counts,'public_registry_lookup',a_total)):.1f}%**  ·  "
        f"**Tier-3 (scaled_estimate):** "
        f"{share(b_counts,'scaled_estimate',b_total):.1f}% → "
        f"**{share(a_counts,'scaled_estimate',a_total):.1f}%**"
    )

    md: list[str] = []
    md.append("# PATH-B TIER-LIFT REPORT — Example Operator Example Site (H1/H2/H3 stack applied post-load)")
    md.append("")
    md.append(f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    md.append(f"**Registry:** `{_safe_rel(registry_path)}`")
    md.append(f"**Sidecar:** `{_safe_rel(after_path)}`")
    md.append(f"**Candidates:** {b_total}")
    md.append("")
    md.append("## Headline")
    md.append("")
    md.append(headline)
    md.append("")
    md.append("## 1. Tier distribution — before vs after")
    md.append("")
    md.append(_tier_table_md("BEFORE — original Example Site run", b_counts, b_total))
    md.append("")
    md.append(_tier_table_md("AFTER — H1/H2/H3 post-load sweep", a_counts, a_total))
    md.append("")
    md.append("## 2. Anchor worked example — Example Operator Ltd Example Site")
    md.append("")
    md.append(_anchor_section(after_rows))
    md.append("")
    md.append("## 3. Top upgrades (largest tier jump)")
    md.append("")
    if not upgrades:
        md.append("_No candidates were upgraded._")
    else:
        md.append("| # | Company | Category | Before tier | After tier | t/month | Conf | Citation |")
        md.append("|--:|---|---|---|---|--:|--:|---|")
        for i, u in enumerate(upgrades[:25], 1):
            cite = (u.get("after_citation") or "—").replace("|", "\\|")
            cite_short = (cite[:64] + "…") if len(cite) > 64 else cite
            tval = u["after_t"]
            tval_s = f"{float(tval):,.0f}" if tval else "—"
            conf = u["after_confidence"]
            conf_s = f"{float(conf):.2f}" if conf else "—"
            md.append(
                f"| {i} | {(u['company_name'] or '?')[:48]} | "
                f"{u.get('category','—')} | "
                f"{TIER_DISPLAY.get(u['before_tier'], u['before_tier'])} | "
                f"**{TIER_DISPLAY.get(u['after_tier'], u['after_tier'])}** | "
                f"{tval_s} | {conf_s} | {cite_short} |"
            )
    md.append("")
    md.append("## 4. Per-category tier mix — AFTER")
    md.append("")
    by_cat: dict[str, Counter] = defaultdict(Counter)
    for r in after_rows:
        by_cat[(r.get("optimizer_category") or r.get("category") or "unknown")][
            r.get("tonnage_source") or "unknown"
        ] += 1
    md.append("| Category | Total | Tier-1 | Tier-2 | Tier-2.5 | Tier-3 | Tier-4 |")
    md.append("|---|--:|--:|--:|--:|--:|--:|")
    for cat, cnt in sorted(by_cat.items()):
        tot = sum(cnt.values())
        t1 = cnt.get("web_evidence_cited", 0)
        t2 = cnt.get("public_registry_lookup", 0)
        t25 = cnt.get("satellite_size_proxy", 0) + cnt.get("industry_code_inferred", 0)
        t3 = cnt.get("scaled_estimate", 0) + cnt.get("density_model", 0)
        t4 = cnt.get("no_info_extracted", 0)
        md.append(f"| {cat} | {tot} | {t1} | {t2} | {t25} | {t3} | {t4} |")
    md.append("")
    md.append("## 5. What changed at the system level")
    md.append("")
    md.append(
        "- **H1 (CRAG + FLARE + LongRAG)** — every candidate's snippet blob was "
        "regraded by the retrieval evaluator; on `generic_listing` verdicts, "
        "an active follow-up Brave query fired with category-aware capacity "
        "keywords. Any PDF URLs surfaced went through the LongRAG-style 4 K-"
        "token chunker."
    )
    md.append(
        "- **H2.A (multi-registry fan-out)** — every candidate hit BODYB + BODYA "
        "prisma + BODYC + BODYD + AGENCYS in parallel; the validator preferred "
        "median when ≥ 2 sources agreed within ±15 %."
    )
    md.append(
        "- **H2.B (entity-capacity KG)** — every accepted verdict was written "
        "to a persistent SQLite KG; future Example Site runs will short-circuit on "
        "seed-on-load before re-fetching evidence."
    )
    md.append(
        "- **H3.A (Sentinel-2 size proxy)** — opt-in; not enabled in this "
        "sweep unless the run command included `--sentinel`."
    )
    md.append("")
    md.append("---")
    md.append("")
    md.append(
        "_Path-B sweep is deterministic (no LLM tokens consumed) and "
        "TPM-budget-neutral; the per-candidate cost is bounded Brave + "
        "PDF fetches when active-research is enabled._"
    )
    md.append("")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    parser.add_argument("--out",
                        type=Path,
                        default=ROOT / "reports" / "deliverable" / "PATH_B_TIER_LIFT_REPORT.md")
    args = parser.parse_args(argv)
    if not args.registry.exists():
        raise SystemExit(f"registry not found: {args.registry}")
    body = build(args.registry)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(body, encoding="utf-8")
    print(f"wrote {_safe_rel(args.out)}  ({len(body):,} chars)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
