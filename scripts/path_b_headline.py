#!/usr/bin/env python
"""Path-B Headline Metric — one-liner for the PO conversation.

Reads the before-and-after registries for a given Example Site run and prints
a single line summarising the tier shift (and a couple of supporting
shares) so the PO doesn't have to skim the full PATH_B_TIER_LIFT_REPORT.

Usage:
    python scripts/path_b_headline.py \\
        data/scenarios/example_operator_example_example_site/runs/<run>/04_agentic/approved_candidate_registry.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _share(counter: Counter, key: str, total: int) -> float:
    return (counter.get(key, 0) / total * 100.0) if total else 0.0


def headline(registry_path: Path) -> str:
    before = json.loads(registry_path.read_text(encoding="utf-8"))
    after_path = registry_path.with_suffix(".specialists.json")
    if not after_path.exists():
        raise SystemExit(f"after-sweep file missing at {after_path}")
    after = json.loads(after_path.read_text(encoding="utf-8"))

    bcands = before.get("candidates") or []
    acands = after.get("candidates") or []
    btiers = Counter(c.get("tonnage_source") for c in bcands)
    atiers = Counter(c.get("tonnage_source") for c in acands)
    btot = len(bcands) or 1
    atot = len(acands) or 1

    bt1 = _share(btiers, "web_evidence_cited", btot)
    at1 = _share(atiers, "web_evidence_cited", atot)
    bt2 = _share(btiers, "public_registry_lookup", btot)
    at2 = _share(atiers, "public_registry_lookup", atot)
    bt25 = _share(btiers, "satellite_size_proxy", btot)
    at25 = _share(atiers, "satellite_size_proxy", atot)
    bt3 = _share(btiers, "scaled_estimate", btot)
    at3 = _share(atiers, "scaled_estimate", atot)

    # Sourced = Tier 1 + Tier 2 + Tier 2.5 satellite — every one carries
    # a real citation or a satellite-scene ID.
    b_sourced = bt1 + bt2 + bt25
    a_sourced = at1 + at2 + at25

    return (
        f"PATH-B: Tier-1 {bt1:.1f}% → {at1:.1f}%  |  "
        f"Tier-2 {bt2:.1f}% → {at2:.1f}%  |  "
        f"Tier-2.5 (Sentinel) {bt25:.1f}% → {at25:.1f}%  |  "
        f"Sourced (T1+T2+T2.5) {b_sourced:.1f}% → {a_sourced:.1f}%  |  "
        f"Tier-3 (factor scaling) {bt3:.1f}% → {at3:.1f}%"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    args = parser.parse_args(argv)
    if not args.registry.exists():
        raise SystemExit(f"registry not found: {args.registry}")
    print(headline(args.registry))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
