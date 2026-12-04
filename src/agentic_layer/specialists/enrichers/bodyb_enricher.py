"""BODYB Licensed Mills enricher.

Looks up CountryA palm-oil mills against `data/04_external/bodyb_licensed_mills_2024.csv`.
Matches by (a) Haversine ≤ 0.5 km, (b) name-token Jaccard ≥ 0.6 when
coordinates aren't decisive.

CSV schema (header row required):
    mill_slug,operator_name,lat,lon,ffb_t_per_hour,state,license_id

Returns size-proxy keys consumed by `PomeSpecialist`:
    {"ffb_t_per_hour": float, "registry_source": str, "matched_operator": str}

S1 refactor: the shared haversine + name-Jaccard helpers were lifted
into `enrichers/_matching.py`. The legacy aliases below preserve the
import surface that the other 4 enrichers depend on.
"""
from __future__ import annotations

import csv
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.agentic_layer.specialists.enrichers._base import PublicRegistryEnricher
from src.agentic_layer.specialists.enrichers._matching import (
    _haversine_km,
    _jaccard,
    _name_tokens,
)
from src.config.logger import get_logger
from src.config.settings import config

logger = get_logger("BodyBEnricher")


def _registry_path() -> Path:
    return config.Paths.BASE_DIR / "data" / "04_external" / "bodyb_licensed_mills_2024.csv"


@lru_cache(maxsize=1)
def _load_registry() -> list[dict[str, Any]]:
    path = _registry_path()
    if not path.exists():
        logger.info("BODYB registry not present at %s — enricher returning None.", path)
        return []
    out: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as fp:
            for row in csv.DictReader(fp):
                try:
                    out.append({
                        "mill_slug": str(row.get("mill_slug", "")).strip(),
                        "operator_name": str(row.get("operator_name", "")).strip(),
                        "lat": float(row.get("lat", "") or "nan"),
                        "lon": float(row.get("lon", "") or "nan"),
                        "ffb_t_per_hour": float(row.get("ffb_t_per_hour", "") or 0.0) or None,
                        "state": str(row.get("state", "")).strip(),
                        "license_id": str(row.get("license_id", "")).strip(),
                    })
                except (TypeError, ValueError):
                    continue
    except Exception as exc:
        logger.warning("Could not parse BODYB registry %s: %s", path, exc)
        return []
    return out


class BodyBEnricher(PublicRegistryEnricher):
    category = "pome"
    registry_source = "BODYB Licensed Mills 2024"

    HAVERSINE_THRESHOLD_KM = 0.5
    NAME_JACCARD_THRESHOLD = 0.6

    def lookup(self, candidate: dict[str, Any]) -> dict[str, Any] | None:
        rows = _load_registry()
        if not rows:
            return None
        lat = candidate.get("lat")
        lon = candidate.get("lon")
        try:
            c_lat, c_lon = float(lat), float(lon)
        except (TypeError, ValueError):
            c_lat = c_lon = None  # type: ignore[assignment]

        c_name_tokens = _name_tokens(candidate.get("company_name") or candidate.get("name"))

        # Pass 1 — geographic match within threshold
        if c_lat is not None and c_lon is not None:
            best = None
            best_d = float("inf")
            for row in rows:
                if math.isnan(row["lat"]) or math.isnan(row["lon"]):
                    continue
                d_km = _haversine_km(c_lat, c_lon, row["lat"], row["lon"])
                if d_km < best_d:
                    best_d = d_km
                    best = row
            if best is not None and best_d <= self.HAVERSINE_THRESHOLD_KM and best.get("ffb_t_per_hour"):
                return {
                    "ffb_t_per_hour": float(best["ffb_t_per_hour"]),
                    "operating_hours_per_month": 352,
                    "registry_source": f"{self.registry_source} (lat/lon match within {best_d:.2f} km)",
                    "matched_operator": best.get("operator_name", ""),
                    "match_method": "geographic",
                    "match_distance_km": best_d,
                }

        # Pass 2 — name-token Jaccard match
        if c_name_tokens:
            best_score = 0.0
            best_row = None
            for row in rows:
                score = _jaccard(c_name_tokens, _name_tokens(row.get("operator_name")))
                if score > best_score:
                    best_score = score
                    best_row = row
            if best_row is not None and best_score >= self.NAME_JACCARD_THRESHOLD and best_row.get("ffb_t_per_hour"):
                return {
                    "ffb_t_per_hour": float(best_row["ffb_t_per_hour"]),
                    "operating_hours_per_month": 352,
                    "registry_source": f"{self.registry_source} (name match, Jaccard={best_score:.2f})",
                    "matched_operator": best_row.get("operator_name", ""),
                    "match_method": "name_jaccard",
                    "match_score": best_score,
                }
        return None


def reset_registry_cache() -> None:
    _load_registry.cache_clear()
