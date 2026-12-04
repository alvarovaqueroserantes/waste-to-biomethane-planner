"""TD-004 — assertions that Region A-CountryC platform-identity hardcoding
has been replaced with configurable defaults / backend-supplied metadata.

Scope:
  • `BORDER_LATITUDE` is configurable via `WTB_BORDER_LATITUDE` and
    defaults to None (friction off for non-SG/MY deployments).
  • `build_site_dashboard_response` emits `scenarioId`/`cityName`/`citySlug`
    so the frontend adapter does not hardcode them.
  • The frontend adapter file no longer contains the literal Region A-CountryC
    strings as the only source of those fields (they appear only as
    documented fallbacks).
"""
from __future__ import annotations

import importlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Border friction is now optional
# ---------------------------------------------------------------------------


def test_border_latitude_defaults_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """No env var set → friction is OFF (latitude is None)."""
    monkeypatch.delenv("WTB_BORDER_LATITUDE", raising=False)
    import src.config.settings as settings_module
    importlib.reload(settings_module)
    try:
        assert settings_module.config.Hyperparameters.BORDER_LATITUDE is None
    finally:
        # Reload again with empty env to leave a clean state for sibling tests.
        importlib.reload(settings_module)


def test_border_latitude_honors_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Setting `WTB_BORDER_LATITUDE=10.64629` recovers the original SG/MY behavior."""
    monkeypatch.setenv("WTB_BORDER_LATITUDE", "10.64629")
    import src.config.settings as settings_module
    importlib.reload(settings_module)
    try:
        assert settings_module.config.Hyperparameters.BORDER_LATITUDE == 1.465
    finally:
        monkeypatch.delenv("WTB_BORDER_LATITUDE", raising=False)
        importlib.reload(settings_module)


def test_border_friction_multiplier_honors_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WTB_BORDER_FRICTION_MULTIPLIER", "3.0")
    import src.config.settings as settings_module
    importlib.reload(settings_module)
    try:
        assert settings_module.config.Hyperparameters.BORDER_FRICTION_MULTIPLIER == 3.0
    finally:
        monkeypatch.delenv("WTB_BORDER_FRICTION_MULTIPLIER", raising=False)
        importlib.reload(settings_module)


# ---------------------------------------------------------------------------
# Backend response carries scenario identity (no frontend hardcode required)
# ---------------------------------------------------------------------------


def test_build_site_dashboard_response_emits_scenario_identity() -> None:
    """The dashboard response must include `scenarioId`, `cityName`, `citySlug`
    so the frontend adapter never has to hardcode them."""
    from src.api.site_service import build_site_dashboard_response

    bundle: dict = {
        "run_ref": "20260514T100000Z",
        "run_manifest": {"scenario_id": "single_site_demo"},
        "run_status": {"workflow_state": "completed"},
    }
    response = build_site_dashboard_response(bundle)

    assert "scenarioId" in response
    assert "cityName" in response
    assert "citySlug" in response
    # Identity matches the registered scenario, not a hardcoded literal.
    assert response["scenarioId"] == "single_site_demo"
    assert isinstance(response["cityName"], str) and response["cityName"]
    assert isinstance(response["citySlug"], str) and response["citySlug"]


def test_build_site_dashboard_response_unknown_scenario_falls_back() -> None:
    """An unknown scenario id resolves to the default scenario, not a crash."""
    from src.api.site_service import build_site_dashboard_response

    bundle: dict = {
        "run_ref": "20260514T100001Z",
        "run_manifest": {"scenario_id": "nonexistent-scenario-xyz"},
        "run_status": {},
    }
    response = build_site_dashboard_response(bundle)
    # The registry returns the default scenario definition on miss.
    assert isinstance(response["scenarioId"], str)
    assert isinstance(response["cityName"], str)


# ---------------------------------------------------------------------------
# Frontend adapter no longer hardcodes Region A-CountryC as the only source
# ---------------------------------------------------------------------------


def test_frontend_adapter_consumes_backend_scenario_identity() -> None:
    """The Region A literals must appear only as documented fallbacks
    (after `dashboard.cityName ?? ...`), not as the unconditional default."""
    adapter_path = REPO_ROOT / "frontend" / "src" / "lib" / "siteDashboardAdapter.ts"
    source = adapter_path.read_text(encoding="utf-8")
    # The new fallback pattern must exist (proves the wire-up).
    assert "dashboard.cityName ??" in source, (
        "siteDashboardAdapter.ts should pull cityName from the backend payload"
    )
    assert "dashboard.citySlug ??" in source, (
        "siteDashboardAdapter.ts should pull citySlug from the backend payload"
    )
    # The hardcoded literals are not present as raw `cityName:`/`citySlug:`
    # values — only as the optional-chaining fallback ('?? "Region A..."').
    bad_meta_field = "cityName: 'Region A-CountryC Macro Region',"
    assert bad_meta_field not in source, (
        "Old hardcoded `cityName: 'Region A-CountryC Macro Region'` literal "
        "must be removed from the meta builder."
    )
    bad_slug_field = "citySlug: 'region_a_countryc_macro_region',"
    assert bad_slug_field not in source, (
        "Old hardcoded `citySlug:` literal must be removed from the meta builder."
    )


def test_frontend_dashboard_response_interface_exposes_scenario_fields() -> None:
    """The TypeScript interface must declare the new optional fields so
    callers compile against the upgraded contract."""
    adapter_path = REPO_ROOT / "frontend" / "src" / "lib" / "siteDashboardAdapter.ts"
    source = adapter_path.read_text(encoding="utf-8")
    assert "scenarioId?:" in source
    assert "cityName?:" in source
    assert "citySlug?:" in source
