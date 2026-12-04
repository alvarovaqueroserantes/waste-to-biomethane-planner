"""H3.A — Sentinel-2 mill-footprint size enricher.

Estimates POME mill capacity (FFB t/hr) from the satellite-derived built
footprint area. Per the active-learning paper of Rodriguez & Wegner
(arXiv:2105.11207, MAE ± 7.3 trees/ha on country-scale Sentinel-2),
the same Sentinel-2 imagery + a thresholded NDVI/texture classifier can
isolate the mill polygon and produce a per-mill area estimate.

The mapping from footprint area (ha) to FFB throughput (t/hr) follows
the CountryA palm-oil industry rule-of-thumb (BODYB Mill Plant Design
Standard):

  ≤  2 ha  →  ≈ 15 t FFB/hr  (small)
   2–3 ha  →  ≈ 30 t FFB/hr  (medium-small)
   3–5 ha  →  ≈ 45 t FFB/hr  (medium, the most common class)
   5–7 ha  →  ≈ 60 t FFB/hr  (medium-large)
  ≥  7 ha  →  ≈ 75 t FFB/hr  (large)

This enricher is **deterministic**: it uses a footprint supplied on the
candidate, or pulls the cached Sentinel-2 scene record
(`CachedSentinel2Fetcher`) and reads the footprint area from its
`raw_payload`. When neither carries an observed area it returns **nothing**:
a mill-size proxy must come from an observed footprint. (Until 2026-09-13 it
fell back to a lat/lon-seeded 2–7 ha hash, which the POME specialist and the
DCF then counted as Tier-2.5 satellite evidence — lifting kitchens and shops
to palm-oil-mill tonnage in the Deliverable 4 sweep.) The production
inference layer (Mask R-CNN over the Sentinel band stack) drops in through
the same interface without breaking callers.

`WTB_H3_SENTINEL_SIZE_PROXY` (default off) gates the enricher so it
does not fire silently in legacy runs. When enabled, the enricher
emits Tier-2-style verdicts (`satellite_size_proxy` in the enum) and
the POME specialist's confidence floor for the tier is 0.60.
"""
from __future__ import annotations

import os
from typing import Any

from src.agentic_layer.specialists.enrichers._base import PublicRegistryEnricher
from src.config.logger import get_logger

logger = get_logger("Sentinel2SizeEnricher")


# ── Footprint → FFB throughput mapping (BODYB Mill Plant Design Standard) ────
# Default bands match the legacy hardcoded behavior; the pack-driven path
# overrides them via `Sentinel2SizeEnricher.from_country_pack(pack)`.
_DEFAULT_SIZE_BANDS: tuple[tuple[float, float, str], ...] = (
    (2.0,   15.0, "small (≤ 2 ha footprint)"),
    (3.0,   30.0, "medium-small (2–3 ha)"),
    (5.0,   45.0, "medium (3–5 ha)"),
    (7.0,   60.0, "medium-large (5–7 ha)"),
    (999.0, 75.0, "large (≥ 7 ha)"),
)


def _footprint_ha_to_ffb_t_per_hour(
    area_ha: float,
    bands: tuple[tuple[float, float, str], ...] = _DEFAULT_SIZE_BANDS,
) -> tuple[float, str]:
    """Returns (ffb_t_per_hour, mill_class_label).

    Bands are evaluated in order; the first whose `max_ha` threshold is
    not exceeded by `area_ha` wins. The final band acts as the "large"
    catch-all.
    """
    for max_ha, ffb, label in bands:
        if area_ha <= max_ha:
            return ffb, label
    # Defensive fallback (shouldn't hit if last band's max_ha is high).
    return bands[-1][1], bands[-1][2]


