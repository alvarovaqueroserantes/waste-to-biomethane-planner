"""Flow-1 candidate map (B) — KG entities → GeoJSON for the cockpit world map.

Turns the cross-run Knowledge Graph (everything the autonomous swarm + the
operator runs have discovered) into a GeoJSON ``FeatureCollection`` the maplibre
"Swarm Map" page renders: one point per geocoded entity, with feedstock type,
country, known volume, and run provenance as feature properties. Read-only and
defensive — a missing/empty KG yields an empty collection.
"""

from __future__ import annotations

from typing import Any, Protocol


class _EntitySource(Protocol):
    def all_entities(self) -> list[Any]: ...


def _default_kg_store() -> _EntitySource | None:
    """Resolve the configured KG backend (json / postgres / neo4j) so the map
    renders whatever store the platform is actually writing to."""
    try:
        from src.agentic_layer.services.kg_store import get_default_kg_store

        return get_default_kg_store()
    except Exception:  # noqa: BLE001
        return None


def candidate_geojson(
    *,
    kg_store: _EntitySource | None = None,
    feedstock: str | None = None,
    country_iso2: str | None = None,
    limit: int = 5000,
) -> dict[str, Any]:
    """A GeoJSON FeatureCollection of geocoded KG entities, optionally filtered
    by feedstock category and/or country. Includes a compact ``summary`` (counts
    by feedstock + country) so the map can render facets without a second call."""
    store = kg_store if kg_store is not None else _default_kg_store()
    entities = store.all_entities() if store is not None else []

    feed = (feedstock or "").strip().lower() or None
    country = (country_iso2 or "").strip().upper() or None

    features: list[dict[str, Any]] = []
    by_feedstock: dict[str, int] = {}
    by_country: dict[str, int] = {}
    for entity in entities:
        lat = getattr(entity, "latitude", None)
        lon = getattr(entity, "longitude", None)
        if lat is None or lon is None:
            continue
        cat = getattr(entity, "feedstock_category", None)
        iso2 = getattr(entity, "country_iso2", None)
        if feed and (cat or "").lower() != feed:
            continue
        if country and (iso2 or "").upper() != country:
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [float(lon), float(lat)]},
                "properties": {
                    "entityId": getattr(entity, "entity_id", None),
                    "name": getattr(entity, "canonical_name", None),
                    "entityType": getattr(entity, "entity_type", None),
                    "feedstock": cat,
                    "countryIso2": iso2,
                    "latitude": float(lat),
                    "longitude": float(lon),
                    "locality": getattr(entity, "locality", None),
                    "region": getattr(entity, "region", None),
                    "formattedAddress": getattr(entity, "formatted_address", None),
                    "placeId": getattr(entity, "place_id", None),
                    "volumeTpdKnown": getattr(entity, "volume_tpd_known", None),
                    "industryLabel": getattr(entity, "industry_label", None),
                    # Curated assessment fields (latest discovery signal).
                    "estimatedTPerMonth": getattr(entity, "estimated_t_per_month", None),
                    "tonnageCitation": getattr(entity, "tonnage_citation", None),
                    "website": getattr(entity, "website", None),
                    "phone": getattr(entity, "phone", None),
                    "evidenceUrl": getattr(entity, "evidence_url", None),
                    "wasteRelevanceScore": getattr(entity, "waste_relevance_score", None),
                    "confidenceScore": getattr(entity, "confidence_score", None),
                    "assessmentSummary": getattr(entity, "assessment_summary", None),
                    "rating": getattr(entity, "rating", None),
                    "reviewsCount": getattr(entity, "reviews_count", None),
                    # M6 geo-context (present only when enriched).
                    "elevationM": getattr(entity, "elevation_m", None),
                    "airQualityAqi": getattr(entity, "air_quality_aqi", None),
                    "solarYearlyKwh": getattr(entity, "solar_yearly_kwh", None),
                    "firstSeenRun": getattr(entity, "first_seen_run_ref", None),
                    "lastSeenRun": getattr(entity, "last_seen_run_ref", None),
                },
            }
        )
        by_feedstock[cat or "unknown"] = by_feedstock.get(cat or "unknown", 0) + 1
        by_country[iso2 or "??"] = by_country.get(iso2 or "??", 0) + 1
        if len(features) >= max(1, int(limit)):
            break

    return {
        "type": "FeatureCollection",
        "features": features,
        "summary": {
            "total": len(features),
            "byFeedstock": dict(sorted(by_feedstock.items(), key=lambda kv: kv[1], reverse=True)),
            "byCountry": dict(sorted(by_country.items(), key=lambda kv: kv[1], reverse=True)),
        },
    }


__all__ = ["candidate_geojson"]
