"""Autonomous Feedstock Swarm — typed report schemas.

These dataclasses are the stable contract between the conductor, the
``swarm.jsonl`` telemetry sidecar, and (a future phase) the cockpit "Swarm
Insights" panel. They are plain dataclasses (matching ``runtime.academy``)
with ``to_dict`` producing camelCase keys for the BFF/SSE surface.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Action a desk took on a single (feedstock × region) cell this cycle.
#   planned          — shadow mode (or no discovery wired): plan built, no spend
#   enqueued         — live mode: discovery job submitted, budget consumed
#   skipped_budget   — live mode: would have spent but budget exhausted
#   skipped_disabled — swarm master switch is off
#   error            — the desk raised; recorded so one bad cell can't halt the cycle
DeskAction = str


@dataclass
class WatchlistCell:
    """One unit of swarm territory: a feedstock to hunt in a region."""

    feedstock: str
    country_iso2: str
    region_label: str
    latitude: float
    longitude: float
    radius_km: float
    languages: tuple[str, ...] = ("en",)

    def to_dict(self) -> dict[str, Any]:
        return {
            "feedstock": self.feedstock,
            "countryIso2": self.country_iso2,
            "regionLabel": self.region_label,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "radiusKm": self.radius_km,
            "languages": list(self.languages),
        }


@dataclass
class DiscoveryPlan:
    """What a desk *intends* to search for in a cell, and the rough cost."""

    feedstock: str
    region_label: str
    queries: list[str] = field(default_factory=list)
    languages: tuple[str, ...] = ("en",)
    radius_km: float = 50.0
    estimated_cost_units: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "feedstock": self.feedstock,
            "regionLabel": self.region_label,
            "queries": list(self.queries),
            "languages": list(self.languages),
            "radiusKm": self.radius_km,
            "estimatedCostUnits": self.estimated_cost_units,
        }


@dataclass
class DeskCycleReport:
    """Outcome of one desk running one cell for one cycle."""

    feedstock: str
    region_label: str
    country_iso2: str
    mode: str
    specialist: str | None
    kg_prior_count: int = 0
    kg_prior_names: list[str] = field(default_factory=list)
    planned_query_count: int = 0
    estimated_cost_units: float = 0.0
    spend_allowed: bool = False
    action: DeskAction = "planned"
    job_id: str | None = None
    notes: list[str] = field(default_factory=list)
    started_at: str | None = None
    finished_at: str | None = None
    # M4 — per-stage sub-agent DAG annotation (Discover → Enrich∥Resolve →
    # Estimate), each with its assigned model/provider + tier + cost. Empty
    # unless the sub-agent DAG is enabled; purely additive for Mission Control.
    subagents: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "feedstock": self.feedstock,
            "regionLabel": self.region_label,
            "countryIso2": self.country_iso2,
            "mode": self.mode,
            "specialist": self.specialist,
            "kgPriorCount": self.kg_prior_count,
            "kgPriorNames": list(self.kg_prior_names),
            "plannedQueryCount": self.planned_query_count,
            "estimatedCostUnits": self.estimated_cost_units,
            "spendAllowed": self.spend_allowed,
            "action": self.action,
            "jobId": self.job_id,
            "notes": list(self.notes),
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "subAgents": list(self.subagents),
        }


@dataclass
class SwarmCycleReport:
    """Aggregate of every desk run in one conductor sweep."""

    cycle_id: str
    mode: str
    enabled: bool
    started_at: str
    finished_at: str | None = None
    cells_total: int = 0
    desks_run: int = 0
    total_estimated_cost_units: float = 0.0
    total_kg_priors: int = 0
    budget_remaining_units: float = 0.0
    # P5 — learning-loop + model telemetry surfaced per cycle.
    lessons_ingested: int = 0
    active_gatv2_version: str | None = None
    # A2 — feedstock types detected this cycle that have no specialist yet
    # (the dynamic-expert-creation work queue for A3).
    unsupported_types: list[str] = field(default_factory=list)
    # A3 — experts the platform generated this cycle for previously-unsupported types.
    created_experts: list[str] = field(default_factory=list)
    # USD spend accounting (kill-switch wiring). `paused` is True when the daily
    # $ kill-switch tripped and the cycle was skipped without spending.
    paused: bool = False
    spent_usd_today: float = 0.0
    # Google geo-enrichment: KG entities enriched with M6 geo-context this cycle.
    geo_enriched: int = 0
    reports: list[DeskCycleReport] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cycleId": self.cycle_id,
            "mode": self.mode,
            "enabled": self.enabled,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "cellsTotal": self.cells_total,
            "desksRun": self.desks_run,
            "totalEstimatedCostUnits": self.total_estimated_cost_units,
            "totalKgPriors": self.total_kg_priors,
            "budgetRemainingUnits": self.budget_remaining_units,
            "lessonsIngested": self.lessons_ingested,
            "activeGatv2Version": self.active_gatv2_version,
            "unsupportedTypes": list(self.unsupported_types),
            "createdExperts": list(self.created_experts),
            "paused": self.paused,
            "spentUsdToday": self.spent_usd_today,
            "geoEnriched": self.geo_enriched,
            "reports": [r.to_dict() for r in self.reports],
        }
