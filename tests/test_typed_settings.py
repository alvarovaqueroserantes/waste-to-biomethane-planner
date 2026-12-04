"""Phase 1C — typed settings + fail-fast boot validation (D-057)."""
from __future__ import annotations

import pytest

from src.config.typed_settings import Settings


def _settings(monkeypatch: pytest.MonkeyPatch, **env: str) -> Settings:
    # Clear the relevant vars first so the test is hermetic.
    for var in (
        "WTB_ENV", "WTB_AUTH_MODE", "WTB_VERIFY_SSL", "WTB_CORP_CA_PEM",
        "WTB_KG_STORE", "WTB_VECTOR_STORE", "WTB_POSTGRES_DSN", "DATABASE_URL",
        "WTB_PGVECTOR_DSN", "WTB_SITESCOUT_FAIL_OPEN", "WTB_CONSTITUTIONAL_STRICT",
        "WTB_OIDC_JWKS_URL", "WTB_OIDC_AUDIENCE", "WTB_OIDC_ISSUER",
    ):
        monkeypatch.delenv(var, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return Settings()


# ── defaults ──────────────────────────────────────────────────────────────


def test_secure_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch)
    assert s.environment == "production"
    assert s.verify_ssl is True
    assert s.auth_mode == "oidc"          # prod default is fail-closed
    assert s.auth_enforced is True
    assert s.sitescout_fail_open is False  # strict default folded from freeze
    assert s.constitutional_strict is True
    assert s.kg_store == "json"


def test_auth_mode_defaults_off_in_development(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, WTB_ENV="development")
    assert s.is_development is True
    assert s.auth_mode == "off"
    assert s.auth_enforced is False


def test_bool_coercion_from_strings(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, WTB_VERIFY_SSL="false", WTB_SITESCOUT_FAIL_OPEN="true",
                  WTB_ENV="development")
    assert s.verify_ssl is False
    assert s.sitescout_fail_open is True


def test_postgres_dsn_alias_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, DATABASE_URL="<REDACTED>h:5432/wtb")
    assert s.postgres_dsn == "<REDACTED>h:5432/wtb"


def test_cors_origin_list(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, WTB_CORS_ORIGINS="https://a.example, https://b.example")
    assert s.cors_origin_list == ["https://a.example", "https://b.example"]


# ── validate_startup ────────────────────────────────────────────────────────


def test_validate_startup_raises_open_auth_in_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, WTB_ENV="production", WTB_AUTH_MODE="off")
    with pytest.raises(RuntimeError):
        s.validate_startup()


def test_validate_startup_raises_tls_off_in_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, WTB_ENV="production", WTB_AUTH_MODE="api_key",
                  WTB_VERIFY_SSL="false")
    with pytest.raises(RuntimeError):
        s.validate_startup()


def test_validate_startup_ok_in_development(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, WTB_ENV="development", WTB_VERIFY_SSL="false")
    assert s.validate_startup() == []  # no fatal issues, no warnings


def test_validate_startup_warns_pg_without_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _settings(monkeypatch, WTB_ENV="development", WTB_KG_STORE="postgres")
    warnings = s.validate_startup()
    assert any("Postgres DSN" in w for w in warnings)
