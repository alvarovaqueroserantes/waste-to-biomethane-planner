"""Autonomous Feedstock Swarm — live discovery executor (P2).

A desk in LIVE mode hands its plan to a ``DiscoveryFn``. The default one,
``JobBusDiscovery``, does **not** reimplement discovery — it enqueues a real
``pipeline`` (macro_discovery) ``RunJob`` onto the Academy ``JobBus``, exactly
like ``src/api/service.py`` does for the cockpit. The existing worker +
``executor.execute_job`` + ``service._start_pipeline_local`` +
``src.pipeline_orchestrator`` then run the real provider cascade, the real
per-feedstock specialists, and the automatic KG seed (``WTB_H2_KG_SEED_ON_LOAD``)
+ persist (``WTB_H2_KG_PERSIST``). The swarm is a *scheduler*, not a second
engine.

The run is constrained to the desk's single feedstock via
``providerOverrides.perCategoryQuotas`` + ``quotaStrategy="strict"`` — the W5
quota mechanism, bridged into the run env by
``service._quota_env_from_overrides``. A single-target ``discoveryPlan`` supplies
the desk's queries.

This module imports nothing from ``src.api.service`` (avoids the heavy FastAPI
import + any cycle): it builds the lightweight ``RunJob`` directly and submits
it to the injected bus. The executor fills the canonical city slug when the
payload omits one.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol

from src.agentic_layer.config.keyword_corpus import get_target_id, get_thermo_role
from src.config.logger import get_logger
from src.runtime.academy.schemas import RunJob
from src.runtime.swarm.schemas import DiscoveryPlan, WatchlistCell

logger = get_logger("Swarm.Discovery")


class JobSubmitter(Protocol):
    """The one bus method this module needs (duck-typed for tests)."""

    def submit(self, job: RunJob) -> RunJob: ...


def build_single_feedstock_discovery_plan(
    plan: DiscoveryPlan, cell: WatchlistCell
) -> dict[str, Any]:
    """A minimal, valid ``discoveryPlan`` scoped to one feedstock.

    ``feedstock_heuristics.normalize_feedstock_plan`` fills the rest; we supply
    the target (category + queries) and the anchor so the run searches the
    desk's territory for its feedstock only.
    """
    return {
        "version": "swarm_desk_v1",
        "status": "user_provided",
        "locality_label": cell.region_label,
        "anchor_site": {"lat": cell.latitude, "lon": cell.longitude},
        "radius_km": cell.radius_km,
        "location_context": {
            "country_code": cell.country_iso2,
            "region_label": cell.region_label,
        },
        "targets": [
            {
                "target_id": get_target_id(plan.feedstock),
                "thermo_role": get_thermo_role(plan.feedstock),
                "optimizer_category": plan.feedstock,
                "reference_feedstock": plan.feedstock,
                "search_terms": list(plan.queries),
                "maps_queries": list(plan.queries),
                "rationale": "Autonomous Feedstock Swarm desk (single-feedstock).",
            }
        ],
    }


class JobBusDiscovery:
    """Default ``DiscoveryFn``: enqueue a real per-feedstock pipeline job."""

    def __init__(
        self,
        job_bus: JobSubmitter,
        *,
        city_slug: str | None = None,
        scenario_id: str | None = None,
        per_desk_quota: int = 50,
    ) -> None:
        self._bus = job_bus
        self._city_slug = city_slug
        self._scenario_id = scenario_id
        self._per_desk_quota = max(1, int(per_desk_quota))

    def __call__(self, plan: DiscoveryPlan, cell: WatchlistCell) -> dict[str, Any]:
        provider_overrides = {
            "discoveryPlan": build_single_feedstock_discovery_plan(plan, cell),
            # Scope the run to EXACTLY this desk's feedstock (W5 strict quota).
            "perCategoryQuotas": {plan.feedstock: self._per_desk_quota},
            "quotaStrategy": "strict",
        }
        payload: dict[str, Any] = {
            "mode": "macro_discovery",
            "anchorSite": {"lat": cell.latitude, "lon": cell.longitude},
            "anchorLabel": cell.region_label,
            "searchRadiusKm": cell.radius_km,
            "providerOverrides": provider_overrides,
        }
        if self._city_slug:
            payload["citySlug"] = self._city_slug
        if self._scenario_id:
            payload["scenarioId"] = self._scenario_id

        day = datetime.now(UTC).strftime("%Y-%m-%d")
        idempotency_key = (
            f"swarm:{plan.feedstock}:{cell.country_iso2}:{cell.region_label}:"
            f"{cell.latitude:.4f},{cell.longitude:.4f}:{cell.radius_km}:{day}"
        )
        job = RunJob(
            job_type="pipeline",
            scenario_id=self._scenario_id,
            priority="normal",
            idempotency_key=idempotency_key,
            payload=payload,
        )
        submitted = self._bus.submit(job)
        logger.info(
            "Swarm enqueued pipeline job %s for %s @ %s",
            submitted.job_id,
            plan.feedstock,
            cell.region_label,
        )
        return {"jobId": submitted.job_id, "idempotencyKey": idempotency_key}


__all__ = ["JobBusDiscovery", "build_single_feedstock_discovery_plan"]