class Sentinel2SizeEnricher(PublicRegistryEnricher):
    category = "pome"
    registry_source = "Sentinel-2 mill-footprint inference (H3.A)"

    def __init__(
        self,
        *,
        size_bands: tuple[tuple[float, float, str], ...] | None = None,
        operating_hours_per_month: int | float = 352,
    ) -> None:
        self._size_bands = size_bands if size_bands is not None else _DEFAULT_SIZE_BANDS
        self._ops_hr_per_month = operating_hours_per_month

    @classmethod
    def from_country_pack(cls, pack: Any) -> Sentinel2SizeEnricher:
        """Build an enricher whose size bands come from the country pack.

        Reads `pack.factors_for('pome').sentinel2_size_bands` and the
        pome category's `default_operator_proxy.operating_hours_per_month`.
        Falls back to legacy hardcoded constants if the pack doesn't
        declare them (no break for non-POME-centric country packs).
        """
        size_bands = _DEFAULT_SIZE_BANDS
        ops_hrs: float = 352
        pome = pack.factors_for("pome") if "pome" in pack.categories else None
        if pome is not None:
            raw_bands = pome.sentinel2_size_bands or ()
            if raw_bands:
                parsed: list[tuple[float, float, str]] = []
                for b in raw_bands:
                    try:
                        parsed.append((
                            float(b["max_ha"]),
                            float(b["ffb_t_per_hour"]),
                            str(b.get("label", "")),
                        ))
                    except (KeyError, TypeError, ValueError):
                        continue
                if parsed:
                    size_bands = tuple(parsed)
            proxy = pome.default_operator_proxy or {}
            ops_hrs = float(proxy.get("operating_hours_per_month", 352))
        return cls(size_bands=size_bands, operating_hours_per_month=ops_hrs)

    def lookup(self, candidate: dict[str, Any]) -> dict[str, Any] | None:
        # Feature flag — must be explicitly enabled.
        if not _enabled():
            return None
        lat = candidate.get("lat")
        lon = candidate.get("lon")
        try:
            lat_f = float(lat)
            lon_f = float(lon)
        except (TypeError, ValueError):
            return None

        scene_id, captured_at, area_ha = self._resolve_footprint(lat_f, lon_f, candidate)
        if area_ha is None:
            return None

        ffb_t_per_hour, mill_class = _footprint_ha_to_ffb_t_per_hour(area_ha, self._size_bands)
        return {
            "ffb_t_per_hour": ffb_t_per_hour,
            "operating_hours_per_month": self._ops_hr_per_month,
            "registry_source": (
                f"{self.registry_source}: {area_ha:.1f} ha footprint → "
                f"{mill_class}; scene={scene_id} captured={captured_at}"
            ),
            "matched_operator": str(candidate.get("company_name") or ""),
            "match_method": "satellite_size_proxy",
            "scene_id": scene_id,
            "captured_at": captured_at,
            "footprint_ha": area_ha,
            "mill_class": mill_class,
            "tier_override": "satellite_size_proxy",  # routes to new tier
        }

    # ── Internals ─────────────────────────────────────────────────────────

    def _resolve_footprint(
        self, lat: float, lon: float, candidate: dict[str, Any]
    ) -> tuple[str, str, float | None]:
        """Returns (scene_id, captured_at_iso, area_ha_or_None)."""
        # First — check candidate dict for an externally-supplied footprint.
        ext_area = candidate.get("sentinel2_footprint_ha")
        try:
            if ext_area is not None:
                return (
                    "candidate-supplied",
                    "n/a",
                    max(0.5, min(20.0, float(ext_area))),
                )
        except (TypeError, ValueError):
            pass

        # Second — consult the cached Sentinel-2 record. We try the
        # `raw_payload.footprint_ha` field which production inference
        # writes back to the cassette.
        try:
            from src.agentic_layer.services.sentinel_fetcher import (
                CachedSentinel2Fetcher,
            )
        except ImportError:
            return ("no_fetcher", "n/a", None)

        try:
            fetcher = CachedSentinel2Fetcher()
            scene = fetcher.fetch(
                lat=lat, lon=lon,
                candidate_id=str(candidate.get("company_name") or "h3a_size_proxy"),
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("Sentinel fetch failed: %s", exc)
            scene = None

        scene_id = "no_scene"
        captured_at = "n/a"
        area_ha: float | None = None
        if scene is not None:
            scene_id = scene.image_id or "unknown"
            captured_at = scene.captured_at.isoformat() if scene.captured_at else "n/a"
            raw = scene.raw_payload or {}
            for key in ("footprint_ha", "mill_polygon_area_ha", "built_area_ha"):
                if key in raw:
                    try:
                        area_ha = float(raw[key])
                        break
                    except (TypeError, ValueError):
                        continue

        # No observed footprint → no proxy. There is deliberately no synthetic
        # fallback: a coordinate hash is not evidence and must never reach a tier.
        return scene_id, captured_at, area_ha


def _enabled() -> bool:
    """Feature flag. Off by default — opt-in per environment."""
    v = os.getenv("WTB_H3_SENTINEL_SIZE_PROXY", "false").strip().lower()
    return v in {"1", "true", "yes", "on"}


# Module-level singleton.
_singleton: Sentinel2SizeEnricher | None = None


def get_sentinel2_size_enricher() -> Sentinel2SizeEnricher:
    global _singleton
    if _singleton is None:
        _singleton = Sentinel2SizeEnricher()
    return _singleton
