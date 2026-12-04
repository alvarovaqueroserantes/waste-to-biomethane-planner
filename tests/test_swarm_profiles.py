"""M8 tests — swarm run profiles + SE-Asia profile → config + shadow dry-run."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from src.runtime.swarm import profiles
from src.runtime.swarm.conductor import SwarmConductor
from src.runtime.swarm.config import SwarmConfig, SwarmMode


def test_se_asia_profile_listed_and_loads():
    assert "se_asia" in profiles.list_profiles()
    env = profiles.load_profile("se_asia")
    assert env["WTB_SWARM_REGION_SOURCE"] == "global"
    assert env["WTB_SWARM_CONTINENT_ORDER"] == "asia"
    assert env["WTB_SWARM_MODE"] == "shadow"  # safe default
    assert env["WTB_SWARM_DAILY_BUDGET_UNITS"] == "3000"
    assert env["WTB_SWARM_DAILY_USD_CEILING"] == "25"


def test_unknown_profile_raises():
    with pytest.raises(FileNotFoundError):
        profiles.load_profile("does_not_exist")


def test_se_asia_full_is_exhaustive_self_extending_time_bounded():
    env = profiles.load_profile("se_asia_full")
    assert set(env["WTB_SWARM_FEEDSTOCKS"].split(",")) == {
        "pome", "poultry", "food_waste", "municipal_organic", "agro_industrial", "horeca_basin",
    }
    assert env["WTB_SWARM_FEEDSTOCK_UNION"] == "1"   # all six everywhere
    assert env["WTB_SWARM_TYPE_DETECTION"] == "1"    # + detect novel
    assert env["WTB_SWARM_AUTO_CREATE_EXPERTS"] == "1"  # + A3 build experts
    assert env["WTB_SWARM_DAILY_USD_CEILING"] == "0"    # no money cap
    assert env["WTB_SWARM_MAX_RUNTIME_HOURS"] == "12"   # stop by time
    # SE-Asia focus + cross-run Neo4j accumulation are wired in.
    assert set(env["WTB_SWARM_COUNTRY_ALLOWLIST"].split(",")) == {
        "MY", "ID", "TH", "VN", "PH", "SG", "KH", "LA", "MM", "BN", "TL",
    }
    assert env["WTB_KG_CROSS_RUN_WRITEBACK"] == "1"
    assert env["WTB_KG_REVERSE_GEOCODE"] == "1"


def test_feedstock_union_runs_all_configured_plus_flags_novel():
    cfg = SwarmConfig(
        enabled=True,
        mode=SwarmMode.SHADOW,
        feedstocks=("pome", "poultry", "food_waste", "municipal_organic", "agro_industrial", "horeca_basin"),
        country_iso2="MY",
        type_detection=True,
        feedstock_union=True,
    )

    class _Detector:
        def detect(self, **_kw):
            return [
                SimpleNamespace(category="poultry"),            # known → already in the union
                SimpleNamespace(category="brewery_spent_grain"),  # novel → A3 queue
            ]

    conductor = SwarmConductor(
        cfg,
        kg_store=SimpleNamespace(get_hints_for_geography=lambda **_k: []),
        type_detector=_Detector(),
    )
    feedstocks = conductor._feedstocks_for(
        latitude=1.5, longitude=103.7, country_iso2="MY", continent="asia"
    )
    assert len(feedstocks) == 6  # every configured specialist runs
    assert "brewery_spent_grain" in conductor._cycle_unsupported  # novel → A3


def test_profile_maps_to_swarm_config(monkeypatch):
    for key, value in profiles.load_profile("se_asia").items():
        monkeypatch.setenv(key, value)
    cfg = SwarmConfig.from_env()
    assert cfg.enabled is True
    assert cfg.mode is SwarmMode.SHADOW
    assert cfg.region_source == "global"
    assert cfg.continent_order[0] == "asia"
    assert cfg.land_filter == "google"
    assert cfg.country_allowlist == frozenset({"MY", "ID", "TH", "VN", "PH", "SG", "KH", "LA", "MM", "BN", "TL"})
    assert cfg.type_detection is True
    assert cfg.auto_create_experts is True
    assert cfg.region_concurrency == 3
    assert cfg.desk_concurrency == 2
    assert cfg.subagent_dag is True
    assert cfg.daily_budget_units == 3000.0  # raised so the $ kill-switch is the binding cap
    assert cfg.daily_budget_usd == 25.0


def test_apply_profile_setdefault_lets_operator_win():
    snapshot = dict(os.environ)
    try:
        os.environ["WTB_SWARM_MODE"] = "live"  # operator override set first
        applied = profiles.apply_profile("se_asia")  # setdefault — must not clobber
        assert applied["WTB_SWARM_MODE"] == "shadow"  # the profile's value
        assert os.environ["WTB_SWARM_MODE"] == "live"  # but the env keeps the override
        assert os.environ["WTB_SWARM_REGION_SOURCE"] == "global"  # unset key took the profile
    finally:
        os.environ.clear()
        os.environ.update(snapshot)


def test_as_shell_exports_uses_setdefault_form():
    text = profiles.as_shell_exports("se_asia")
    lines = text.splitlines()
    assert all(line.startswith("export ") for line in lines)
    # setdefault semantics: ${VAR:-value} so an operator-set var wins.
    assert 'export WTB_SWARM_REGION_SOURCE="${WTB_SWARM_REGION_SOURCE:-global}"' in lines
    assert 'export WTB_SWARM_MODE="${WTB_SWARM_MODE:-shadow}"' in lines


def test_shell_exports_let_operator_override_in_a_subshell():
    import subprocess

    exports = profiles.as_shell_exports("se_asia")
    # Operator sets MODE=live BEFORE sourcing the profile → live must survive.
    script = f'export WTB_SWARM_MODE=live\n{exports}\necho "$WTB_SWARM_MODE $WTB_SWARM_REGION_SOURCE"'
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout.strip()
    assert out == "live global"  # operator's mode wins; unset region takes the profile


def test_cli_list_and_export(capsys):
    assert profiles.main(["--list"]) == 0
    assert "se_asia" in capsys.readouterr().out
    assert profiles.main(["--export", "se_asia"]) == 0
    assert 'export WTB_SWARM_MODE="${WTB_SWARM_MODE:-shadow}"' in capsys.readouterr().out
    assert profiles.main(["--show", "nope"]) == 1


# ── shadow dry-run: prove the loop runs with the profile knobs, zero spend ──
class _StubKG:
    def get_hints_for_geography(self, *, country_iso2=None, feedstock_category=None):
        return [SimpleNamespace(canonical_name="Known Mill")]


def test_shadow_dry_run_with_profile_knobs(tmp_path, monkeypatch):
    # Apply the profile, then force the safe/offline knobs for a hermetic cycle:
    # fixed region source (no H3/Google), no expert writes, parallel + DAG on.
    for key, value in profiles.load_profile("se_asia").items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("WTB_SWARM_REGION_SOURCE", "fixed")
    monkeypatch.setenv("WTB_SWARM_AUTO_CREATE_EXPERTS", "0")
    monkeypatch.setenv("WTB_SWARM_TYPE_DETECTION", "0")
    monkeypatch.setenv("WTB_SWARM_FEEDSTOCKS", "poultry,food_waste")

    cfg = SwarmConfig.from_env()
    cfg = SwarmConfig(**{**cfg.__dict__, "runtime_dir": tmp_path})
    conductor = SwarmConductor(cfg, kg_store=_StubKG())
    cycle = conductor.run_cycle()

    assert cycle.mode == "shadow"
    assert cycle.desks_run >= 1
    assert all(r.action == "planned" for r in cycle.reports)
    # zero spend in shadow; the DAG annotation is present (subagent_dag=1)
    assert conductor._budget.spent_usd_today() == 0.0
    assert all(len(r.subagents) == 4 for r in cycle.reports)
