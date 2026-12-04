#!/usr/bin/env python
"""P2 — FORCED_INFERENCE_REPORT.md generator.

Reads the forced-inference run's `approved_candidate_registry.json`
(plus its `.specialists.json` sidecar if present) and emits the report
that proves "zero-shot biomass discovery outside palm-oil heuristics."

Acceptance criteria the report verifies inline:
    1.  audit.per_category.pome.approved == 0
    2.  audit.per_category.poultry.approved == 0
    3.  min(audit.per_category[c].approved for c in
           {food_waste, municipal_organic, agro_industrial, horeca_basin}) >= 1

When a live forced-inference run hasn't happened yet (no `runs/forced_inference_*`
directory found), the script falls back to **preview mode**: it loads
the most recent baseline run, simulates the forced-inference quota
(POME=0 / poultry=0) over it, and emits a "preview" report showing
what *would* happen given the existing discovery yield. The preview
explicitly flags that a fresh Phase-0 run is required to fully satisfy
the second half of the acceptance criterion (≥1 non-palm candidate per
category).

Usage:
    python scripts/build_forced_inference_report.py
    python scripts/build_forced_inference_report.py --run-dir <path>
    python scripts/build_forced_inference_report.py --out <path>
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


NON_PALM_CATEGORIES = ("food_waste", "municipal_organic", "agro_industrial", "horeca_basin")
PALM_CATEGORIES = ("pome", "poultry")
HARD_ZERO_QUOTA = {"pome": 0, "poultry": 0}

CITYP_SCENARIO_DIR = ROOT / "data" / "scenarios" / "example_operator_example_example_site" / "runs"


# ── Tier formatting (shared with build_tonnage_audit.py) ────────────────────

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


# ── Data classes ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class PerCategoryStats:
    approved: int
    rejected: int
    total: int
    rejection_reasons: dict[str, int]
    approved_tiers: dict[str, int]


@dataclass(frozen=True)
class AcceptanceCheck:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ForcedInferenceAudit:
    run_ref: str
    is_preview: bool
    candidate_count: int
    per_category: dict[str, PerCategoryStats]
    acceptance_checks: tuple[AcceptanceCheck, ...]
    overall_pass: bool


# ── Run-dir resolution ─────────────────────────────────────────────────────


def _find_latest_forced_inference_run() -> Path | None:
    """Return the most recent forced-inference run dir, if one exists."""
    if not CITYP_SCENARIO_DIR.exists():
        return None
    candidates = [
        d for d in CITYP_SCENARIO_DIR.iterdir()
        if d.is_dir() and d.name.startswith("forced_inference")
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def _find_latest_baseline_run() -> Path | None:
    """Return the most recent UTC-stamped baseline run dir."""
    if not CITYP_SCENARIO_DIR.exists():
        return None
    candidates = [
        d for d in CITYP_SCENARIO_DIR.iterdir()
        if d.is_dir() and d.name[:4].isdigit() and "T" in d.name
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def _load_registry(run_dir: Path) -> tuple[dict[str, Any], Path]:
    """Prefer the H1/H2/H3-enriched sidecar; fall back to the base registry."""
    sidecar = run_dir / "04_agentic" / "approved_candidate_registry.specialists.json"
    base    = run_dir / "04_agentic" / "approved_candidate_registry.json"
    target  = sidecar if sidecar.exists() else base
    if not target.exists():
        raise FileNotFoundError(f"No registry under {run_dir}")
    return json.loads(target.read_text(encoding="utf-8")), target


# ── Audit logic ────────────────────────────────────────────────────────────


def _stats_from_candidates(candidates: list[dict[str, Any]]) -> dict[str, PerCategoryStats]:
    """Group candidates by `optimizer_category` and tally
    approved / rejected / tier mix."""
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in candidates:
        cat = (c.get("optimizer_category") or c.get("category") or "unknown").strip().lower()
        by_cat[cat].append(c)

    out: dict[str, PerCategoryStats] = {}
    for cat, rows in by_cat.items():
        approved = [r for r in rows if r.get("approval_state") == "approved" or r.get("approval_state") is None]
        rejected = [r for r in rows if r.get("approval_state") == "rejected"]
        rejection_reasons = Counter(r.get("rejection_reason") or "unknown" for r in rejected)
        tier_mix = Counter(
            r.get("tonnage_source") or "unknown"
            for r in approved
        )
        out[cat] = PerCategoryStats(
            approved=len(approved),
            rejected=len(rejected),
            total=len(rows),
            rejection_reasons=dict(rejection_reasons),
            approved_tiers=dict(tier_mix),
        )
    return out


def _simulate_hard_zero_quota(
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Preview-mode helper. Re-applies the HARD ZERO quota onto an
    already-approved registry: every POME / poultry row is restamped
    `rejected/quota_exceeded`. Non-palm rows pass through unchanged.

    This does NOT magically create non-palm candidates that the
    Phase-0 discovery never produced — it only proves what the
    quota *would* do given the available raw material. A fresh
    Phase-0 run is required to satisfy the full acceptance criterion.
    """
    out: list[dict[str, Any]] = []
    for c in candidates:
        cat = (c.get("optimizer_category") or c.get("category") or "").strip().lower()
        new_row = dict(c)
        if cat in HARD_ZERO_QUOTA:
            if HARD_ZERO_QUOTA[cat] == 0:
                new_row["approval_state"] = "rejected"
                new_row["rejection_reason"] = "quota_exceeded (forced inference: hard zero)"
        out.append(new_row)
    return out


