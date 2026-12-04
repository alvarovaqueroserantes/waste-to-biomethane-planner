"""Phase 17.13-A — seed the persistent KG with the Client inventory.

The Client inventory at
`src/spatial_metric/assets/feedstock_sources_inventory.json` ships 202
known waste-source facilities (palm-oil mills, poultry farms, food-waste
sources, and other industrial sources) across Region A + CountryC. Each
row has coordinates, a known `volume_tpd`, and feedstock category — far
more high-confidence data than what we get from a BrightData discovery
sweep.

Without seeding, future SiteScout runs in CountryA create separate KG
entities for the same physical facility (one from BrightData discovery,
one from inventory-grounded candidates). Pre-warming the KG with the
inventory gives the Phase-15 EntityResolver a strong spatial+name index
so subsequent runs merge new candidates onto these existing entities
instead of duplicating them.

This module is idempotent: re-running the seed on a non-empty KG only
adds entities that don't already exist. Set
`WTB_KG_INVENTORY_SEED_ENABLED=false` to disable.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from src.agentic_layer.schemas.knowledge_graph import (
    KGEntity,
    coerce_country_iso2,
    derive_entity_id,
)

logger = logging.getLogger(__name__)


# Inventory-category → feedstock-category mapping. The inventory uses
# section names ("palm_oil_mills", "poultry_sources", …) and we map them
# to the SiteScout `feedstock_category` taxonomy.
_INVENTORY_SECTION_TO_FEEDSTOCK: dict[str, str] = {
    "palm_oil_mills": "pome",
    "poultry_sources": "poultry",
    "food_waste_sources": "food_waste",
    "other_waste_sources": "other_waste",
}

# Default industry-code by section. NACE Rev. 2.
_SECTION_TO_INDUSTRY_CODE: dict[str, str] = {
    "palm_oil_mills": "10.41",   # Manufacture of oils and fats
    "poultry_sources": "01.47",  # Raising of poultry
    "food_waste_sources": "10.89",  # Other food products n.e.c.
    "other_waste_sources": "38.21",  # Treatment of non-hazardous waste
}

_SECTION_TO_INDUSTRY_LABEL: dict[str, str] = {
    "palm_oil_mills": "Palm oil mill",
    "poultry_sources": "Poultry farming",
    "food_waste_sources": "Food-waste source",
    "other_waste_sources": "Industrial waste source",
}


def _inventory_row_to_entity(
    row: dict[str, Any], section: str, *, seed_run_ref: str
) -> KGEntity | None:
    """Convert one inventory row into a KGEntity, or None if the row is
    too sparse to be useful (missing name, missing coords, etc.)."""
    name = str(row.get("name") or "").strip()
    if not name:
        return None
    try:
        lat = float(row.get("lat")) if row.get("lat") is not None else None
        lon = float(row.get("lon")) if row.get("lon") is not None else None
    except (TypeError, ValueError):
        lat, lon = None, None
    # Reject rows with no coordinates — they're useless as KG seeds because
    # the spatial-similarity resolver can't bind future candidates to them.
    if lat is None or lon is None:
        return None
    country = coerce_country_iso2(str(row.get("country") or ""))
    try:
        volume_tpd = float(row.get("volume_tpd")) if row.get("volume_tpd") not in (None, "") else None
    except (TypeError, ValueError):
        volume_tpd = None
    address = str(
        row.get("location")
        or row.get("address")
        or " ".join(filter(None, [str(row.get("district") or ""), str(row.get("province") or "")]))
    ).strip() or None
    feedstock_category = _INVENTORY_SECTION_TO_FEEDSTOCK.get(section, "other_waste")
    industry_code = _SECTION_TO_INDUSTRY_CODE.get(section)
    industry_label = _SECTION_TO_INDUSTRY_LABEL.get(section)
    source_id = str(row.get("source_id") or "").strip() or None

    entity_id = derive_entity_id(country_iso2=country, canonical_name=name)
    return KGEntity(
        entity_id=entity_id,
        canonical_name=name,
        entity_type="company",
        country_iso2=country,
        feedstock_category=feedstock_category,
        first_seen_run_ref=seed_run_ref,
        last_seen_run_ref=seed_run_ref,
        industry_code=industry_code,
        industry_label=industry_label,
        latitude=lat,
        longitude=lon,
        address_line=address,
        locality=str(row.get("district") or "").strip() or None,
        region=str(row.get("province") or "").strip() or None,
        volume_tpd_known=volume_tpd,
        source_ids=[source_id] if source_id else [],
    )


def seed_kg_from_inventory(
    kg_store: Any,
    *,
    inventory_path: Path | None = None,
    seed_run_ref: str = "feedstock_inventory_seed",
    overwrite: bool = False,
) -> dict[str, int]:
    """Read the Client inventory and upsert its facilities into the KG.

    Returns a counts dict — useful for telemetry / tests.

    Idempotent: a row whose entity_id already exists is upserted (the
    merge logic preserves richer existing metadata when present); a row
    we've never seen is created. Re-running the seed does NOT duplicate.

    Set `overwrite=True` (tests only) to force the seed run-ref onto
    existing entities. In production we never want that.
    """
    counts = {"sections": 0, "rows_read": 0, "skipped_no_coords": 0,
              "skipped_no_name": 0, "upserted": 0, "errors": 0}

    if os.getenv("WTB_KG_INVENTORY_SEED_ENABLED", "true").strip().lower() not in {"1", "true", "yes", "on"}:
        logger.info("KG inventory seed disabled by env (WTB_KG_INVENTORY_SEED_ENABLED).")
        return counts

    # Resolve inventory path. Default lives next to the spatial_metric module.
    if inventory_path is None:
        from src.spatial_metric.feedstock_inventory import (
            DEFAULT_INVENTORY_PATH,
            resolve_feedstock_inventory_path,
        )
        try:
            inventory_path = resolve_feedstock_inventory_path(DEFAULT_INVENTORY_PATH)
        except Exception as exc:  # noqa: BLE001
            logger.warning("KG inventory seed: cannot resolve inventory path (%s).", exc)
            return counts

    if not inventory_path or not Path(inventory_path).exists():
        logger.info("KG inventory seed: inventory file not found at %s.", inventory_path)
        return counts

    import json as _json
    try:
        inv = _json.loads(Path(inventory_path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("KG inventory seed: failed to load %s (%s).", inventory_path, exc)
        return counts

    for section, value in inv.items():
        if not isinstance(value, list):
            continue
        if section not in _INVENTORY_SECTION_TO_FEEDSTOCK:
            continue
        counts["sections"] += 1
        for row in value:
            counts["rows_read"] += 1
            if not isinstance(row, dict):
                counts["errors"] += 1
                continue
            try:
                entity = _inventory_row_to_entity(row, section, seed_run_ref=seed_run_ref)
            except Exception as exc:  # noqa: BLE001 — defensive
                counts["errors"] += 1
                logger.debug("KG inventory seed: row %r failed (%s).", row.get("source_id"), exc)
                continue
            if entity is None:
                if not str(row.get("name") or "").strip():
                    counts["skipped_no_name"] += 1
                else:
                    counts["skipped_no_coords"] += 1
                continue
            try:
                kg_store.upsert_entity(entity, run_ref=seed_run_ref)
                counts["upserted"] += 1
            except Exception as exc:  # noqa: BLE001
                counts["errors"] += 1
                logger.debug("KG inventory seed: upsert failed for %r (%s).", entity.canonical_name, exc)

    logger.info(
        "KG inventory seed complete | upserted=%d sections=%d rows=%d "
        "skipped_no_coords=%d skipped_no_name=%d errors=%d",
        counts["upserted"], counts["sections"], counts["rows_read"],
        counts["skipped_no_coords"], counts["skipped_no_name"], counts["errors"],
    )
    return counts
