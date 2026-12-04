"""Tests for the H3.B ReAct loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from src.agentic_layer.agents.sitescout_react_agent import (
    SiteScoutReActAgent,
    ReActAction,
    get_sitescout_react_agent,
)
from src.agentic_layer.services.entity_capacity_kg import (
    get_entity_capacity_kg,
    reset_entity_capacity_kg_singleton,
)


@pytest.fixture(autouse=True)
def _reset_kg_singleton(tmp_path, monkeypatch):
    """Isolate each test from the live KG by pointing at a tmp DB."""
    monkeypatch.setenv("WTB_ENTITY_CAPACITY_KG_PATH", str(tmp_path / "kg.sqlite3"))
    reset_entity_capacity_kg_singleton()
    yield
    reset_entity_capacity_kg_singleton()


@pytest.fixture
def agent() -> SiteScoutReActAgent:
    return SiteScoutReActAgent()


# ── KG fast path ─────────────────────────────────────────────────────────────

def test_react_loop_returns_kg_hit_when_seeded(agent):
    """Pre-seed the KG and confirm step 1 returns immediately."""
    kg = get_entity_capacity_kg()
    kg.upsert(
        canonical_name="peerj example_site",
        h3_r10_cell="kg_test_cell",
        category="pome",
        estimated_t_per_month=13500.0,
        confidence=0.80,
        tonnage_source="public_registry_lookup",
        citation="seed",
        sources=["bodyb", "bodya"],
        run_ref="prev_run",
    )
    candidate = {
        "company_name": "Peer B Example Site",
        "lat": 1.7393, "lon": 20.5,
        "category": "pome",
    }
    result = agent.run(candidate, category="pome")
    assert result.success
    assert result.t_per_month == 13500.0
    assert result.tonnage_source == "public_registry_lookup"
    # Only 1 step — short-circuit on KG hit.
    assert len(result.steps) == 1
    assert result.steps[0].action == ReActAction.QUERY_KG


# ── Registry fan-out path ────────────────────────────────────────────────────

_BODYB_CSV = Path(__file__).resolve().parents[1] / "data" / "04_external" / "bodyb_licensed_mills_2024.csv"


@pytest.mark.skipif(
    not _BODYB_CSV.exists(),
    reason="registry CSVs live in the gitignored data/04_external/ (not in clones or CI)",
)
def test_react_loop_uses_registry_fanout_when_kg_misses(agent):
    """No KG record → step 2 hits the fan-out (Peer B Example Site is in 5 registries)."""
    candidate = {
        "company_name": "Peer B Holdings Example Site",
        "lat": 1.7393, "lon": 20.5,
        "category": "pome",
    }
    result = agent.run(candidate, category="pome")
    assert result.success
    assert result.t_per_month is not None
    assert result.tonnage_source == "public_registry_lookup"
    # Steps: KG (miss) → registry (hit)
    assert len(result.steps) == 2
    assert result.steps[0].action == ReActAction.QUERY_KG
    assert result.steps[1].action == ReActAction.LOOKUP_REGISTRY


# ── Sentinel-2 fallback ──────────────────────────────────────────────────────

def test_react_loop_uses_sentinel_when_kg_and_registry_miss(monkeypatch, agent):
    monkeypatch.setenv("WTB_H3_SENTINEL_SIZE_PROXY", "true")
    candidate = {
        "company_name": "Unknown Mill",
        "lat": 5.5, "lon": 102.0,
        "category": "pome",
        "sentinel2_footprint_ha": 4.5,  # an observed footprint
    }
    result = agent.run(candidate, category="pome")
    assert result.success
    assert result.t_per_month is not None
    assert result.tonnage_source == "satellite_size_proxy"
    # Steps: KG (miss) → registry (miss) → sentinel (hit)
    assert len(result.steps) == 3
    assert result.steps[2].action == ReActAction.COMPUTE_SENTINEL


def test_react_loop_never_reaches_the_satellite_tier_without_an_observed_footprint(monkeypatch, agent):
    """No footprint on the candidate and no scene → the Sentinel step misses. A coordinate hash used to
    hit here and was reported as `satellite_size_proxy` evidence (Deliverable 4 sweep)."""
    import src.agentic_layer.services.sentinel_fetcher as sentinel_fetcher

    class _NoScene:
        def fetch(self, **_kwargs):
            return None

    monkeypatch.setattr(sentinel_fetcher, "CachedSentinel2Fetcher", _NoScene)
    monkeypatch.setenv("WTB_H3_SENTINEL_SIZE_PROXY", "true")
    candidate = {"company_name": "Unknown Mill", "lat": 5.5, "lon": 102.0, "category": "pome"}
    result = agent.run(candidate, category="pome")
    assert result.tonnage_source != "satellite_size_proxy"
    sentinel_steps = [s for s in result.steps if s.action == ReActAction.COMPUTE_SENTINEL]
    assert sentinel_steps and sentinel_steps[0].observation.get("hit") is False


# ── Factor scaling fall-through ──────────────────────────────────────────────

def test_react_loop_falls_through_to_factor_scaling(agent):
    """Disabled Sentinel + unknown operator → ends at factor scaling."""
    candidate = {
        "company_name": "Unknown Mill",
        "lat": 5.5, "lon": 102.0,
        "category": "pome",
    }
    # Sentinel disabled by default → step 3 misses → fall-through
    result = agent.run(candidate, category="pome")
    assert result.success
    assert result.t_per_month is not None
    assert result.tonnage_source == "scaled_estimate"
    # ≥ MAX_ACTIONS=3 steps before fall-through factor scaling.
    assert any(s.action == ReActAction.APPLY_FACTOR for s in result.steps)


# ── Action cap ───────────────────────────────────────────────────────────────

def test_react_loop_respects_max_actions(agent):
    candidate = {
        "company_name": "Unknown Mill",
        "lat": 5.5, "lon": 102.0,
        "category": "pome",
    }
    result = agent.run(candidate, category="pome")
    # Sequence: KG (miss) → registry (miss) → sentinel-skipped/factor
    # The factor step always runs once at the end. Step count is bounded.
    assert len(result.steps) <= SiteScoutReActAgent.MAX_ACTIONS + 1


# ── Unknown category ─────────────────────────────────────────────────────────

def test_react_loop_unknown_category_falls_through_failed(agent):
    candidate = {
        "company_name": "Random Op",
        "lat": 1.0, "lon": 100.0,
        "category": "textile_recycling",  # no specialist
    }
    result = agent.run(candidate, category="textile_recycling")
    assert result.success is False
    assert result.t_per_month is None
    assert result.tonnage_source == "no_info_extracted"


# ── Singleton ────────────────────────────────────────────────────────────────

def test_singleton():
    a = get_sitescout_react_agent()
    b = get_sitescout_react_agent()
    assert a is b