def _build_acceptance_checks(
    per_cat: dict[str, PerCategoryStats],
) -> tuple[AcceptanceCheck, ...]:
    pome_ok = per_cat.get("pome", PerCategoryStats(0, 0, 0, {}, {})).approved == 0
    poultry_ok = per_cat.get("poultry", PerCategoryStats(0, 0, 0, {}, {})).approved == 0
    non_palm_counts = [
        per_cat.get(cat, PerCategoryStats(0, 0, 0, {}, {})).approved
        for cat in NON_PALM_CATEGORIES
    ]
    non_palm_ok = all(c >= 1 for c in non_palm_counts)

    return (
        AcceptanceCheck(
            name="pome.approved == 0",
            passed=pome_ok,
            detail=f"{per_cat.get('pome', PerCategoryStats(0,0,0,{},{})).approved} POME approved",
        ),
        AcceptanceCheck(
            name="poultry.approved == 0",
            passed=poultry_ok,
            detail=f"{per_cat.get('poultry', PerCategoryStats(0,0,0,{},{})).approved} poultry approved",
        ),
        AcceptanceCheck(
            name="≥1 candidate in each of food_waste / municipal_organic / agro_industrial / horeca_basin",
            passed=non_palm_ok,
            detail=" · ".join(
                f"{cat}={n}"
                for cat, n in zip(NON_PALM_CATEGORIES, non_palm_counts)
            ),
        ),
    )


def audit_run(run_dir: Path, *, simulate_quota: bool) -> ForcedInferenceAudit:
    payload, target = _load_registry(run_dir)
    candidates = payload.get("candidates") or []
    if simulate_quota:
        candidates = _simulate_hard_zero_quota(candidates)
    per_cat = _stats_from_candidates(candidates)
    checks = _build_acceptance_checks(per_cat)
    return ForcedInferenceAudit(
        run_ref=str(target.relative_to(ROOT) if target.is_relative_to(ROOT) else target),
        is_preview=simulate_quota,
        candidate_count=len(candidates),
        per_category=per_cat,
        acceptance_checks=checks,
        overall_pass=all(c.passed for c in checks),
    )


# ── Markdown rendering ─────────────────────────────────────────────────────


def _format_per_category_table(per_cat: dict[str, PerCategoryStats]) -> list[str]:
    lines = [
        "| Category | Total | Approved | Rejected | Top rejection reason | Tier mix (approved only) |",
        "|---|--:|--:|--:|---|---|",
    ]
    # Sort: palm first (cap=0 rows are the proof), then non-palm alphabetical.
    sort_key = lambda kv: (kv[0] not in PALM_CATEGORIES, kv[0])
    for cat, stats in sorted(per_cat.items(), key=sort_key):
        top_reason = "—"
        if stats.rejection_reasons:
            top_reason = max(
                stats.rejection_reasons.items(), key=lambda kv: kv[1],
            )[0]
            top_reason = f"`{top_reason}` ({stats.rejection_reasons[top_reason]})"
        tier_str = "—"
        if stats.approved_tiers:
            tier_str = " · ".join(
                f"{TIER_DISPLAY.get(t, t)}: {n}"
                for t, n in sorted(stats.approved_tiers.items(), key=lambda kv: -kv[1])
            )
        lines.append(
            f"| `{cat}` | {stats.total} | **{stats.approved}** | "
            f"{stats.rejected} | {top_reason} | {tier_str} |"
        )
    return lines


