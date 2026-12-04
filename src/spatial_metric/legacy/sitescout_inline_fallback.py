"""Legacy inline SiteScout fallback used by PoiRegistryBuilder.

This module captures the *exact* behaviour of the deprecated
``PoiRegistryBuilder._run_site_scout_discovery`` method that used to live
in :mod:`src.spatial_metric.poi_registry`. It is retained behind the
``WTB_REQUIRE_APPROVED_REGISTRY`` flag (default off) for one release
cycle to keep CLI runs and tests that haven't migrated to the new
:class:`src.workflow.SpatialIntelligenceWorkflow` operational.

Why it was extracted:
  * The pipeline used to call ``SiteScoutAgent`` twice transitively
    (once via ``TensorProjector.projector`` and once via
    ``GraphDatasetBuilder``). The end-to-end refactor (see plan units 2
    and 4) makes Phase 0 the single discovery entry point.
  * Keeping the legacy path inside ``poi_registry`` cluttered the file
    with 150+ lines of fallback logic that only ran in non-canonical
    invocations.

When ``WTB_REQUIRE_APPROVED_REGISTRY=1`` is the default (next release),
this module is removed entirely.
"""
from __future__ import annotations

import warnings
from typing import Any

import osmnx as ox
from pyproj import Transformer

from src.agentic_layer.site_scout_agent import SiteScoutAgent
from src.config.logger import get_logger
from src.config.settings import config

logger = get_logger("PoiRegistry.legacy")


_DEPRECATION_EMITTED = False


def _emit_deprecation_once() -> None:
    """Emit a one-time DeprecationWarning the first time the legacy
    fallback is invoked. Subsequent calls are silent so the run log
    doesn't drown in warnings.
    """
    global _DEPRECATION_EMITTED
    if _DEPRECATION_EMITTED:
        return
    _DEPRECATION_EMITTED = True
    warnings.warn(
        (
            "PoiRegistryBuilder fell back to the inline SiteScout discovery "
            "path because no approved candidate registry was supplied. "
            "This invocation is deprecated; migrate to "
            "`src.workflow.SpatialIntelligenceWorkflow` and set "
            "`WTB_REQUIRE_APPROVED_REGISTRY=1` to disable this fallback. "
            "The legacy path will be removed in the next major release."
        ),
        DeprecationWarning,
        stacklevel=3,
    )


def reset_deprecation_flag() -> None:
    """Test hook — re-arm the one-time warning between tests."""
    global _DEPRECATION_EMITTED
    _DEPRECATION_EMITTED = False


def _merge_query_tags(existing_site: dict[str, Any], discovered_site: dict[str, Any]) -> None:
    existing_queries = [str(value) for value in existing_site.get("site_scout_queries", [])]
    for query in discovered_site.get("matched_queries", []):
        safe_query = str(query)
        if safe_query not in existing_queries:
            existing_queries.append(safe_query)
    if existing_queries:
        existing_site["site_scout_queries"] = existing_queries


