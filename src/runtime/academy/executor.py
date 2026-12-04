"""Academy job execution adapters."""
from __future__ import annotations

from typing import Any

from src.runtime.academy.schemas import RunJob


def execute_job(job: RunJob) -> dict[str, Any]:
    """Execute one Academy job on the current worker host.

    The worker intentionally calls the local execution helpers, not the public
    FastAPI-facing functions, so `WTB_EXECUTION_BACKEND=academy` cannot recurse
    back into the queue.
    """

    from src.api import service

    payload = dict(job.payload or {})
    city_slug = str(payload.get("citySlug") or payload.get("city_slug") or service.CANONICAL_CITY_SLUG)

    if job.job_type == "pipeline":
        return service._start_pipeline_local(
            city_slug,
            mode=str(payload.get("mode") or "macro_discovery"),
            scenario_id=job.scenario_id or payload.get("scenarioId"),
            source_run_ref=job.source_run_ref or payload.get("sourceRunRef"),
            anchor_site=payload.get("anchorSite"),
            anchor_label=payload.get("anchorLabel"),
            search_radius_km=payload.get("searchRadiusKm"),
            provider_overrides=payload.get("providerOverrides"),
        )

    if job.job_type == "sitescout":
        return service._run_maps_sweep_local(city_slug, job.run_ref or payload.get("runRef"))

    if job.job_type == "tribunal":
        return service._start_agentic_local(city_slug=city_slug, run_ref=job.run_ref or payload.get("runRef"))

    if job.job_type == "meta_tool":
        from src.agentic_layer.meta_tools.bundles import build_default_registry

        registry = build_default_registry()
        tool_name = str(payload.get("tool") or payload.get("toolName") or "")
        return registry.run(tool_name, dict(payload.get("input") or {}))

    if job.job_type == "what_if":
        run_ref = job.run_ref or payload.get("runRef")
        if not run_ref:
            raise ValueError("what_if jobs require runRef")
        dashboard = service.get_dashboard_raw(city_slug, str(run_ref))
        from src.api.site_service import build_site_dashboard_response, simulate_site_what_if

        return simulate_site_what_if(build_site_dashboard_response(dashboard), dict(payload.get("input") or {}))

    raise ValueError(f"Unsupported job type: {job.job_type}")

