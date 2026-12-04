"""Autonomous Feedstock Swarm — the FeedstockDesk.

A *desk* is the unit the product owner asked for: "an AI agent that focuses
only on chicken manure" (``poultry``), another only on ``food_waste``, etc.
Each desk owns one feedstock vertical and runs a self-contained cycle over a
territory cell:

  1. **Seed-back** — read cross-run KG hints for (country × feedstock) so the
     desk knows which entities/competitors prior runs already found
     (``KGStore.get_hints_for_geography``). This is read-only.
  2. **Plan** — expand the desk's discovery keywords (from the canonical
     ``config/discovery_keywords/<feedstock>.yaml`` corpus, across the cell's
     languages) into a capped query list and a rough cost estimate.
  3. **Gate** — ask the BudgetGovernor whether the plan's spend is authorised.
  4. **Act** — in SHADOW mode: stop here (no spend, no jobs). In LIVE mode and
     within budget: hand the plan to the injected ``discovery_fn`` (or enqueue
     a ``sitescout`` job on the Academy bus) and record the spend.

The desk binds the matching rule/agentic specialist (``get_specialist_for``)
so it carries its feedstock's tonnage-estimation brain — the qualification of
discovered candidates with that specialist is wired in a later phase.

Discovery execution is **injected**, never imported here, so Phase-1 shadow
runs and tests make zero external calls and spend nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from src.agentic_layer.config.keyword_corpus import get_queries
from src.agentic_layer.specialists._base import SpecialistAgent
from src.agentic_layer.specialists._factory import get_specialist_for
from src.config.logger import get_logger
from src.runtime.academy.schemas import utc_now_iso
from src.runtime.swarm.budget import BudgetGovernor
from src.runtime.swarm.config import SwarmConfig, SwarmMode
from src.runtime.swarm.schemas import DeskCycleReport, DiscoveryPlan, WatchlistCell

logger = get_logger("Swarm.Desk")

# Cost in CostAwareRouter units for one Google Places (New) discovery call.
# Mirrors maps_provider_router.CostAwareRouter (google_places = 2). One unit of
# cost is estimated per query the plan would issue; this is a planning estimate,
# not a billed figure.
GOOGLE_PLACES_UNIT_COST = 2.0

# Top-N KG prior names surfaced in the report (keeps telemetry compact).
_MAX_PRIOR_NAMES = 8


class KGHintSource(Protocol):
    """Minimal read surface the desk needs from a KG store (duck-typed so
    tests can pass a stub and prod passes ``KGStore``)."""

    def get_hints_for_geography(
        self, *, country_iso2: str | None, feedstock_category: str | None = ...
    ) -> list[Any]: ...


# A discovery executor: given a plan + cell, perform real discovery and return
# an opaque result dict (e.g. {"runRef": ..., "candidates": N}). Only invoked
# in LIVE mode within budget. None ⇒ the desk plans but never executes.
DiscoveryFn = Callable[[DiscoveryPlan, WatchlistCell], dict[str, Any]]


class FeedstockDesk:
    """An autonomous agent that owns exactly one feedstock vertical."""

    def __init__(
        self,
        feedstock: str,
        *,
        config: SwarmConfig,
        budget: BudgetGovernor,
        kg_store: KGHintSource | None = None,
        discovery_fn: DiscoveryFn | None = None,
    ) -> None:
        self.feedstock = feedstock.strip().lower()
        self._config = config
        self._budget = budget
        self._kg_store = kg_store
        self._discovery_fn = discovery_fn
        self._specialist: SpecialistAgent | None = get_specialist_for(self.feedstock)

    @property
    def specialist_name(self) -> str | None:
        return type(self._specialist).__name__ if self._specialist is not None else None

    # ── plan ────────────────────────────────────────────────────────────────

    def build_plan(self, cell: WatchlistCell) -> DiscoveryPlan:
        """Expand the desk's keyword corpus into a capped, de-duplicated query
        list across the cell's languages, with a rough cost estimate."""
        seen: set[str] = set()
        queries: list[str] = []
        for lang in cell.languages:
            for query in get_queries(self.feedstock, lang=lang, country=cell.country_iso2):
                key = query.lower()
                if key not in seen:
                    seen.add(key)
                    queries.append(query)
        capped = queries[: self._config.max_queries_per_cycle]
        return DiscoveryPlan(
            feedstock=self.feedstock,
            region_label=cell.region_label,
            queries=capped,
            languages=cell.languages,
            radius_km=cell.radius_km,
            estimated_cost_units=round(len(capped) * GOOGLE_PLACES_UNIT_COST, 2),
        )

    # ── seed-back ─────────────────────────────────────────────────────────────

    def _kg_priors(self, cell: WatchlistCell) -> list[str]:
        if self._kg_store is None:
            return []
        try:
            hints = self._kg_store.get_hints_for_geography(
                country_iso2=cell.country_iso2, feedstock_category=self.feedstock
            )
        except Exception as exc:  # noqa: BLE001 — KG read must never halt a desk
            logger.warning(
                "KG seed-back failed for %s/%s: %s", self.feedstock, cell.region_label, exc
            )
            return []
        names: list[str] = []
        for hint in hints:
            name = getattr(hint, "canonical_name", None)
            if name:
                names.append(str(name))
        return names

    # ── run one cell ──────────────────────────────────────────────────────────

    def run_cycle(self, cell: WatchlistCell) -> DeskCycleReport:
        started = utc_now_iso()
        notes: list[str] = []
        if self._specialist is None:
            notes.append("no specialist bound for this feedstock")

        prior_names = self._kg_priors(cell)
        plan = self.build_plan(cell)
        spend_allowed = self._budget.can_spend(plan.estimated_cost_units)

        report = DeskCycleReport(
            feedstock=self.feedstock,
            region_label=cell.region_label,
            country_iso2=cell.country_iso2,
            mode=self._config.mode.value,
            specialist=self.specialist_name,
            kg_prior_count=len(prior_names),
            kg_prior_names=prior_names[:_MAX_PRIOR_NAMES],
            planned_query_count=len(plan.queries),
            estimated_cost_units=plan.estimated_cost_units,
            spend_allowed=spend_allowed,
            started_at=started,
        )

        if not self._config.enabled:
            report.action = "skipped_disabled"
            notes.append("swarm master switch (WTB_SWARM_ENABLED) is off")
        elif self._config.mode is SwarmMode.SHADOW:
            report.action = "planned"
            notes.append("shadow mode: plan only, no spend, no job submitted")
        elif self._discovery_fn is None:
            report.action = "planned"
            notes.append("live mode but no discovery_fn wired: plan only")
        elif not spend_allowed:
            report.action = "skipped_budget"
            notes.append(
                f"live mode but budget exhausted "
                f"({self._budget.remaining():.1f}/{self._budget.ceiling_units:.1f} units left)"
            )
        else:
            report.action, report.job_id, exec_notes = self._execute(plan, cell)
            notes.extend(exec_notes)

        # M4 — annotate the run with the sub-agent DAG (model assignment per
        # Discover/Enrich/Resolve/Estimate stage). Additive + no spend; the
        # discovery path above is unchanged. Never fatal.
        if self._config.subagent_dag:
            try:
                from src.runtime.swarm.desk_subagents import DeskSubAgentDAG

                report.subagents = [
                    sub.to_dict()
                    for sub in DeskSubAgentDAG().plan(plan=plan, cell=cell)
                ]
            except Exception as exc:  # noqa: BLE001
                logger.warning("Sub-agent DAG annotation skipped: %s", exc)

        report.notes = notes
        report.finished_at = utc_now_iso()

        # Extract Strategy/Recovery/Optimization tips via TIM
        try:
            from src.agentic_layer.services.trajectory_attribution import TrajectoryIntelligenceExtractor
            extractor = TrajectoryIntelligenceExtractor()
            logs = [
                {
                    "event": "desk_cycle_run",
                    "payload": {
                        "feedstock": self.feedstock,
                        "region": cell.region_label,
                        "action": report.action,
                        "notes": notes,
                        "kg_priors": report.kg_prior_count,
                        "planned_queries": report.planned_query_count,
                    }
                }
            ]
            extractor.extract_tips(
                feedstock=self.feedstock,
                region_label=cell.region_label,
                country_iso2=cell.country_iso2,
                run_logs=logs,
                run_ref=report.job_id or "shadow_run"
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("TIM tip extraction skipped (non-fatal): %s", exc)

        return report

    def _execute(
        self, plan: DiscoveryPlan, cell: WatchlistCell
    ) -> tuple[str, str | None, list[str]]:
        """LIVE-only path. Atomically gate-and-records spend, then runs the
        injected discovery_fn. Never reached in shadow mode or in Phase-1 tests
        (no discovery_fn)."""
        assert self._discovery_fn is not None  # gated by caller
        # Atomic check-and-record: under parallel fan-out the early `can_spend`
        # may go stale before we get here, so the binding decision (and the spend
        # itself) is made here, once, under the budget's lock. Losing the race
        # skips this desk's paid call rather than overrunning the daily ceiling.
        if not self._budget.try_spend(plan.estimated_cost_units):
            return "skipped_budget", None, [
                f"live mode but budget exhausted at execution "
                f"({self._budget.remaining():.1f}/{self._budget.ceiling_units:.1f} units left)"
            ]
        try:
            result = self._discovery_fn(plan, cell)
        except Exception as exc:  # noqa: BLE001 — isolate desk failures
            logger.exception("Discovery failed for %s/%s", self.feedstock, cell.region_label)
            return "error", None, [f"discovery_fn raised: {exc}"]
        job_id = str(result.get("jobId") or result.get("runRef") or "") or None
        return "enqueued", job_id, [f"discovery executed: {result}"]
