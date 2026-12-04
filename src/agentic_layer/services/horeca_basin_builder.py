"""W10 — HORECA / aggregated-basin discovery primitive.

Client's comment #9: "every restaurant, house, hotel is a producer of
organic waste (but these are not industrial organic waste producers)".
Diffuse residential / commercial organic-waste streams cannot be
collected candidate-by-candidate; we model them as **basins** —
one row per administrative unit (district / mukim).

Tonnage estimate
================
    monthly_organic_tons =
        (restaurants × restaurant_kg_per_day +
         fast_food × fast_food_kg_per_day +
         cafes × cafe_kg_per_day +
         hotels × hotel_rooms_avg × hotel_kg_per_room_per_day +
         households × household_kg_per_day) × 30 / 1000

Density coefficients live in ``config/discovery_keywords/horeca_basin.yaml``.

The builder accepts an OSM-query result + a population grid, and emits
SiteScout-compatible candidate rows with ``optimizer_category = "horeca_basin"``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.agentic_layer.config.keyword_corpus import load_corpus


@dataclass(frozen=True)
class BasinInput:
    """One administrative unit to aggregate."""

    basin_id: str
    admin_level: str
    centroid_lat: float
    centroid_lon: float
    restaurant_count: int = 0
    fast_food_count: int = 0
    cafe_count: int = 0
    hotel_count: int = 0
    hotel_rooms_avg: float = 12.0
    household_count: int = 0
    bbox: dict[str, float] | None = None
    country_iso2: str = ""


@dataclass(frozen=True)
class BasinCandidate:
    """A SiteScout-compatible row produced by the builder."""

    candidate_id: str
    company_name: str
    category: str
    optimizer_category: str
    thermo_role: str
    lat: float
    lon: float
    estimated_waste_tons_monthly: float
    tonnage_source: str
    confidence_score: float
    waste_relevance_score: float
    priority_score: float
    matched_target_id: str
    source_type: str
    provider: str
    approval_state: str
    promote_to_optimizer: bool
    location_label: str
    extra: dict[str, Any] = field(default_factory=dict)

    def to_candidate_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "candidate_id": self.candidate_id,
            "company_name": self.company_name,
            "category": self.category,
            "optimizer_category": self.optimizer_category,
            "thermo_role": self.thermo_role,
            "lat": self.lat,
            "lon": self.lon,
            "estimated_waste_tons_monthly": self.estimated_waste_tons_monthly,
            "tonnage_source": self.tonnage_source,
            "confidence_score": self.confidence_score,
            "waste_relevance_score": self.waste_relevance_score,
            "priority_score": self.priority_score,
            "matched_target_id": self.matched_target_id,
            "source_type": self.source_type,
            "provider": self.provider,
            "approval_state": self.approval_state,
            "promote_to_optimizer": self.promote_to_optimizer,
            "location_label": self.location_label,
        }
        d.update(self.extra)
        return d


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_basin_candidate(
    basin: BasinInput,
    *,
    coefficients: dict[str, float] | None = None,
) -> BasinCandidate:
    """Compute the monthly waste estimate and emit a candidate row.

    Coefficients default to ``config/discovery_keywords/horeca_basin.yaml``.
    """
    corp = load_corpus().get("horeca_basin")
    coef = dict(coefficients or (corp.density_coefficients if corp else {}))
    # Defaults if the YAML field is missing entirely
    coef.setdefault("restaurant_kg_per_day", 25.0)
    coef.setdefault("fast_food_kg_per_day", 18.0)
    coef.setdefault("cafe_kg_per_day", 8.0)
    coef.setdefault("hotel_kg_per_room_per_day", 1.2)
    coef.setdefault("household_kg_per_day", 0.4)

    daily_kg = (
        basin.restaurant_count * float(coef["restaurant_kg_per_day"])
        + basin.fast_food_count * float(coef["fast_food_kg_per_day"])
        + basin.cafe_count * float(coef["cafe_kg_per_day"])
        + basin.hotel_count * basin.hotel_rooms_avg * float(coef["hotel_kg_per_room_per_day"])
        + basin.household_count * float(coef["household_kg_per_day"])
    )
    monthly_tons = (daily_kg * 30.0) / 1000.0

    target_id = corp.target_id if corp else "horeca_aggregated_basin"
    cid = f"horeca:basin:{basin.basin_id}"
    name = f"HORECA basin {basin.basin_id}"

    # Constitutional-critic ceiling: density-model confidence capped at 0.6.
    confidence = 0.6 if monthly_tons > 0 else 0.2
    waste_relevance = 0.85 if monthly_tons > 5.0 else 0.55
    priority = round(min(0.9, 0.4 + 0.5 * min(1.0, monthly_tons / 200.0)), 4)

    return BasinCandidate(
        candidate_id=cid,
        company_name=name,
        category="horeca_basin",
        optimizer_category="horeca_basin",
        thermo_role=corp.thermo_role if corp else "nitrogen_rich",
        lat=basin.centroid_lat,
        lon=basin.centroid_lon,
        estimated_waste_tons_monthly=round(monthly_tons, 2),
        tonnage_source="density_model",
        confidence_score=confidence,
        waste_relevance_score=waste_relevance,
        priority_score=priority,
        matched_target_id=target_id,
        source_type="aggregated_basin",
        provider="horeca_basin_builder",
        approval_state="pending_review",
        promote_to_optimizer=False,
        location_label=basin.basin_id,
        extra={
            "admin_level": basin.admin_level,
            "restaurant_count": basin.restaurant_count,
            "fast_food_count": basin.fast_food_count,
            "cafe_count": basin.cafe_count,
            "hotel_count": basin.hotel_count,
            "household_count": basin.household_count,
            "collection_cost_profile": (corp.collection_cost_profile if corp else "diffuse_pickup"),
            "country_iso2": basin.country_iso2,
            "generated_at": _utc_now_iso(),
            "basin_bbox": basin.bbox,
        },
    )


def build_basins(basins: list[BasinInput]) -> list[dict[str, Any]]:
    """Convenience: convert a list of BasinInput → list of candidate dicts."""
    return [build_basin_candidate(b).to_candidate_dict() for b in basins]