def run_site_scout_discovery_legacy(
    *,
    graph,
    named_sites: list[dict[str, Any]],
    pome_nodes: dict[str, float],
    poultry_nodes: dict[str, float],
    parsing: dict[str, Any],
    allow_inventory_fallback: bool,
    anchor_site: tuple[float, float] | None,
    anchor_radius_km: float,
    heuristic_feedstock_plan: dict[str, Any],
    feedstock_inventory_path,
    metric_crs: str,
) -> dict[str, Any]:
    """Inline SiteScout discovery fallback.

    This is the original behaviour of
    ``PoiRegistryBuilder._run_site_scout_discovery`` lifted verbatim into
    a standalone function so the public ``PoiRegistryBuilder`` is free of
    direct ``SiteScoutAgent`` imports.

    Side-effects:
        * Mutates ``named_sites``, ``pome_nodes``, ``poultry_nodes``,
          and ``parsing`` in place to preserve the legacy contract.
        * Records a deprecation flag on ``parsing['site_scout']`` so the
          circuit breaker can detect that the run used the fallback
          path.
    """
    _emit_deprecation_once()

    if anchor_site is None:
        discovery = {
            "status": "disabled",
            "reason": "anchor_site_not_provided",
            "counts": {
                "total_sites": 0,
                "by_category": {},
                "matched_named_sites": 0,
                "new_snapped_sites": 0,
                "supplemental_sites": 0,
            },
            "sites": [],
        }
        parsing["site_scout"] = {
            "mode": "disabled",
            "reason": "anchor_site_not_provided",
            "legacy_fallback": True,
        }
        return discovery

    try:
        hunter = SiteScoutAgent()
        discovery = hunter.discover_spatial_pois(
            latitude=float(anchor_site[0]),
            longitude=float(anchor_site[1]),
            radius_km=anchor_radius_km,
            discovery_plan=heuristic_feedstock_plan,
            inventory_path=feedstock_inventory_path,
            allow_inventory_fallback=allow_inventory_fallback,
        )
    except Exception as exc:
        message = str(exc)
        parsing["site_scout"] = {
            "mode": "error",
            "reason": message,
            "legacy_fallback": True,
        }
        return {
            "status": "error",
            "reason": message,
            "counts": {
                "total_sites": 0,
                "by_category": {},
                "matched_named_sites": 0,
                "new_snapped_sites": 0,
                "supplemental_sites": 0,
            },
            "sites": [],
        }

    named_sites_by_source = {
        str(site.get("source_id", "")).strip(): site
        for site in named_sites
        if str(site.get("source_id", "")).strip()
    }
    named_sites_by_signature = {
        (
            str(site.get("name", "")).strip().lower(),
            str(site.get("category", "")).strip().lower(),
        ): site
        for site in named_sites
        if str(site.get("name", "")).strip()
    }
    transformer = Transformer.from_crs(config.Spatial.BASE_CRS, metric_crs, always_xy=True)
    supplemental_sites: list[dict[str, Any]] = []
    matched_named_sites = 0
    new_snapped_sites = 0

    for discovered_site in discovery.get("sites", []):
        source_id = str(discovered_site.get("source_id", "")).strip()
        category = str(discovered_site.get("category", "unknown")).strip().lower() or "unknown"
        signature = (
            str(discovered_site.get("name", "")).strip().lower(),
            category,
        )
        existing_site = named_sites_by_source.get(source_id) or named_sites_by_signature.get(signature)
        if existing_site is not None:
            if source_id and not str(existing_site.get("source_id", "")).strip():
                existing_site["source_id"] = source_id
            existing_site["site_scout_discovered"] = True
            existing_site["site_scout_distance_km"] = float(discovered_site.get("distance_km", 0.0) or 0.0)
            _merge_query_tags(existing_site, discovered_site)
            matched_named_sites += 1
            continue

        if category not in {"pome", "poultry"}:
            supplemental_sites.append(
                {
                    "source_id": source_id,
                    "name": str(discovered_site.get("name", "")).strip(),
                    "category": category,
                    "feedstock": str(discovered_site.get("feedstock", "")).strip(),
                    "lat": float(discovered_site.get("lat", 0.0) or 0.0),
                    "lon": float(discovered_site.get("lon", 0.0) or 0.0),
                    "distance_km": float(discovered_site.get("distance_km", 0.0) or 0.0),
                    "matched_queries": list(discovered_site.get("matched_queries", [])),
                    "thermo_role": str(discovered_site.get("thermo_role", "")),
                    "matched_target_id": str(discovered_site.get("matched_target_id", "")),
                    "provider": str(discovered_site.get("provider", "")),
                }
            )
            continue

        source_lon = float(discovered_site.get("lon", 0.0) or 0.0)
        source_lat = float(discovered_site.get("lat", 0.0) or 0.0)
        metric_x, metric_y = transformer.transform(source_lon, source_lat)
        snapped = ox.nearest_nodes(graph, X=[metric_x], Y=[metric_y])
        snapped_value = snapped[0] if hasattr(snapped, "__len__") and not isinstance(snapped, str) else snapped
        safe_node = str(snapped_value)
        capacity = float(discovered_site.get("volume_tpd", 0.0) or 0.0)
        if category == "pome":
            pome_nodes[safe_node] = pome_nodes.get(safe_node, 0.0) + capacity
        else:
            poultry_nodes[safe_node] = poultry_nodes.get(safe_node, 0.0) + capacity
        appended_site = {
            "node_id": safe_node,
            "source_id": source_id,
            "name": str(discovered_site.get("name", "")).strip() or f"SiteScout {category.title()} Source",
            "category": category,
            "wgs84_lat": source_lat,
            "wgs84_lon": source_lon,
            "capacity": capacity,
            "feedstock": str(discovered_site.get("feedstock", "")).strip(),
            "source_file": str(discovered_site.get("provider", "")) or feedstock_inventory_path.name,
            "site_scout_discovered": True,
            "site_scout_distance_km": float(discovered_site.get("distance_km", 0.0) or 0.0),
            "site_scout_queries": list(discovered_site.get("matched_queries", [])),
            "thermo_role": str(discovered_site.get("thermo_role", "")),
            "matched_target_id": str(discovered_site.get("matched_target_id", "")),
        }
        named_sites.append(appended_site)
        named_sites_by_source[source_id] = appended_site
        named_sites_by_signature[(appended_site["name"].strip().lower(), category)] = appended_site
        new_snapped_sites += 1

    counts = dict(discovery.get("counts", {}))
    counts["matched_named_sites"] = int(matched_named_sites)
    counts["new_snapped_sites"] = int(new_snapped_sites)
    counts["supplemental_sites"] = int(len(supplemental_sites))
    discovery["counts"] = counts
    discovery["supplemental_sites"] = supplemental_sites
    parsing["site_scout"] = {
        "mode": str(discovery.get("status", "unknown")),
        "radius_km": float(discovery.get("radius_km", 0.0) or 0.0),
        "queries": list(discovery.get("queries", [])),
        "counts": counts,
        "reason": discovery.get("reason"),
        "provider": dict(discovery.get("provider", {})) if isinstance(discovery.get("provider"), dict) else {},
        "inventory_fallback_used": bool(discovery.get("inventory_fallback_used", False)),
        "discovery_plan": heuristic_feedstock_plan,
        "legacy_fallback": True,
    }
    return discovery