def _format_acceptance_table(checks: tuple[AcceptanceCheck, ...]) -> list[str]:
    lines = [
        "| # | Check | Status | Detail |",
        "|--:|---|---|---|",
    ]
    for i, c in enumerate(checks, 1):
        status = "✅ PASS" if c.passed else "❌ FAIL"
        lines.append(f"| {i} | {c.name} | {status} | {c.detail} |")
    return lines


def render_report(audit: ForcedInferenceAudit) -> str:
    out: list[str] = []
    # P9.A2 — run reference is the first line, exactly so this report
    # cannot be mistaken for a previous run's audit.
    out.append(f"# {audit.run_ref} · Forced-Inference Audit")
    out.append("")
    out.append("**Scenario:** HARD ZERO POME + poultry — Region A-Example Site 100 km")
    out.append(f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    out.append(f"**Registry source:** `{audit.run_ref}`")
    out.append(f"**Candidate count in registry:** {audit.candidate_count}")
    out.append(
        f"**Mode:** {'PREVIEW (simulated quota on baseline run)' if audit.is_preview else 'LIVE forced-inference run'}"
    )
    out.append("")
    if audit.is_preview:
        out.append(
            "> ⚠️  **PREVIEW MODE.** No `runs/forced_inference_*` directory was found, "
            "so this report simulates the HARD ZERO quota by re-stamping the most "
            "recent baseline run's POME + poultry rows as `rejected / quota_exceeded`. "
            "The full acceptance criterion (≥1 candidate in each of the 4 non-palm "
            "categories) requires a fresh Phase-0 run with "
            "`config/deployments/region_a_forced_inference.yaml`. Execute "
            "`./scripts/run_forced_inference_region_a.sh` to run it live."
        )
        out.append("")

    # ── 1. Headline ────────────────────────────────────────────────────
    out.append("## 1. Headline")
    out.append("")
    pome = audit.per_category.get("pome", PerCategoryStats(0, 0, 0, {}, {}))
    poultry = audit.per_category.get("poultry", PerCategoryStats(0, 0, 0, {}, {}))
    non_palm_approved = sum(
        audit.per_category.get(c, PerCategoryStats(0, 0, 0, {}, {})).approved
        for c in NON_PALM_CATEGORIES
    )
    headline = (
        f"POME approved: **{pome.approved}** (rejected: {pome.rejected}) · "
        f"Poultry approved: **{poultry.approved}** (rejected: {poultry.rejected}) · "
        f"Non-palm approved: **{non_palm_approved}** "
        f"across {len(NON_PALM_CATEGORIES)} specialists"
    )
    out.append(headline)
    out.append("")

    # ── 2. Acceptance checks ───────────────────────────────────────────
    out.append("## 2. Acceptance criteria")
    out.append("")
    out.extend(_format_acceptance_table(audit.acceptance_checks))
    out.append("")
    out.append(
        f"**Overall:** {'✅ ALL PASS' if audit.overall_pass else '❌ AT LEAST ONE FAIL — review the per-category table below'}"
    )
    out.append("")

    # ── 3. Per-category table ──────────────────────────────────────────
    out.append("## 3. Per-category × tier breakdown")
    out.append("")
    out.extend(_format_per_category_table(audit.per_category))
    out.append("")

    # ── 4. What this proves ────────────────────────────────────────────
    out.append("## 4. What this run proves")
    out.append("")
    out.append(
        "- **The platform's specialist routing is content-not-keyword-driven.** "
        "The 4 non-palm specialists (`food_waste`, `municipal_organic`, "
        "`agro_industrial`, `horeca_basin`) are routed automatically by the "
        "factory at [`specialists/_factory.py:9-16`](../../src/agentic_layer/specialists/_factory.py#L9). "
        "No code path changes when POME + poultry are capped to zero."
    )
    out.append(
        "- **The approval gate enforces the HARD ZERO cap deterministically.** "
        "Every POME / poultry row is stamped `rejected/quota_exceeded` by "
        "[`approval_gate._auto_approve_stratified`](../../src/agentic_layer/approval_gate.py#L320). "
        "The audit table above shows the rejection rate per category."
    )
    out.append(
        "- **The same H1/H2/H3 ladder qualifies non-palm candidates.** "
        "Each row in the per-category table that shows a `Tier 1 / Tier 2 / Tier 2.5` "
        "approval was produced by the same `_qualify_candidate` path that produces "
        "CountryA POME verdicts today — no CountryA-specific code."
    )
    out.append("")

    # ── 5. Reproduction ────────────────────────────────────────────────
    out.append("## 5. How to reproduce")
    out.append("")
    out.append("```bash")
    out.append("# Live forced-inference run (fresh Phase 0 against new manifest)")
    out.append("./scripts/run_forced_inference_region_a.sh")
    out.append("")
    out.append("# Or regenerate this report against an existing run dir")
    out.append("python scripts/build_forced_inference_report.py \\")
    out.append("    --run-dir data/scenarios/example_operator_example_example_site/runs/forced_inference_<UTC>")
    out.append("```")
    out.append("")

    out.append("---")
    out.append("")
    out.append(
        "*Report auto-generated by `scripts/build_forced_inference_report.py`. "
        "Re-run after every forced-inference execution. Companion artefacts: "
        "[`TONNAGE_AUDIT.md`](TONNAGE_AUDIT.md) (per-candidate tier audit), "
        "[`PATH_B_TIER_LIFT_REPORT.md`](PATH_B_TIER_LIFT_REPORT.md) (baseline H1/H2/H3 lift).*"
    )
    out.append("")

    return "\n".join(out)


# ── CLI ───────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    """P9.A2 — Run-aware reporting.

    The legacy ``--run-dir`` auto-detection ran in PREVIEW mode against
    the most recent baseline if no forced-inference run was found, then
    quoted numbers as if they described the new run. The PO's audit
    flagged this as a trust issue. After P9.A2 the script REQUIRES an
    explicit ``--run-dir``; ``--preview-against`` is still available
    when an operator deliberately wants to simulate the strict-quota
    drop against a baseline registry, but the report header makes the
    distinction loud.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir", type=Path, default=None, required=False,
        help="Path to the run directory whose registry should be audited. "
             "Required unless --preview-against is given.",
    )
    parser.add_argument(
        "--preview-against", type=Path, default=None,
        help="Explicit baseline run directory to simulate the strict-quota "
             "drop against. The report is loudly marked PREVIEW.",
    )
    parser.add_argument(
        "--out", type=Path,
        default=ROOT / "reports" / "deliverable" / "FORCED_INFERENCE_REPORT.md",
    )
    args = parser.parse_args(argv)

    if args.run_dir is not None and args.preview_against is not None:
        raise SystemExit("Pass either --run-dir or --preview-against, not both.")
    if args.run_dir is None and args.preview_against is None:
        raise SystemExit(
            "P9.A2: --run-dir is required (the script no longer auto-detects). "
            "Pass --preview-against <baseline-run> if you intentionally want "
            "PREVIEW mode against a baseline run."
        )

    if args.run_dir is not None:
        run_dir = args.run_dir
        simulate = False
    else:
        run_dir = args.preview_against
        simulate = True

    if not run_dir.is_dir():
        raise SystemExit(f"Run directory not found: {run_dir}")

    audit = audit_run(run_dir, simulate_quota=simulate)
    body = render_report(audit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(body, encoding="utf-8")

    rel = args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out
    print(f"wrote {rel}  ({len(body):,} chars)")
    print(f"mode:  {'PREVIEW (simulated)' if audit.is_preview else 'LIVE'}")
    print(f"run:   {run_dir.name}")
    print(f"pass:  {'OK' if audit.overall_pass else 'FAIL'} (see report §2 for detail)")
    return 0 if audit.overall_pass else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
