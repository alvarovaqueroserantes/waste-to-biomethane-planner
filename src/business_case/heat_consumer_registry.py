"""W11 — Heat-consumer registry + clustering helper.

Client's comment #14 (paraphrased): "We need to use waste heat, so we
need to know where we can get it (the other way around)". This module
inverts the historical objective by treating heat *consumers* as the
primary anchors that biogas hubs should snap to.

Public surface
==============
``build_heat_consumer_context(candidates, *, hub_lat, hub_lon, cluster_radius_km)``
    For a candidate hub (lat,lon), compute:
      * nearest heat consumer + distance
      * weighted cluster centroid of all consumers within radius
      * heat_anchor_score (0–1) usable as a sampling weight in ALNS
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable

# Default cluster radius matches the existing waste_heat_decay_km
# (8 km) and the heat-curve exponential constant in site_selector.
DEFAULT_CLUSTER_RADIUS_KM: float = 12.0
DEFAULT_HEAT_DECAY_KM: float = 8.0


@dataclass(frozen=True)
class HeatConsumerCluster:
    size: int
    weighted_mwh: float
    distance_to_centroid_km: float
    nearest_consumer_id: str | None
    nearest_consumer_distance_km: float
    cluster_centroid_lat: float | None
    cluster_centroid_lon: float | None


def haversine_km(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    radius_km = 6371.0088
    d_lat = math.radians(lat_b - lat_a)
    d_lon = math.radians(lon_b - lon_a)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat_a)) * math.cos(math.radians(lat_b))
        * math.sin(d_lon / 2.0) ** 2
    )
    return 2.0 * radius_km * math.asin(math.sqrt(a))


def _consumer_lat_lon(c: dict[str, Any]) -> tuple[float, float] | None:
    lat = c.get("lat") or c.get("wgs84_lat")
    lon = c.get("lon") or c.get("wgs84_lon")
    if lat in (None, "") or lon in (None, ""):
        return None
    try:
        return float(lat), float(lon)
    except (TypeError, ValueError):
        return None


def _consumer_demand_mwh(c: dict[str, Any]) -> float:
    """Best-effort thermal demand estimator."""
    explicit = c.get("annual_thermal_mwh")
    if explicit is not None:
        try:
            return float(explicit)
        except (TypeError, ValueError):
            pass
    peak_kw = c.get("peak_demand_kw")
    if peak_kw is not None:
        try:
            # 4000-hour load factor (industrial heat baseline)
            return float(peak_kw) * 4000.0 / 1000.0
        except (TypeError, ValueError):
            pass
    return 0.0


def build_heat_consumer_context(
    candidates: Iterable[dict[str, Any]],
    *,
    hub_lat: float,
    hub_lon: float,
    cluster_radius_km: float = DEFAULT_CLUSTER_RADIUS_KM,
) -> HeatConsumerCluster:
    """Reduce a list of heat-consumer candidates into a single cluster view
    around the hub coordinate.

    Used by:
      * :func:`heat_anchor_score` — to score candidate hub positions
      * The frontend executive map — to overlay nearby consumer pins
    """
    consumers = [c for c in candidates if str(c.get("optimizer_category") or c.get("category")) == "heat_consumer"]

    if not consumers:
        return HeatConsumerCluster(
            size=0,
            weighted_mwh=0.0,
            distance_to_centroid_km=float("inf"),
            nearest_consumer_id=None,
            nearest_consumer_distance_km=float("inf"),
            cluster_centroid_lat=None,
            cluster_centroid_lon=None,
        )

    nearest_id: str | None = None
    nearest_distance: float = float("inf")
    in_cluster: list[tuple[float, float, float, str]] = []  # lat, lon, demand, id
    for c in consumers:
        latlon = _consumer_lat_lon(c)
        if latlon is None:
            continue
        lat, lon = latlon
        d_km = haversine_km(hub_lat, hub_lon, lat, lon)
        cid = str(c.get("candidate_id") or c.get("source_id") or "")
        if d_km < nearest_distance:
            nearest_distance = d_km
            nearest_id = cid
        if d_km <= cluster_radius_km:
            in_cluster.append((lat, lon, _consumer_demand_mwh(c), cid))

    if not in_cluster:
        return HeatConsumerCluster(
            size=0,
            weighted_mwh=0.0,
            distance_to_centroid_km=nearest_distance,
            nearest_consumer_id=nearest_id,
            nearest_consumer_distance_km=nearest_distance,
            cluster_centroid_lat=None,
            cluster_centroid_lon=None,
        )

    # MWh-weighted centroid
    total_demand = sum(x[2] for x in in_cluster) or 1.0
    centroid_lat = sum(x[0] * (x[2] or 1.0) for x in in_cluster) / sum(
        x[2] or 1.0 for x in in_cluster
    )
    centroid_lon = sum(x[1] * (x[2] or 1.0) for x in in_cluster) / sum(
        x[2] or 1.0 for x in in_cluster
    )
    distance_to_centroid_km = haversine_km(hub_lat, hub_lon, centroid_lat, centroid_lon)

    return HeatConsumerCluster(
        size=len(in_cluster),
        weighted_mwh=total_demand,
        distance_to_centroid_km=distance_to_centroid_km,
        nearest_consumer_id=nearest_id,
        nearest_consumer_distance_km=nearest_distance,
        cluster_centroid_lat=centroid_lat,
        cluster_centroid_lon=centroid_lon,
    )


def heat_anchor_score(
    cluster: HeatConsumerCluster,
    *,
    cluster_size_norm: int = 5,
    decay_km: float = DEFAULT_HEAT_DECAY_KM,
    alpha: float = 0.35,
) -> float:
    """Convert a HeatConsumerCluster into a sampling weight in [0, alpha].

    Used by ALNS candidate-seeding (W11 objective refactor):

        weight = α × normalised_size × exp(-d_centroid / decay_km)

    The result is bounded by α (default 0.35 to match the historical
    waste-heat bonus cap) so the heat term cannot wholly dominate the
    feedstock-density signal.
    """
    if cluster.size == 0 or cluster.cluster_centroid_lat is None:
        return 0.0
    norm_size = min(1.0, cluster.size / float(max(1, cluster_size_norm)))
    decay = math.exp(-cluster.distance_to_centroid_km / max(decay_km, 1e-6))
    return float(alpha * norm_size * decay)


def objective_mode_from_env(default: str = "feedstock_first") -> str:
    """Resolve the objective mode from the env var ``WTB_OBJECTIVE_MODE``.

    Accepts: ``feedstock_first``, ``heat_first``, ``balanced``.
    """
    import os
    raw = os.getenv("WTB_OBJECTIVE_MODE", "").strip().lower()
    if raw in {"feedstock_first", "heat_first", "balanced"}:
        return raw
    return default
