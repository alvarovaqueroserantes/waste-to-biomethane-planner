"""Autonomous Feedstock Swarm — the Conductor.

The platform already ships every building block for autonomous operation
(per-feedstock specialists, a cross-run KG, the Academy job bus + worker, the
RLAIF writeback loop, the cron-shaped training scheduler). What it lacked was a
*conductor*: something that loops over ``(feedstock × region)`` territory and
runs a desk per cell on a cadence. This module is that conductor.

Phase 1 is deliberately single-cycle and **shadow by default** — it runs the
full loop, reads KG priors, builds discovery plans, and reports what it *would*
do, without spending a cent or submitting a job. An external scheduler (cron /
systemd timer / Cloud Scheduler) invokes the CLI repeatedly, exactly like
``src.agentic_layer.training.scheduler``; the always-on daemon + Cloud
Scheduler wiring is a later phase.

CLI (``python -m src.runtime.swarm``)::

    python -m src.runtime.swarm              # one shadow cycle, human summary
    python -m src.runtime.swarm --json       # + machine-readable report
    python -m src.runtime.swarm --mode live  # opt into the live path (still budget-gated)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import threading
import time
from dataclasses import replace
from typing import Any
from uuid import uuid4

from src.agentic_layer.config.keyword_corpus import get_priority_weight
from src.config.logger import get_logger
from src.runtime.academy.schemas import utc_now_iso
from src.runtime.llm_telemetry import llm_context
from src.runtime.swarm.budget import BudgetGovernor
from src.runtime.swarm.config import SwarmConfig, SwarmMode
from src.runtime.swarm.feedstock_desk import DiscoveryFn, FeedstockDesk, KGHintSource
from src.runtime.swarm.region_planner import RegionPlanner
from src.runtime.swarm.schemas import DeskCycleReport, SwarmCycleReport, WatchlistCell

logger = get_logger("Swarm.Conductor")


def _default_kg_store() -> KGHintSource | None:
    """Best-effort default KG read surface. Returns None if the store can't be
    constructed (the desk degrades to zero priors rather than crashing).

    Uses the backend factory so the swarm honours `WTB_KG_STORE`
    (json / postgres / neo4j) — the same store the rest of the platform sees,
    with the JSON fallback baked into the factory."""
    try:
        from src.agentic_layer.services.kg_store import get_default_kg_store

        return get_default_kg_store()
    except Exception as exc:  # noqa: BLE001
        logger.warning("KG store unavailable — running with no priors: %s", exc)
        return None


def _default_live_discovery(config: SwarmConfig) -> DiscoveryFn | None:
    """In LIVE mode, the real discovery executor: enqueue a per-feedstock
    pipeline job onto the Academy bus (P2). Returns None if the bus can't be
    built — the desk then plans only, never silently dropping work."""
    try:
        from src.config.settings import config as app_config
        from src.runtime.academy.job_bus import build_job_bus
        from src.runtime.swarm.discovery import JobBusDiscovery

        bus = build_job_bus(data_root=app_config.Paths.BASE_DIR / "data")
        return JobBusDiscovery(
            bus,
            city_slug=config.city_slug,
            scenario_id=config.scenario_id,
            per_desk_quota=config.per_desk_quota,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Live discovery bus unavailable — desks will plan only: %s", exc)
        return None


class SwarmConductor:
    """Loops over swarm territory and runs one desk per cell."""

    def __init__(
        self,
        config: SwarmConfig,
        *,
        kg_store: KGHintSource | None = None,
        budget: BudgetGovernor | None = None,
        discovery_fn: DiscoveryFn | None = None,
        type_detector: Any = None,
        expert_factory: Any = None,
    ) -> None:
        self._config = config
        self._type_detector = type_detector
        self._expert_factory = expert_factory
        self._kg_store = kg_store if kg_store is not None else _default_kg_store()
        self._budget = budget or BudgetGovernor(
            daily_ceiling_units=config.daily_budget_units,
            state_dir=config.budget_dir,
            daily_usd_ceiling=config.daily_budget_usd,
        )
        # Live mode wires the real Academy-bus discovery executor unless the
        # caller injected one (tests inject a stub). Shadow mode never discovers,
        # so we don't build the bus there.
        if discovery_fn is not None:
            self._discovery_fn = discovery_fn
        elif config.mode is SwarmMode.LIVE:
            self._discovery_fn = _default_live_discovery(config)
        else:
            self._discovery_fn = None
        self._desks: dict[str, FeedstockDesk] = {}
        self._desk_lock = threading.Lock()  # M3 — guards the desk cache under parallel fan-out
        self._cycle_unsupported: set[str] = set()
        # USD kill-switch wiring: baseline the cumulative LLM $ so each cycle only
        # records its own delta into the budget's USD ledger.
        self._llm_usd_synced: float = self._current_llm_usd()

    # ── feedstock-type detection (A2) ──────────────────────────────────────────

    def _get_type_detector(self):
        detector = getattr(self, "_type_detector", None)
        if detector is None:
            from src.runtime.swarm.region_feedstock_detector import RegionFeedstockDetector

            detector = RegionFeedstockDetector(
                top_k=self._config.types_per_region,
                use_llm=self._config.type_detection_llm,
            )
            self._type_detector = detector
        return detector

    def _get_expert_factory(self):
        factory = getattr(self, "_expert_factory", None)
        if factory is None:
            from src.agentic_layer.specialists.dynamic_factory import ExpertFactory

            factory = ExpertFactory(use_llm=self._config.type_detection_llm)
            self._expert_factory = factory
        return factory

    def _create_missing_experts(self) -> list[str]:
        """A3 — for the types detected this cycle with no specialist, generate
        one each (guardrailed + capped), so the next cycle runs them. Never
        fatal; returns the categories created."""
        pending = sorted(self._cycle_unsupported)[: max(0, self._config.max_new_experts_per_cycle)]
        if not pending:
            return []
        factory = self._get_expert_factory()
        created: list[str] = []
        context = {"country": self._config.country_iso2}
        for category in pending:
            try:
                spec = factory.create(category, region_context=context)
            except Exception as exc:  # noqa: BLE001 — expert creation must not halt the cycle
                logger.warning("Expert creation failed for %s: %s", category, exc)
                continue
            if spec is not None:
                created.append(category)
        return created

    def _feedstocks_for(
        self, *, latitude: float, longitude: float, country_iso2: str, continent: str | None
    ) -> list[str]:
        """Feedstocks to run for a territory. With A2 type-detection on, this is
        the region's detected *supported* types (novel types are recorded for
        A3); otherwise the configured fixed list."""
        if not self._config.type_detection:
            return list(self._config.feedstocks)
        detected = self._get_type_detector().detect(
            latitude=latitude,
            longitude=longitude,
            country_iso2=country_iso2,
            continent=continent,
        )
        from src.agentic_layer.specialists._factory import is_supported_feedstock

        supported: list[str] = []
        for d in detected:
            # Live check (not the possibly-stale cached flag): an A3 expert may
            # have been created since this detection was cached.
            if is_supported_feedstock(d.category):
                supported.append(d.category)
            else:
                self._cycle_unsupported.add(d.category)
        configured = list(self._config.feedstocks)
        if self._config.feedstock_union:
            # Exhaustive + self-extending: run every configured specialist in
            # this region, PLUS any detected supported types, while novel
            # (unsupported) detections still flow to the A3 auto-create queue.
            return list(dict.fromkeys(configured + supported))
        return supported or configured

    # ── territory ─────────────────────────────────────────────────────────────

    def default_watchlist(self) -> list[WatchlistCell]:
        """The cells to run this cycle.

        ``region_source="global"`` (A1) walks the planet continent-by-continent
        via the H3 :class:`RegionSampler` — each region × each configured
        feedstock becomes a cell. Otherwise the legacy single-anchor watchlist
        (one cell per feedstock at the default anchor) is used.
        """
        if self._config.region_source == "global":
            return self._global_watchlist()
        feedstocks = self._feedstocks_for(
            latitude=self._config.default_latitude,
            longitude=self._config.default_longitude,
            country_iso2=self._config.country_iso2,
            continent=None,
        )
        cells = [
            WatchlistCell(
                feedstock=feedstock,
                country_iso2=self._config.country_iso2,
                region_label=self._config.default_region,
                latitude=self._config.default_latitude,
                longitude=self._config.default_longitude,
                radius_km=self._config.default_radius_km,
                languages=self._config.languages,
            )
            for feedstock in feedstocks
        ]
        cells.sort(
            key=lambda c: get_priority_weight(c.feedstock, c.country_iso2),
            reverse=True,
        )
        return cells

    def _get_region_sampler(self):
        """Lazily build + cache the global H3 region sampler (A1), with the A4
        Google land/country filter when configured + keyed (else bbox)."""
        sampler = getattr(self, "_region_sampler", None)
        if sampler is None:
            from src.runtime.swarm.region_sampler import RegionSampler, google_land_filter

            land_filter = None
            country_resolver = None
            if self._config.land_filter == "google":
                try:
                    from src.agentic_layer.services.google_geocode import GoogleReverseGeocoder

                    geocoder = GoogleReverseGeocoder()
                    if geocoder.available():
                        country_resolver = geocoder.country_of
                        land_filter = google_land_filter(country_resolver)
                    else:
                        logger.warning(
                            "WTB_SWARM_LAND_FILTER=google but no Google key — "
                            "falling back to the offline bbox land filter."
                        )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Google land filter unavailable (%s) — using bbox.", exc)

            # Sub-region focus: restrict the walk to an ISO-2 country allowlist
            # (e.g. Southeast Asia) instead of the whole continent. A cell is kept
            # only if its reverse-geocoded country is in the allowlist; everything
            # else is dropped like ocean. Needs the Google resolver (the country
            # source); with the bbox filter there is no country, so we warn + no-op.
            allow = self._config.country_allowlist
            cells_by_continent: dict[str, list[str]] | None = None
            cell_radius_km: dict[str, float] | None = None
            continent_order = self._config.continent_order
            if allow:
                if country_resolver is None:
                    logger.warning(
                        "WTB_SWARM_COUNTRY_ALLOWLIST set (%s) but land_filter!=google / "
                        "no Google key — cannot resolve per-cell country; allowlist is a "
                        "no-op and the full continent will be walked.",
                        ",".join(sorted(allow)),
                    )
                else:
                    _base_resolver = country_resolver

                    def _allowlisted_country(lat: float, lon: float) -> str | None:
                        c = _base_resolver(lat, lon)
                        return c if (c and c.upper() in allow) else None

                    country_resolver = _allowlisted_country
                    land_filter = google_land_filter(country_resolver)

                    # Focus-aware bounded generation: for known countries, build
                    # cells inside each country's bbox at a per-country resolution
                    # + radius scaled to its size (city-state → fine cells/local
                    # radius; continent → coarse/broad). Fixes both the
                    # wrong-continent and too-small-for-res-2 failure modes, and
                    # bounds the geocoding to the focus set (not the whole globe).
                    from src.runtime.swarm import country_geo

                    codes = sorted(allow)
                    if all(country_geo.known(c) for c in codes):
                        cells_by_continent, cell_radius_km = country_geo.cells_for_countries(
                            codes,
                            country_of=_base_resolver,
                            base_res=self._config.region_resolution,
                            base_radius_km=self._config.region_radius_km,
                        )
                        continent_order = (
                            country_geo.continent_order_for(cells_by_continent)
                            or continent_order
                        )
                        logger.info(
                            "Country focus (bounded) → %d countries, continents=%s, cells=%d",
                            len(codes),
                            ",".join(continent_order),
                            sum(len(v) for v in cells_by_continent.values()),
                        )
                    else:
                        logger.info(
                            "Region walk restricted to %d allowlisted countries: %s "
                            "(global walk — some codes lack a bbox)",
                            len(allow),
                            ",".join(codes),
                        )

            sampler = RegionSampler(
                resolution=self._config.region_resolution,
                radius_km=self._config.region_radius_km,
                state_dir=self._config.runtime_dir / "regions",
                continent_order=continent_order,
                land_filter=land_filter,
                country_resolver=country_resolver,
                cells_by_continent=cells_by_continent,
                cell_radius_km=cell_radius_km,
            )
            self._region_sampler = sampler
        return sampler

    def _global_watchlist(self) -> list[WatchlistCell]:
        """A1 — the next batch of global regions × configured feedstocks.

        Each region (an H3 cell center walked continent-by-continent, never
        repeating) becomes one cell per feedstock. Country/feedstock-type
        detection per region is A2/A3; for now every region runs the configured
        desks, tagged with the region's continent + H3 index.
        """
        sampler = self._get_region_sampler()
        regions = sampler.next_regions(self._config.region_batch)
        cells: list[WatchlistCell] = []
        for region in regions:
            country = region.country_iso2 or self._config.country_iso2
            feedstocks = self._feedstocks_for(
                latitude=region.latitude,
                longitude=region.longitude,
                country_iso2=country,
                continent=region.continent,
            )
            for feedstock in feedstocks:
                cells.append(
                    WatchlistCell(
                        feedstock=feedstock,
                        country_iso2=country,
                        region_label=f"{region.continent}/{region.h3_index}",
                        latitude=region.latitude,
                        longitude=region.longitude,
                        radius_km=region.radius_km,
                        languages=self._config.languages,
                    )
                )
        return cells

    def _desk_for(self, feedstock: str) -> FeedstockDesk:
        # M3 — the desk cache is shared across the parallel fan-out; build-once
        # under a lock so two regions can't race to construct the same desk.
        with self._desk_lock:
            desk = self._desks.get(feedstock)
            if desk is None:
                desk = FeedstockDesk(
                    feedstock,
                    config=self._config,
                    budget=self._budget,
                    kg_store=self._kg_store,
                    discovery_fn=self._discovery_fn,
                )
                self._desks[feedstock] = desk
            return desk

    # ── learning loop + model telemetry (P5) ──────────────────────────────────

    def _ingest_lessons(self) -> int:
        """Read operator-correction lessons for the swarm's country and return
        the count (read-only). Closes the loop visibly: desks "see" prior
        corrections every cycle. Country `_overrides` already apply
        automatically inside each run; lessons-into-plan-weights is a later
        refinement. Never fatal."""
        if not self._config.ingest_lessons:
            return 0
        try:
            from src.agentic_layer.services.reflexion_writeback import lessons_for_country

            return len(lessons_for_country(self._config.country_iso2))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Lessons ingestion failed (non-fatal): %s", exc)
            return 0

    def _active_gatv2_version(self) -> str | None:
        """The GATv2 checkpoint the swarm's live runs will warm-start from
        (the registry's `latest` pointer). Surfaced so the operator can see
        which model is in force. Lazy + exception-safe (torch-free read)."""
        try:
            from src.neural_graphs.model_registry import GATv2ModelRegistry

            return GATv2ModelRegistry().latest_version()
        except Exception as exc:  # noqa: BLE001
            logger.debug("GATv2 version probe skipped: %s", exc)
            return None

    # ── run ─────────────────────────────────────────────────────────────────

    def _run_one_desk(self, cell: WatchlistCell) -> DeskCycleReport:
        """Run a single desk for one cell. Owns the per-desk error boundary so a
        single bad cell can't halt the sweep, and tags LLM telemetry with the
        region (M2 context) so spend is attributable per region."""
        desk = self._desk_for(cell.feedstock)
        try:
            with llm_context(region=cell.region_label):
                return desk.run_cycle(cell)
        except Exception as exc:  # noqa: BLE001 — one bad cell can't halt the sweep
            logger.exception("Desk %s failed on %s", cell.feedstock, cell.region_label)
            return DeskCycleReport(
                feedstock=cell.feedstock,
                region_label=cell.region_label,
                country_iso2=cell.country_iso2,
                mode=self._config.mode.value,
                specialist=None,
                action="error",
                notes=[f"desk raised: {exc}"],
                started_at=utc_now_iso(),
                finished_at=utc_now_iso(),
            )

    def _run_cells_parallel(self, cells: list[WatchlistCell]) -> list[DeskCycleReport]:
        """M3 — Swarm Master fan-out: group cells by region, run regions
        concurrently (`region_concurrency`), each Region Planner running its
        desks concurrently (`desk_concurrency`). Report order is preserved
        (region order, then cell order) so output is deterministic."""
        groups: dict[str, list[WatchlistCell]] = {}
        for cell in cells:
            groups.setdefault(cell.region_label, []).append(cell)
        planners = [
            RegionPlanner(
                region_label=label,
                cells=group,
                desk_runner=self._run_one_desk,
                desk_concurrency=self._config.desk_concurrency,
            )
            for label, group in groups.items()
        ]

        async def _orchestrate() -> list[DeskCycleReport]:
            region_sem = asyncio.Semaphore(max(1, self._config.region_concurrency))

            async def _run_planner(planner: RegionPlanner) -> list[DeskCycleReport]:
                async with region_sem:
                    return await planner.run()

            per_region = await asyncio.gather(*[_run_planner(p) for p in planners])
            return [report for region_reports in per_region for report in region_reports]

        return asyncio.run(_orchestrate())

    @staticmethod
    def _current_llm_usd() -> float:
        """Cumulative process-wide LLM $ from telemetry (0.0 if unavailable)."""
        try:
            from src.runtime.llm_telemetry import get_llm_metrics_snapshot

            return float(get_llm_metrics_snapshot().get("totals", {}).get("cost_usd", 0.0))
        except Exception:  # noqa: BLE001 — telemetry must never break the loop
            return 0.0

    def _sync_spend_to_budget(self, units_before: float) -> None:
        """Feed real money into the budget's USD ledger so the kill-switch can
        trip: the LLM-$ delta since the last sync (provider=llm) and the
        provider-unit delta this cycle converted to $ (provider=google)."""
        try:
            total_llm = self._current_llm_usd()
            llm_delta = max(0.0, total_llm - self._llm_usd_synced)
            if llm_delta > 0:
                self._budget.record_usd(llm_delta, provider="llm")
            self._llm_usd_synced = total_llm
            units_delta = max(0.0, self._budget.spent_today() - units_before)
            provider_usd = units_delta * float(self._config.usd_per_cost_unit)
            if provider_usd > 0:
                self._budget.record_usd(provider_usd, provider="google")
        except Exception as exc:  # noqa: BLE001 — accounting must never break a run
            logger.warning("USD spend sync skipped: %s", exc)

    def _geo_enrich_pass(self) -> int:
        """M6 — after a live cycle, enrich up to `geo_enrich_max` geocoded KG
        entities (Elevation/AirQuality/Solar/Address) and persist the geo-context.
        Budget-gated per entity; a no-op when the flag is off, no providers are
        available, or the store lacks the read/write surface. Never fatal."""
        if not self._config.geo_enrich:
            return 0
        try:
            from src.agentic_layer.services.google_geo_enricher import (
                get_google_geo_enricher,
            )

            enricher = get_google_geo_enricher()
            store = self._kg_store
            if not enricher.available() or store is None:
                return 0
            if not (hasattr(store, "all_entities") and hasattr(store, "upsert_entity")):
                return 0
            estimate = max(0.0, enricher.max_cost_units)
            enriched = 0
            for entity in store.all_entities():
                if enriched >= self._config.geo_enrich_max:
                    break
                # Only geocoded entities not yet geo-enriched.
                if entity.latitude is None or entity.longitude is None:
                    continue
                if entity.elevation_m is not None:
                    continue
                if estimate > 0 and not self._budget.can_spend(estimate):
                    break  # budget exhausted — stop enriching
                updated = enricher.enrich_entity(entity)
                if updated is None:
                    continue
                self._budget.record(estimate)
                store.upsert_entity(updated, run_ref="geo-enrich")
                enriched += 1
            return enriched
        except Exception as exc:  # noqa: BLE001 — enrichment must never break a run
            logger.warning("Geo-enrichment pass skipped: %s", exc)
            return 0

    def run_cycle(self, watchlist: list[WatchlistCell] | None = None) -> SwarmCycleReport:
        self._cycle_unsupported = set()  # A2 — reset per cycle (populated by detection)
        # Daily $ kill-switch: once the day's spend crosses the ceiling, pause —
        # the daemon keeps looping but the cycle plans/spends nothing until the
        # UTC-day ledger resets. The cost-unit ceiling still gates each call too.
        if self._budget.kill_switch_tripped():
            logger.warning(
                "Daily USD kill-switch tripped (%.4f spent / %.4f cap) — pausing this cycle.",
                self._budget.spent_usd_today(),
                self._budget.usd_ceiling,
            )
            paused = SwarmCycleReport(
                cycle_id=uuid4().hex[:12],
                mode=self._config.mode.value,
                enabled=self._config.enabled,
                started_at=utc_now_iso(),
                finished_at=utc_now_iso(),
                paused=True,
                spent_usd_today=round(self._budget.spent_usd_today(), 6),
                budget_remaining_units=self._budget.remaining(),
            )
            self._emit_telemetry(paused)
            return paused

        # Query LLM Wiki for general heuristics & regional details
        try:
            from src.runtime.swarm.consolidation_daemon import LLMWikiStore
            wiki = LLMWikiStore()
            heuristics = wiki.get_section("root", "heuristics")
            region_tips = wiki.get_section("regions", self._config.country_iso2.upper())
            if heuristics or region_tips:
                logger.info("Mem-EM: Conductor loaded active LLM Wiki guidelines to optimize swarm priors.")
        except Exception as exc:  # noqa: BLE001
            logger.debug("Swarm Conductor: could not load LLM Wiki guidelines: %s", exc)

        units_before = self._budget.spent_today()
        cells = watchlist if watchlist is not None else self.default_watchlist()
        cycle = SwarmCycleReport(
            cycle_id=uuid4().hex[:12],
            mode=self._config.mode.value,
            enabled=self._config.enabled,
            started_at=utc_now_iso(),
            cells_total=len(cells),
            lessons_ingested=self._ingest_lessons(),
            active_gatv2_version=self._active_gatv2_version(),
        )
        # Default (1/1) keeps the exact sequential sweep; >1 opts into parallelism.
        parallel = self._config.region_concurrency > 1 or self._config.desk_concurrency > 1
        if parallel and cells:
            reports = self._run_cells_parallel(cells)
        else:
            reports = [self._run_one_desk(cell) for cell in cells]
        for report in reports:
            cycle.reports.append(report)
            cycle.desks_run += 1
            cycle.total_estimated_cost_units += report.estimated_cost_units
            cycle.total_kg_priors += report.kg_prior_count

        cycle.total_estimated_cost_units = round(cycle.total_estimated_cost_units, 2)
        # Feed real spend into the USD ledger, then surface the day's total.
        self._sync_spend_to_budget(units_before)
        cycle.spent_usd_today = round(self._budget.spent_usd_today(), 6)
        cycle.budget_remaining_units = self._budget.remaining()
        cycle.unsupported_types = sorted(self._cycle_unsupported)
        # A3 — create experts for the unsupported types (next cycle runs them).
        if self._config.auto_create_experts and cycle.unsupported_types:
            cycle.created_experts = self._create_missing_experts()
        # M6 — enrich geocoded KG entities with Google geo-context (budget-gated).
        cycle.geo_enriched = self._geo_enrich_pass()
        # The enrichment pass may have spent units → refresh the $ ledger + totals.
        if cycle.geo_enriched:
            self._sync_spend_to_budget(units_before)
            cycle.spent_usd_today = round(self._budget.spent_usd_today(), 6)
            cycle.budget_remaining_units = self._budget.remaining()
        cycle.finished_at = utc_now_iso()
        self._emit_telemetry(cycle)
        return cycle

    def _emit_telemetry(self, cycle: SwarmCycleReport) -> None:
        """Append one JSON line to ``swarm.jsonl`` (consumed later by SSE/cockpit)."""
        try:
            path = self._config.telemetry_path
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(cycle.to_dict()) + "\n")
        except Exception as exc:  # noqa: BLE001 — telemetry must never break a run
            logger.warning("Could not write swarm telemetry: %s", exc)


# ── CLI ─────────────────────────────────────────────────────────────────────


def _format_summary(cycle: SwarmCycleReport) -> str:
    lines = [
        f"Swarm cycle {cycle.cycle_id} — mode={cycle.mode} enabled={cycle.enabled}",
        f"  cells={cycle.cells_total} desks_run={cycle.desks_run} "
        f"est_cost={cycle.total_estimated_cost_units} units "
        f"kg_priors={cycle.total_kg_priors} budget_left={cycle.budget_remaining_units} "
        f"lessons={cycle.lessons_ingested} gatv2={cycle.active_gatv2_version or 'none'}",
    ]
    for r in cycle.reports:
        lines.append(
            f"  • {r.feedstock:<18} {r.region_label:<12} "
            f"[{r.action}] queries={r.planned_query_count} "
            f"est={r.estimated_cost_units}u priors={r.kg_prior_count} "
            f"specialist={r.specialist}"
        )
    return "\n".join(lines)


def run_daemon(
    conductor: SwarmConductor,
    *,
    interval_seconds: float,
    max_cycles: int | None = None,
    max_runtime_seconds: float | None = None,
    sleep_fn=time.sleep,
    clock=time.monotonic,
) -> int:
    """Run cycles on a loop until interrupted, `max_cycles`, or `max_runtime_seconds`.

    This is the P5 always-on heartbeat. An external scheduler (Cloud Scheduler
    / systemd timer / cron) can call ``main`` once per tick instead; the daemon
    is the in-process equivalent for hosts that prefer a long-lived worker.
    `max_runtime_seconds` is the wall-clock "stop by time" guardrail — it stops
    cleanly at a cycle boundary (never mid-cycle), so all state is persisted and
    reports are complete. `max_cycles` + injectable `sleep_fn`/`clock` keep it
    test-friendly.
    """
    completed = 0
    start = clock()
    try:
        while True:
            if max_runtime_seconds is not None and (clock() - start) >= max_runtime_seconds:
                logger.info(
                    "Swarm daemon reached max runtime (%.1fh) after %d cycle(s) — stopping cleanly.",
                    max_runtime_seconds / 3600.0, completed,
                )
                return 0
            cycle = conductor.run_cycle()
            completed += 1
            print(_format_summary(cycle), flush=True)
            if max_cycles is not None and completed >= max_cycles:
                return 0
            sleep_fn(max(1.0, float(interval_seconds)))
    except KeyboardInterrupt:  # pragma: no cover - operator Ctrl-C
        logger.info("Swarm daemon stopped after %d cycle(s).", completed)
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Autonomous Feedstock Swarm.")
    parser.add_argument(
        "--mode",
        choices=(SwarmMode.SHADOW.value, SwarmMode.LIVE.value),
        default=None,
        help="Override WTB_SWARM_MODE for this invocation.",
    )
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON.")
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Run continuously on WTB_SWARM_INTERVAL_SECONDS instead of one cycle.",
    )
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=None,
        help="Override the daemon loop interval (seconds).",
    )
    parser.add_argument(
        "--max-cycles",
        type=int,
        default=None,
        help="Stop the daemon after N cycles (mainly for testing).",
    )
    parser.add_argument(
        "--max-hours",
        type=float,
        default=None,
        help="Stop the daemon cleanly after N wall-clock hours (overrides "
        "WTB_SWARM_MAX_RUNTIME_HOURS). State is persisted; reports stay complete.",
    )
    args = parser.parse_args(argv)

    config = SwarmConfig.from_env()
    if args.mode is not None:
        config = replace(config, mode=SwarmMode.coerce(args.mode))

    conductor = SwarmConductor(config)

    if args.daemon:
        interval = args.interval_seconds if args.interval_seconds is not None else config.interval_seconds
        max_hours = args.max_hours if args.max_hours is not None else config.max_runtime_hours
        max_runtime_seconds = max_hours * 3600.0 if max_hours and max_hours > 0 else None
        logger.info(
            "Swarm daemon starting — interval=%.0fs mode=%s max_runtime=%s",
            interval, config.mode.value,
            f"{max_hours:.1f}h" if max_runtime_seconds else "unbounded",
        )
        return run_daemon(
            conductor,
            interval_seconds=interval,
            max_cycles=args.max_cycles,
            max_runtime_seconds=max_runtime_seconds,
        )

    cycle = conductor.run_cycle()
    print(_format_summary(cycle))
    if args.json:
        print(json.dumps(cycle.to_dict(), indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())


__all__ = ["SwarmConductor", "main", "run_daemon"]
