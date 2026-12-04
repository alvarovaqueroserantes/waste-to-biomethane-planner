"""H2.A — BODYC Certified Operators enricher.

Looks up operators against the BODYC certificate database snapshot at
`data/04_external/bodyc_certified_operators_2024.csv`. BODYC capacity is
reported as `capacity_t_per_year` (annual feedstock or product throughput);
the enricher converts to monthly t/month and exposes both raw and
derived fields.

Reference: BODYC Certificate Database — https://www.bodyc-system.org/.
"""
from __future__ import annotations

import csv
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.agentic_layer.specialists.enrichers._base import PublicRegistryEnricher
from src.agentic_layer.specialists.enrichers.bodyb_enricher import (
    _haversine_km,
    _jaccard,
    _name_tokens,
)
from src.config.logger import get_logger
from src.config.settings import config

logger = get_logger("BodyCEnricher")


def _registry_path() -> Path:
    return config.Paths.BASE_DIR / "data" / "04_external" / "bodyc_certified_operators_2024.csv"


@lru_cache(maxsize=1)
def _load_registry() -> list[dict[str, Any]]:
    path = _registry_path()
    if not path.exists():
        logger.info("BODYC registry not present at %s — enricher returning None.", path)
        return []
    out: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as fp:
            for row in csv.DictReader(fp):
                try:
                    cap = float(row.get("capacity_t_per_year", "") or 0.0) or None
                    out.append({
                        "operator_slug": str(row.get("operator_slug", "")).strip(),
                        "operator_name": str(row.get("operator_name", "")).strip(),
                        "lat": float(row.get("lat", "") or "nan"),
                        "lon": float(row.get("lon", "") or "nan"),
                        "category": str(row.get("category", "")).strip().lower(),
                        "capacity_t_per_year": cap,
                        "bodyc_cert_id": str(row.get("bodyc_cert_id", "")).strip(),
                        "country": str(row.get("country", "")).strip(),
                    })
                except (TypeError, ValueError):
                    continue
    except Exception as exc:
        logger.warning("Could not parse BODYC registry %s: %s", path, exc)
        return []
    return out


class BodyCEnricher(PublicRegistryEnricher):
    category = "pome"  # primary category for the seed; BODYC covers others too
    registry_source = "BODYC Certified Operators 2024"

    HAVERSINE_THRESHOLD_KM = 0.5
    NAME_JACCARD_THRESHOLD = 0.6

    def lookup(self, candidate: dict[str, Any]) -> dict[str, Any] | None:
        rows = _load_registry()
        if not rows:
            return None
        cand_cat = (candidate.get("category") or candidate.get("optimizer_category") or "").strip().lower()
        if cand_cat:
            rows = [r for r in rows if r.get("category") == cand_cat]
            if not rows:
                return None

        lat = candidate.get("lat")
        lon = candidate.get("lon")
        try:
            c_lat, c_lon = float(lat), float(lon)
        except (TypeError, ValueError):
            c_lat = c_lon = None  # type: ignore[assignment]

        c_name_tokens = _name_tokens(candidate.get("company_name") or candidate.get("name"))

        def _build(row, *, method, **extras) -> dict[str, Any]:
            cap_y = row.get("capacity_t_per_year") or 0.0
            t_per_month = (float(cap_y) / 12.0) if cap_y else None
            return {
                "capacity_t_per_year": float(cap_y) if cap_y else None,
                "estimated_t_per_month": t_per_month,
                "registry_source": (
                    f"{self.registry_source} ({row.get('bodyc_cert_id', '')})"
                ),
                "matched_operator": row.get("operator_name", ""),
                "match_method": method,
                "bodyc_cert_id": row.get("bodyc_cert_id", ""),
                **extras,
            }

        # Pass 1 — geographic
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
            if best is not None and best_d <= self.HAVERSINE_THRESHOLD_KM and best.get("capacity_t_per_year"):
                return _build(best, method="geographic", match_distance_km=best_d)

        # Pass 2 — name Jaccard
        if c_name_tokens:
            best_score = 0.0
            best_row = None
            for row in rows:
                score = _jaccard(c_name_tokens, _name_tokens(row.get("operator_name")))
                if score > best_score:
                    best_score = score
                    best_row = row
            if best_row is not None and best_score >= self.NAME_JACCARD_THRESHOLD and best_row.get("capacity_t_per_year"):
                return _build(best_row, method="name_jaccard", match_score=best_score)
        return None


def reset_registry_cache() -> None:
    _load_registry.cache_clear()
