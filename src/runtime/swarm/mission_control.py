"""Mission Control (M5) — the swarm's monitoring aggregate for the cockpit.

`swarm_telemetry()` assembles a single JSON payload the `/api/v1/swarm/telemetry`
endpoint serves and the cockpit's Mission Control views render:

- **posture** — enabled / mode / feedstocks / country / kill-switch state.
- **spend** — cost-unit + USD ledgers (ceiling / spent / remaining), LLM $ from
  telemetry, per-provider $ envelopes.
- **modelMix** — calls + $ share per provider (DeepSeek vs Claude vs …).
- **byRole / byRegion** — the M2 telemetry rollups.
- **throughput** — cycles, regions + continents covered, desks run, KG size.
- **agentTree** — the latest cycle shaped as regions → desks → sub-agents.

Read-only and defensive: every source is wrapped so a missing KG / empty
`swarm.jsonl` / unconfigured budget yields zeros, never an exception. No spend.

Reference: docs/technical/swarm-multiagent-architecture.md (Mission Control).
"""

from __future__ import annotations

import logging
from typing import Any

from src.runtime.llm_telemetry import get_llm_metrics_snapshot
from src.runtime.swarm.budget import BudgetGovernor
from src.runtime.swarm.config import SwarmConfig
from src.runtime.swarm.insights import swarm_insights

logger = logging.getLogger(__name__)


def _kg_entity_count() -> int:
    try:
        from src.agentic_layer.services.kg_store import get_default_kg_store

        return int(get_default_kg_store().entity_count())
    except Exception as exc:  # noqa: BLE001 — KG optional / may be unconfigured
        logger.debug("Mission Control KG count unavailable: %s", exc)
        return 0


def _model_mix(llm: dict[str, Any]) -> list[dict[str, Any]]:
    """Per-provider call + $ share, sorted by cost desc."""
    by_provider = llm.get("by_provider", {}) or {}
    total_cost = sum(float(v.get("cost_usd", 0.0)) for v in by_provider.values()) or 0.0
    total_calls = sum(int(v.get("calls", 0)) for v in by_provider.values()) or 0
    mix: list[dict[str, Any]] = []
    for provider, stats in by_provider.items():
        cost = float(stats.get("cost_usd", 0.0))
        calls = int(stats.get("calls", 0))
        mix.append(
            {
                "provider": provider,
                "calls": calls,
                "costUsd": round(cost, 6),
                "costShare": round(cost / total_cost, 4) if total_cost else 0.0,
                "callShare": round(calls / total_calls, 4) if total_calls else 0.0,
            }
        )
    mix.sort(key=lambda m: m["costUsd"], reverse=True)
    return mix


def _throughput(insights: dict[str, Any], *, kg_entities: int) -> dict[str, Any]:
    cycles = insights.get("cycles", []) or []
    regions: set[str] = set()
    continents: set[str] = set()
    desks_run = 0
    for cycle in cycles:
        for report in cycle.get("reports", []) or []:
            region_label = report.get("regionLabel") or ""
            if region_label:
                regions.add(region_label)
                if "/" in region_label:
                    continents.add(region_label.split("/", 1)[0])
            desks_run += 1
    return {
        "cycleCount": len(cycles),
        "desksRun": desks_run,
        "regionsCovered": len(regions),
        "continentsCovered": sorted(continents),
        "kgEntities": kg_entities,
    }


def _agent_tree(latest: dict[str, Any] | None) -> dict[str, Any]:
    """Shape the latest cycle as Swarm Master → regions → desks → sub-agents."""
    if not latest:
        return {"cycleId": None, "regions": []}
    regions: dict[str, list[dict[str, Any]]] = {}
    for report in latest.get("reports", []) or []:
        region_label = report.get("regionLabel") or "unknown"
        regions.setdefault(region_label, []).append(
            {
                "feedstock": report.get("feedstock"),
                "action": report.get("action"),
                "specialist": report.get("specialist"),
                "estimatedCostUnits": report.get("estimatedCostUnits", 0.0),
                "subAgents": report.get("subAgents", []),
            }
        )
    return {
        "cycleId": latest.get("cycleId"),
        "mode": latest.get("mode"),
        "startedAt": latest.get("startedAt"),
        "regions": [{"regionLabel": label, "desks": desks} for label, desks in regions.items()],
    }


def swarm_telemetry(*, limit: int = 50, config: SwarmConfig | None = None) -> dict[str, Any]:
    """Assemble the Mission Control payload. Pure read; never raises on missing
    sources (returns zeros)."""
    cfg = config or SwarmConfig.from_env()
    insights = swarm_insights(limit=limit, config=cfg)
    llm = get_llm_metrics_snapshot()

    budget = BudgetGovernor(
        daily_ceiling_units=cfg.daily_budget_units,
        state_dir=cfg.budget_dir,
        daily_usd_ceiling=cfg.daily_budget_usd,
    )
    # The latest cycle is the source of truth for what's *actually running* —
    # the cockpit/API process may not share the daemon's launch env (profile +
    # WTB_SWARM_MODE live via the CLI), so deriving posture from `cfg` alone made
    # a live run read as "shadow". Prefer the latest cycle, fall back to cfg.
    latest = insights.get("latest") or {}
    eff_mode = str(latest.get("mode") or cfg.mode.value)
    eff_enabled = bool(latest.get("enabled", cfg.enabled))

    try:
        units_spent = budget.spent_today()
        units_remaining = budget.remaining()
        # Always read the shared $ ledger (the daemon + API point at the same
        # budget dir); don't gate on this process knowing the ceiling.
        ledger_usd = budget.spent_usd_today()
        usd_spent = ledger_usd if ledger_usd != float("inf") else 0.0
        usd_by_provider = budget.spent_usd_by_provider()
        kill_switch = budget.kill_switch_tripped()
    except Exception as exc:  # noqa: BLE001 — budget ledger optional
        logger.debug("Mission Control budget read failed: %s", exc)
        units_spent = units_remaining = usd_spent = 0.0
        usd_by_provider = {}
        kill_switch = False
    # The latest cycle also carries the authoritative per-day USD figure.
    usd_spent = max(usd_spent, float(latest.get("spentUsdToday") or 0.0))

    llm_totals = llm.get("totals", {})
    spend = {
        "units": {
            "ceiling": cfg.daily_budget_units,
            "spent": round(units_spent, 4),
            "remaining": round(units_remaining, 4),
        },
        "usd": {
            "ceiling": cfg.daily_budget_usd,
            "spent": round(usd_spent, 6),
            "byProvider": usd_by_provider,
        },
        "llmCostUsd": round(float(llm_totals.get("cost_usd", 0.0)), 6),
        "llmCalls": int(llm_totals.get("calls", 0)),
        "killSwitchTripped": bool(kill_switch),
    }

    return {
        "posture": {
            "enabled": eff_enabled,
            "mode": eff_mode,
            "feedstocks": list(cfg.feedstocks),
            "countryIso2": cfg.country_iso2,
            "regionSource": cfg.region_source,
            "regionConcurrency": cfg.region_concurrency,
            "deskConcurrency": cfg.desk_concurrency,
            "subagentDag": cfg.subagent_dag,
        },
        "spend": spend,
        "modelMix": _model_mix(llm),
        "byRole": llm.get("by_role", {}),
        "byRegion": llm.get("by_region", {}),
        "throughput": _throughput(insights, kg_entities=_kg_entity_count()),
        "agentTree": _agent_tree(insights.get("latest")),
        "cycleCount": insights.get("cycleCount", 0),
    }


__all__ = ["swarm_telemetry"]
