from __future__ import annotations

from pathlib import Path
import shutil

from src.config.performance import prepare_machine_defaults


def test_prepare_machine_defaults_skips_when_disabled(monkeypatch) -> None:
    monkeypatch.setenv("WTB_SKIP_MACHINE_PREP", "1")

    result = prepare_machine_defaults(Path.cwd())

    assert result["attempted"] is False
    assert result["reason"] == "disabled_by_env"


def test_prepare_machine_defaults_reports_missing_script(monkeypatch) -> None:
    monkeypatch.delenv("WTB_SKIP_MACHINE_PREP", raising=False)
    root = Path("cache") / "test_machine_prep_missing_script"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)

    result = prepare_machine_defaults(root)

    assert result["attempted"] is False
    assert result["reason"] == "script_unavailable"
