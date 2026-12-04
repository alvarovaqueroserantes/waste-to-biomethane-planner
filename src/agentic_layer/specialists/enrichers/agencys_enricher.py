"""H2.A — CountryA AGENCYS Discharge Permits enricher.

The CountryA Department of Environment (AGENCYS) publishes effluent
discharge permits per facility. For POME mills, the permitted
discharge volume (m³/day) back-calculates to FFB throughput via the
empirical 0.65 t POME per t FFB factor (assuming POME density ≈ 1 t/m³).

Returns the canonical specialist-friendly `ffb_t_per_hour` so the POME
specialist can apply its own factor block deterministically.

Reference: CountryA AGENCYS effluent discharge permitting under EQA 1974.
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

logger = get_logger("AgencySEnricher")


def _registry_path() -> Path:
    return config.Paths.BASE_DIR / "data" / "04_external" / "agencys_discharge_permits_2024.csv"


@lru_cache(maxsize=1)
def _load_registry() -> list[dict[str, Any]]:
    path = _registry_path()
    if not path.exists():
        logger.info("AGENCYS registry not present at %s — enricher returning None.", path)
        return []
    out: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as fp:
            for row in csv.DictReader(fp):
                try:
                    effluent = float(row.get("effluent_m3_per_day", "") or 0.0) or None
                    out.append({
                        "permit_slug": str(row.get("permit_slug", "")).strip(),
                        "operator_name": str(row.get("operator_name", "")).strip(),
                        "lat": float(row.get("lat", "") or "nan"),
                        "lon": float(row.get("lon", "") or "nan"),
                        "category": str(row.get("category", "")).strip().lower(),
                        "effluent_m3_per_day": effluent,
                        "agencys_permit_id": str(row.get("agencys_permit_id", "")).strip(),
                        "country": str(row.get("country", "")).strip(),
                    })
                except (TypeError, ValueError):
                    continue
    except Exception as exc:
        logger.warning("Could not parse AGENCYS registry %s: %s", path, exc)
        return []
    return out


# Conversion constants (POME-specific):
# - Density POME ≈ 1.0 t/m³
# - FFB → POME yield 0.65 t POME / t FFB (BODYB 2024 §3.2)
# - Mill operating window 22 days × 16 hr = 352 hr/month (BODYB standard)
_POME_DENSITY_T_PER_M3 = 1.0
_POME_PER_FFB = 0.65
_OPS_HR_PER_MONTH = 352.0


class AgencySEnricher(PublicRegistryEnricher):
    category = "pome"
    registry_source = "CountryA AGENCYS Discharge Permits 2024"

    HAVERSINE_THRESHOLD_KM = 0.5
    NAME_JACCARD_THRESHOLD = 0.6

    def lookup(self, candidate: dict[str, Any]) -> dict[str, Any] | None:
        rows = _load_registry()
        if not rows:
            return None
        cand_cat = (candidate.get("category") or candidate.get("optimizer_category") or "").strip().lower()
        if cand_cat:
            rows = [r for r in rows if r.get("category") == cand_cat] or []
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
            effluent_m3 = row.get("effluent_m3_per_day") or 0.0
            if not effluent_m3:
                return {}
            # m³/day × density → t/day POME; ÷ 0.65 → t/day FFB; ÷ 16hr → t/hr FFB
            t_pome_day = float(effluent_m3) * _POME_DENSITY_T_PER_M3
            t_ffb_day = t_pome_day / _POME_PER_FFB
            ffb_t_per_hour = t_ffb_day / 16.0
            return {
                "ffb_t_per_hour": ffb_t_per_hour,
                "operating_hours_per_month": _OPS_HR_PER_MONTH,
                "effluent_m3_per_day": float(effluent_m3),
                "registry_source": (
                    f"{self.registry_source} ({row.get('agencys_permit_id', '')}; "
                    f"{effluent_m3:.0f} m³ POME/day ÷ 0.65 ÷ 16 hr → {ffb_t_per_hour:.0f} t FFB/hr)"
                ),
                "matched_operator": row.get("operator_name", ""),
                "match_method": method,
                "agencys_permit_id": row.get("agencys_permit_id", ""),
                **extras,
            }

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
            if best is not None and best_d <= self.HAVERSINE_THRESHOLD_KM and best.get("effluent_m3_per_day"):
                proxy = _build(best, method="geographic", match_distance_km=best_d)
                if proxy:
                    return proxy

        if c_name_tokens:
            best_score = 0.0
            best_row = None
            for row in rows:
                score = _jaccard(c_name_tokens, _name_tokens(row.get("operator_name")))
                if score > best_score:
                    best_score = score
                    best_row = row
            if best_row is not None and best_score >= self.NAME_JACCARD_THRESHOLD and best_row.get("effluent_m3_per_day"):
                proxy = _build(best_row, method="name_jaccard", match_score=best_score)
                if proxy:
                    return proxy
        return None


def reset_registry_cache() -> None:
    _load_registry.cache_clear()
