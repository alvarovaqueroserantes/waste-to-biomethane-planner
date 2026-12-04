"""Client ground-truth waste-source inventory ingestion.

The stakeholder supplied the inventory as a Markdown summary plus a Leaflet
HTML map that embeds the source arrays.  This module turns that client artifact
into a stable JSON contract that the POI registry, single-site PoC, tests, and
frontend can all consume.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.config.settings import config, read_json_file


PACKAGED_INVENTORY_PATH = Path(__file__).resolve().parent / "assets" / "feedstock_sources_inventory.json"
DEFAULT_INVENTORY_PATH = config.Paths.CLIENT_FEEDSTOCK / "feedstock_sources_inventory.json"
HTML_ARRAY_NAMES = ("umlMills", "chickenFarms", "foodWaste", "otherWaste")


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _fingerprint(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _slug(text: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower())
    return re.sub(r"_+", "_", normalized).strip("_") or "source"


def extract_javascript_array(html: str, array_name: str) -> list[dict[str, Any]]:
    """Extract a JSON-like JavaScript array from the stakeholder HTML map."""

    match = re.search(rf"var\s+{re.escape(array_name)}\s*=\s*(\[.*?\]);", html, flags=re.S)
    if not match:
        raise ValueError(f"Could not find JavaScript array {array_name!r} in map HTML.")
    return json.loads(match.group(1))


def parse_map_inventory(html_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Parse all source arrays embedded in ``map-waste-sources.html``."""

    html = html_path.read_text(encoding="utf-8", errors="replace")
    return {name: extract_javascript_array(html, name) for name in HTML_ARRAY_NAMES}


def _normalise_mill(record: dict[str, Any], idx: int) -> dict[str, Any]:
    uml_id = str(record.get("uml_id") or f"mill_{idx + 1:03d}")
    return {
        "source_id": f"uml:{uml_id}",
        "category": "pome",
        "name": str(record.get("name", f"Palm Oil Mill {idx + 1}")).strip(),
        "group": str(record.get("group", "")).strip(),
        "parent": str(record.get("parent", "")).strip(),
        "bodya": str(record.get("bodya", "")).strip(),
        "lat": float(record.get("lat", 0.0) or 0.0),
        "lon": float(record.get("lng", 0.0) or 0.0),
        "province": str(record.get("province", "")).strip(),
        "district": str(record.get("district", "")).strip(),
        "country": str(record.get("country", "")).strip(),
        "distance_from_hub_km": float(record.get("dist_km", 0.0) or 0.0),
        "uml_id": uml_id,
        "volume_tpd": float(record.get("volume_tpd", 0.0) or 0.0),
        "feedstock": str(record.get("feedstock", "POME")).strip() or "POME",
        "ch4_tpd": float(record.get("ch4_tpd", 0.0) or 0.0),
        "eur_biomethane_per_day": float(record.get("eur_biomethane", 0.0) or 0.0),
        "eur_gate_current_per_day": float(record.get("eur_gate_current", 0.0) or 0.0),
        "eur_total_current_per_day": float(record.get("eur_total_current", 0.0) or 0.0),
        "is_countryc": bool(record.get("is_countryc", False)),
    }


def _normalise_poultry(record: dict[str, Any], idx: int) -> dict[str, Any]:
    name = str(record.get("name", f"Poultry Source {idx + 1}")).strip()
    details = dict(record.get("details", {}) or {})
    return {
        "source_id": f"poultry:{_slug(name)}:{idx + 1:02d}",
        "category": "poultry",
        "name": name,
        "lat": float(record.get("lat", 0.0) or 0.0),
        "lon": float(record.get("lng", 0.0) or 0.0),
        "volume_tpd": float(record.get("volume_tpd", 0.0) or 0.0),
        "feedstock": str(record.get("feedstock", "Poultry manure")).strip() or "Poultry manure",
        "details": details,
        "location": str(details.get("Location", "")).strip(),
        "bird_count": str(details.get("Bird count", "")).strip(),
        "ch4_tpd": float(record.get("ch4_tpd", 0.0) or 0.0),
        "eur_biomethane_per_day": float(record.get("eur_biomethane", 0.0) or 0.0),
        "eur_gate_current_per_day": float(record.get("eur_gate_current", 0.0) or 0.0),
        "eur_total_current_per_day": float(record.get("eur_total_current", 0.0) or 0.0),
        "is_countryc": bool(record.get("is_countryc", False)),
        "is_example_poultry": "example_poultry" in name.lower(),
    }


