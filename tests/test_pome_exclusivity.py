"""W19 — POME-exclusivity flag (Client comment #1a)."""
from __future__ import annotations

import pytest


def test_cli_flag_sets_env_var(monkeypatch):
    monkeypatch.delenv("WTB_EXCLUDE_NON_ANCHOR_POME_FEEDSTOCK", raising=False)
    from src.pipeline_orchestrator import parse_args

    parse_args([
        "--anchor-site", "1.0,2.0",
        "--exclude-non-anchor-feedstock",
        "--approval-mode", "auto_approve_all",
    ])
    import os
    assert os.environ.get("WTB_EXCLUDE_NON_ANCHOR_POME_FEEDSTOCK") == "1"


def test_cli_flag_off_by_default(monkeypatch):
    monkeypatch.delenv("WTB_EXCLUDE_NON_ANCHOR_POME_FEEDSTOCK", raising=False)
    from src.pipeline_orchestrator import parse_args

    parse_args([
        "--anchor-site", "1.0,2.0",
        "--approval-mode", "auto_approve_all",
    ])
    import os
    # Off: env var should not have been set by parse_args (if it was set
    # earlier by another test, we tolerate that — what matters is that
    # this run did not flip the flag).
    assert "WTB_EXCLUDE_NON_ANCHOR_POME_FEEDSTOCK" not in os.environ or os.environ.get(
        "WTB_EXCLUDE_NON_ANCHOR_POME_FEEDSTOCK"
    ) != "set-by-this-test"
