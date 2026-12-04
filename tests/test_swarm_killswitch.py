"""USD kill-switch wiring — pre-cycle pause + post-cycle spend sync (point A)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.runtime.llm_telemetry import record_llm_call, reset_llm_metrics
from src.runtime.swarm.conductor import SwarmConductor
from src.runtime.swarm.config import SwarmConfig, SwarmMode


@pytest.fixture(autouse=True)
def _clean_metrics():
    reset_llm_metrics()
    yield
    reset_llm_metrics()


class _StubKG:
    def get_hints_for_geography(self, *, country_iso2=None, feedstock_category=None):
        return []


def _conductor(tmp_path, **overrides) -> SwarmConductor:
    cfg = SwarmConfig(
        enabled=True,
        mode=SwarmMode.SHADOW,
        feedstocks=("poultry",),
        country_iso2="MY",
        languages=("en",),
        daily_budget_units=1000.0,
        runtime_dir=tmp_path,
    )
    return SwarmConductor(replace(cfg, **overrides), kg_store=_StubKG())


def test_kill_switch_pauses_cycle_without_spending(tmp_path):
    conductor = _conductor(tmp_path, daily_budget_usd=1.0)
    conductor._budget.record_usd(1.5, provider="llm")  # over the $1 ceiling
    cycle = conductor.run_cycle()
    assert cycle.paused is True
    assert cycle.desks_run == 0
    assert cycle.reports == []
    assert cycle.to_dict()["paused"] is True


def test_cycle_below_ceiling_runs_and_is_not_paused(tmp_path):
    conductor = _conductor(tmp_path, daily_budget_usd=100.0)
    cycle = conductor.run_cycle()
    assert cycle.paused is False
    assert cycle.desks_run >= 1


def test_cycle_feeds_llm_usd_into_ledger(tmp_path):
    conductor = _conductor(tmp_path, daily_budget_usd=0.0)  # inert ceiling → never pauses
    # Simulate LLM spend during the cycle (after the conductor baselined at 0).
    record_llm_call(
        provider="claude",
        model="claude-opus-4-8",
        role="debate",
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        latency_ms=1.0,
        ok=True,
    )
    cycle = conductor.run_cycle()
    assert cycle.spent_usd_today > 0  # the LLM $ delta was recorded
    assert conductor._budget.spent_usd_by_provider().get("llm", 0.0) > 0


def test_provider_units_converted_to_usd(tmp_path):
    conductor = _conductor(tmp_path, daily_budget_units=1000.0, usd_per_cost_unit=0.05)
    conductor._budget.record(10.0)  # 10 cost-units of provider spend
    conductor._sync_spend_to_budget(units_before=0.0)
    assert conductor._budget.spent_usd_by_provider().get("google") == pytest.approx(0.5)


def test_llm_delta_only_records_new_spend(tmp_path):
    conductor = _conductor(tmp_path, daily_budget_usd=0.0)
    record_llm_call(
        provider="deepseek",
        model="deepseek-chat",
        role="qualify",
        input_tokens=1_000_000,
        output_tokens=0,
        latency_ms=1.0,
        ok=True,
    )
    conductor.run_cycle()
    first = conductor._budget.spent_usd_today()
    # No new LLM calls → the next cycle records no additional LLM $.
    conductor.run_cycle()
    assert conductor._budget.spent_usd_today() == pytest.approx(first)