def _normalise_other(record: dict[str, Any], idx: int, category: str) -> dict[str, Any]:
    name = str(record.get("name", f"{category} {idx + 1}")).strip()
    return {
        "source_id": f"{_slug(category)}:{_slug(name)}:{idx + 1:02d}",
        "category": category,
        "name": name,
        "lat": float(record.get("lat", 0.0) or 0.0),
        "lon": float(record.get("lng", 0.0) or 0.0),
        "volume_tpd": float(record.get("volume_tpd", 0.0) or 0.0),
        "feedstock": str(record.get("feedstock", "")).strip(),
        "details": dict(record.get("details", {}) or {}),
        "ch4_tpd": float(record.get("ch4_tpd", 0.0) or 0.0),
        "eur_biomethane_per_day": float(record.get("eur_biomethane", 0.0) or 0.0),
        "eur_total_current_per_day": float(record.get("eur_total_current", 0.0) or 0.0),
        "is_countryc": bool(record.get("is_countryc", False)),
    }


def build_canonical_inventory(
    *,
    html_path: Path,
    markdown_path: Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build the stable inventory JSON payload from the stakeholder files."""

    parsed = parse_map_inventory(html_path)
    mills = [_normalise_mill(record, idx) for idx, record in enumerate(parsed["umlMills"])]
    poultry = [_normalise_poultry(record, idx) for idx, record in enumerate(parsed["chickenFarms"])]
    food_waste = [
        _normalise_other(record, idx, str(record.get("cat", "food_waste")))
        for idx, record in enumerate(parsed["foodWaste"])
    ]
    other_waste = [
        _normalise_other(record, idx, str(record.get("cat", "other_waste")))
        for idx, record in enumerate(parsed["otherWaste"])
    ]

    return {
        "schema_version": "feedstock_inventory.v1",
        "generated_at": generated_at or _utc_now_iso(),
        "metadata": {
            "project": "Biogas plant (anaerobic digestion), example project",
            "phase": "early-stage",
            "inventory_date": "April 2026",
            "scope": "Organic waste sources within 200 km of Region A Example Town",
            "html_source": str(html_path),
            "html_sha256": _fingerprint(html_path),
            "markdown_source": str(markdown_path) if markdown_path else None,
            "markdown_sha256": _fingerprint(markdown_path) if markdown_path else None,
            "stakeholder_mandates": [
                "Focus is the feedstock and relevant parameter analysis.",
                "The business case needs to be prepared for the selected palm oil mill.",
                "Keep all language as simple as possible, try to explain models in simple language.",
            ],
        },
        "summary": {
            "total_sources_mapped": len(mills) + len(poultry) + len(food_waste) + len(other_waste),
            "palm_oil_mills": len(mills),
            "poultry_sources": len(poultry),
            "food_waste_sources": len(food_waste),
            "other_waste_sources": len(other_waste),
            "poultry_tpd_mapped": round(sum(float(item["volume_tpd"]) for item in poultry), 3),
        },
        "palm_oil_mills": mills,
        "poultry_sources": poultry,
        "food_waste_sources": food_waste,
        "other_waste_sources": other_waste,
    }


def write_canonical_inventory(
    *,
    html_path: Path,
    markdown_path: Path | None,
    output_path: Path = DEFAULT_INVENTORY_PATH,
) -> dict[str, Any]:
    payload = build_canonical_inventory(html_path=html_path, markdown_path=markdown_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def resolve_feedstock_inventory_path(path: Path = DEFAULT_INVENTORY_PATH) -> Path:
    if path.exists():
        return path
    if PACKAGED_INVENTORY_PATH.exists():
        return PACKAGED_INVENTORY_PATH
    return path


def load_feedstock_inventory(path: Path = DEFAULT_INVENTORY_PATH) -> dict[str, Any]:
    resolved_path = resolve_feedstock_inventory_path(path)
    payload = read_json_file(resolved_path, default={})
    if not payload:
        raise FileNotFoundError(f"Client inventory JSON not found at {resolved_path}.")
    if "carbon_rich_sources" not in payload and "palm_oil_mills" in payload:
        payload = {**payload, "carbon_rich_sources": list(payload.get("palm_oil_mills", []))}
    return payload
