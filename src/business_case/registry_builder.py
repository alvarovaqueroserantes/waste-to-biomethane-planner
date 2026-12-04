"""Structured business registries derived from the client data lake.

This module is the contract boundary between the raw corporate data lake and the
runtime mathematical pipeline. It preserves the legacy builders expected by the
pipeline while layering agentic RAG enrichments as optional overrides, never as
hard dependencies.
"""
from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path
from typing import Any

from src.business_case.assumptions import load_business_case_assumptions
from src.business_case.infrastructure_context import load_business_case_assets
from src.business_case.sez import load_sez_feature_collection
from src.agentic_layer.env_utils import configure_env_json
from src.config.logger import get_logger
from src.config.runtime import RunContext, build_legacy_run_context
from src.config.settings import config

logger = get_logger("BusinessRegistry")

NUMBER_PATTERN = re.compile(r"-?\d+(?:[.,]\d+)?(?:[Ee][+-]?\d+)?")
CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


def _extract_numeric(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("\u20ac", "").replace("%", "")
    text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        match = NUMBER_PATTERN.search(text)
        if not match:
            return None
        try:
            return float(match.group(0).replace(",", ""))
        except ValueError:
            return None


def _normalize_slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def _safe_import_rag():
    try:
        from src.agentic_layer.rag_knowledge_base import CorporateKnowledgeBase
    except Exception as exc:  # pragma: no cover - defensive optional import
        logger.warning("Agentic RAG layer unavailable. Falling back to deterministic parsing. Error: %s", exc)
        return None
    return CorporateKnowledgeBase


def _read_csv_pairs(path: Path) -> tuple[list[list[str]], str]:
    last_error: Exception | None = None
    for encoding in CSV_ENCODINGS:
        rows: list[list[str]] = []
        try:
            with open(path, "r", encoding=encoding, newline="") as file_obj:
                reader = csv.reader(file_obj)
                for row in reader:
                    cleaned = [str(cell).strip() for cell in row]
                    if any(cleaned):
                        rows.append(cleaned)
            return rows, encoding
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except Exception as exc:
            last_error = exc
            break
    raise RuntimeError(f"Unable to parse CSV file {path} with supported encodings.") from last_error


def _resolve_host_catalog_path() -> Path:
    candidates = (
        config.Paths.CLIENT_THERMO / "0a. xxxx-01exc01rev00 XXX HoSt Biogas Calculator 5.04.csv",
        config.Paths.CLIENT_FEEDSTOCK / "0a. xxxx-01exc01rev00 XXX HoSt Biogas Calculator 5.04.csv",
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def _pricing_context_from_financials(rag_engine: Any | None = None) -> dict[str, Any]:
    financial_csv = config.Paths.CLIENT_FINANCIALS / "0b. Upgrading BC001 rev4 Businesscase CountryC_JBu_JT_Financial_inputs.csv"
    pricing = {
        "electricity_price_eur_mwh": None,
        "electricity_tariff_eur_mwh": None,
        "co2_price_eur_ton": None,
        "heat_price_eur_mwh": None,
        "heat_sales_price_eur_mwh": None,
        "gas_price_eur_mwh": None,
        "corporate_tax_rate_pct": None,
        "source_file": financial_csv.name,
        "source_encoding": None,
        "rag_assisted": False,
    }
    if financial_csv.exists():
        rows, encoding = _read_csv_pairs(financial_csv)
        pricing["source_encoding"] = encoding
        for row in rows:
            key = row[0].strip().lower() if row else ""
            value = row[1] if len(row) > 1 else ""
            if key == "electricity price" and pricing["electricity_price_eur_mwh"] is None:
                parsed = _extract_numeric(value)
                pricing["electricity_price_eur_mwh"] = parsed
                pricing["electricity_tariff_eur_mwh"] = parsed
            elif key == "co2 price" and pricing["co2_price_eur_ton"] is None:
                pricing["co2_price_eur_ton"] = _extract_numeric(value)
            elif key == "heat sales price" and pricing["heat_price_eur_mwh"] is None:
                parsed = _extract_numeric(value)
                pricing["heat_price_eur_mwh"] = parsed
                pricing["heat_sales_price_eur_mwh"] = parsed
            elif key == "tax corparation" and pricing["corporate_tax_rate_pct"] is None:
                raw_tax = _extract_numeric(value)
                pricing["corporate_tax_rate_pct"] = None if raw_tax is None else raw_tax / 100.0
            elif key == "manual gas price" and pricing["gas_price_eur_mwh"] is None:
                pricing["gas_price_eur_mwh"] = _extract_numeric(value)

    assumptions = load_business_case_assumptions()
    operating_profile = configure_env_json("WTB_SITE_OPERATING_PROFILE_JSON", default={})
    energy_assumptions = assumptions.get("energy", {})
    if pricing["electricity_price_eur_mwh"] is None:
        pricing["electricity_price_eur_mwh"] = float(energy_assumptions.get("fallback_electricity_price_eur_mwh", 175.0))
    if pricing["electricity_tariff_eur_mwh"] is None:
        pricing["electricity_tariff_eur_mwh"] = float(pricing["electricity_price_eur_mwh"])
    if pricing["co2_price_eur_ton"] in (None, "") or float(pricing["co2_price_eur_ton"] or 0.0) <= 0.0:
        pricing["co2_price_eur_ton"] = 85.0
    if pricing["heat_price_eur_mwh"] in (None, "") or float(pricing["heat_price_eur_mwh"] or 0.0) <= 0.0:
        pricing["heat_price_eur_mwh"] = float(energy_assumptions.get("fallback_heat_price_eur_mwh", 35.0))
    if pricing["heat_sales_price_eur_mwh"] in (None, "") or float(pricing["heat_sales_price_eur_mwh"] or 0.0) <= 0.0:
        pricing["heat_sales_price_eur_mwh"] = float(pricing["heat_price_eur_mwh"])
    if pricing["gas_price_eur_mwh"] is None:
        pricing["gas_price_eur_mwh"] = float(energy_assumptions.get("fallback_gas_price_eur_mwh", 5.0))
    if pricing["corporate_tax_rate_pct"] is None:
        pricing["corporate_tax_rate_pct"] = float(assumptions.get("fiscality", {}).get("base_corporate_tax_rate", 0.17))

    # Hyper-local profile defaults are only applied when not already set by a
    # SiteScout synthetic context. Keys match SyntheticBusinessContext output.
    region_a_defaults = dict(assumptions.get("energy", {}).get("region_a_defaults", {}))
    if region_a_defaults and str(operating_profile.get("commercialSupport", "degraded")) == "strong":
        if "fit_rate_myr_kwh" not in pricing:
            pricing["fit_rate_myr_kwh"] = float(region_a_defaults.get("fit_rate_myr_kwh", 0.0))
        if "land_price_myr_acre" not in pricing:
            pricing["land_price_myr_acre"] = float(region_a_defaults.get("land_price_myr_acre", 0.0))
        if "carbon_credit_price_myr_tco2" not in pricing:
            pricing["carbon_credit_price_myr_tco2"] = float(region_a_defaults.get("carbon_credit_price_myr_tco2", 0.0))
        if "eur_myr_exchange_rate" not in pricing:
            pricing["eur_myr_exchange_rate"] = float(region_a_defaults.get("eur_myr_exchange_rate", 4.70))

    profile_defaults = dict(operating_profile.get("commercialDefaults", {}))
    if profile_defaults:
        pricing["operating_profile_id"] = str(operating_profile.get("profileId", "global_default_profile"))
        pricing["knowledge_mode"] = str(operating_profile.get("knowledgeMode", "transferred_knowledge"))
        for key, value in profile_defaults.items():
            if pricing.get(key) in (None, "", 0.0):
                pricing[key] = value

    rag_enabled = getattr(rag_engine, "enabled", False)
    if rag_enabled:
        try:
            rag_electricity = rag_engine.query_parameter(
                "What is the electricity cost or tariff in EUR/MWh mentioned in the financial business case inputs for the target operating region?",
                fallback_value=float(pricing["electricity_price_eur_mwh"]),
            )
            rag_tax_pct = rag_engine.query_parameter(
                "What is the standard corporate tax rate percentage mentioned in the investment cases for the target operating region?",
                fallback_value=float(pricing["corporate_tax_rate_pct"]) * 100.0,
            )
            rag_electricity_value = float(rag_electricity)
            if 20.0 <= rag_electricity_value <= 500.0:
                pricing["electricity_price_eur_mwh"] = rag_electricity_value
                pricing["electricity_tariff_eur_mwh"] = rag_electricity_value
            else:
                logger.warning(
                    "Discarding RAG electricity tariff %.2f because it is outside the admissible range. Keeping deterministic value %.2f.",
                    rag_electricity_value,
                    float(pricing["electricity_price_eur_mwh"]),
                )

            rag_tax_pct_value = float(rag_tax_pct)
            if 10.0 <= rag_tax_pct_value <= 40.0:
                pricing["corporate_tax_rate_pct"] = rag_tax_pct_value / 100.0
            else:
                logger.warning(
                    "Discarding RAG tax extraction %.2f%% because it is outside the admissible range. Keeping deterministic value %.2f%%.",
                    rag_tax_pct_value,
                    float(pricing["corporate_tax_rate_pct"]) * 100.0,
                )
            pricing["rag_assisted"] = True
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("RAG pricing extraction failed. Continuing with deterministic values. Error: %s", exc)

    return pricing


def _ci_defaults_from_csv() -> dict[str, Any]:
    ci_csv = config.Paths.CLIENT_FINANCIALS / "0e. Fuel framework_CI-score_Calc.csv"
    defaults = {
        "source_file": ci_csv.name,
        "rows": {},
        "default_feedstock_transport_distance_km": 75.0,
        "default_lng_transport_distance_km": 200.0,
        "relative_methane_emissions_gco2e_mj": 5.05,
        "relative_feedstock_transport_gco2e_mj": 2.48,
        "relative_lng_transport_gco2e_mj": 0.33,
        "relative_electricity_gco2e_mj": 8.10,
        "relative_heating_gco2e_mj": 2.38,
        "relative_co2_capture_gco2e_mj": -40.0,
        "manure_credit_gco2e_mj": -54.0,
        "baseline_ci_score_gco2e_mj": -75.65,
    }
    if not ci_csv.exists():
        return defaults

    rows, _encoding = _read_csv_pairs(ci_csv)
    for row in rows:
        key = row[0].strip().lower() if row else ""
        value = row[1] if len(row) > 1 else ""
        numeric = _extract_numeric(value)
        if numeric is not None:
            defaults["rows"][key] = numeric

    defaults["default_feedstock_transport_distance_km"] = float(
        defaults["rows"].get("average transport distance feedstock", defaults["default_feedstock_transport_distance_km"])
    )
    defaults["default_lng_transport_distance_km"] = float(
        defaults["rows"].get("distance", defaults["default_lng_transport_distance_km"])
    )
    defaults["relative_methane_emissions_gco2e_mj"] = float(
        defaults["rows"].get("relative emmisions", defaults["relative_methane_emissions_gco2e_mj"])
    )
    defaults["relative_feedstock_transport_gco2e_mj"] = float(
        defaults["rows"].get("relative co2 emmissions transport", defaults["relative_feedstock_transport_gco2e_mj"])
    )
    defaults["relative_lng_transport_gco2e_mj"] = float(
        defaults["rows"].get("relative co2 emissions lng tranport", defaults["relative_lng_transport_gco2e_mj"])
    )
    defaults["relative_electricity_gco2e_mj"] = float(
        defaults["rows"].get("relative co2 electricity", defaults["relative_electricity_gco2e_mj"])
    )
    defaults["relative_heating_gco2e_mj"] = float(
        defaults["rows"].get("relative co2 emissions heating", defaults["relative_heating_gco2e_mj"])
    )
    defaults["relative_co2_capture_gco2e_mj"] = float(
        defaults["rows"].get("relative co2 emmissions co2 capture", defaults["relative_co2_capture_gco2e_mj"])
    )
    defaults["manure_credit_gco2e_mj"] = float(
        defaults["rows"].get("manure credits per mj", defaults["manure_credit_gco2e_mj"])
    )
    defaults["baseline_ci_score_gco2e_mj"] = float(
        defaults["rows"].get("ci score", defaults["baseline_ci_score_gco2e_mj"])
    )
    return defaults


def _sez_context() -> dict[str, Any]:
    geojson = load_sez_feature_collection()
    modes = sorted({str(feature.get("properties", {}).get("boundary_mode", "unknown")) for feature in geojson.get("features", [])})
    sources = sorted({str(feature.get("properties", {}).get("source", "unknown")) for feature in geojson.get("features", [])})
    zones = [str(feature.get("properties", {}).get("name", "unknown")) for feature in geojson.get("features", [])]
    return {
        "boundary_modes": modes,
        "sources": sources,
        "zone_names": zones,
        "feature_count": int(len(geojson.get("features", []))),
    }


def _load_synthetic_market_context() -> dict[str, Any]:
    inline_payload = configure_env_json("WTB_SYNTHETIC_MARKET_CONTEXT_JSON", default={})
    if inline_payload:
        return inline_payload
    synthetic_path = os.getenv("WTB_SYNTHETIC_MARKET_CONTEXT", "").strip()
    if not synthetic_path:
        return {}
    path = Path(synthetic_path)
    if not path.exists():
        logger.warning("Synthetic market context requested but file was not found at %s", path)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as file_obj:
            payload = json.load(file_obj)
        return payload if isinstance(payload, dict) else {}
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Synthetic market context could not be parsed. Error: %s", exc)
        return {}


class BusinessContextRegistryBuilder:
    """Build the structured business context registry used by GNN, ALNS and API layers."""

    def __init__(self, run_context: RunContext | None = None):
        self.run_context = run_context or build_legacy_run_context()
        self.output_path = self.run_context.interim_dir / "business_context_registry.json"
        rag_cls = _safe_import_rag()
        self.rag_engine = rag_cls() if rag_cls is not None else None

    def execute(self) -> dict[str, Any]:
        assumptions = load_business_case_assumptions()
        synthetic_context = _load_synthetic_market_context()
        energy_assets = []
        for asset_type, assets in load_business_case_assets(self.run_context.resolved_bbox).items():
            for asset in assets:
                energy_assets.append(
                    {
                        "name": str(asset.get("name", "")),
                        "asset_type": str(asset.get("asset_type", asset_type)),
                        "lat": float(asset.get("latitude", 0.0)),
                        "lon": float(asset.get("longitude", 0.0)),
                        "source_sheet": str(asset.get("source_sheet", "")),
                        "metadata": dict(asset.get("metadata", {})),
                    }
                )

        pricing_context = _pricing_context_from_financials(self.rag_engine)
        if synthetic_context:
            synthetic_pricing = dict(synthetic_context.get("pricing_context", {}))
            pricing_context.update({key: value for key, value in synthetic_pricing.items() if value not in (None, "")})
            pricing_context["synthetic_context_applied"] = True

        payload = {
            "assumption_model_version": str(assumptions.get("assumption_model_version", "unknown")),
            "energy_assets": energy_assets,
            "pricing_context": pricing_context,
            "sez_context": _sez_context(),
            "ci_defaults": _ci_defaults_from_csv(),
            "synthetic_market_context": synthetic_context.get("metadata", {}) if synthetic_context else {},
        }
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_path, "w", encoding="utf-8") as file_obj:
            json.dump(payload, file_obj, indent=2)
        return payload


class ThermoFeedstockRegistryBuilder:
    """Build the canonical structured thermodynamic feedstock registry from HoSt CSV tables."""

    def __init__(self, run_context: RunContext | None = None):
        self.run_context = run_context or build_legacy_run_context()
        self.input_path = _resolve_host_catalog_path()
        self.output_path = self.run_context.interim_dir / "thermo_feedstock_registry.json"
        rag_cls = _safe_import_rag()
        self.rag_engine = rag_cls() if rag_cls is not None else None

    @staticmethod
    def _parse_percent(value: str | float | int | None) -> float | None:
        numeric = _extract_numeric(value)
        if numeric is None:
            return None
        if numeric > 1.0:
            return numeric / 100.0
        return numeric

    def _parse_catalog(self) -> list[dict[str, Any]]:
        if not self.input_path.exists():
            return []

        rows: list[list[str]] | None = None
        last_error: Exception | None = None
        for encoding in CSV_ENCODINGS:
            try:
                with open(self.input_path, "r", encoding=encoding, newline="") as file_obj:
                    reader = csv.reader(file_obj)
                    rows = [row for row in reader]
                break
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
            except Exception as exc:
                last_error = exc
                break
        if rows is None:
            raise RuntimeError(
                f"Unable to parse thermodynamic catalog {self.input_path} with supported encodings."
            ) from last_error

        header_idx = None
        for idx, row in enumerate(rows):
            lowered = [str(cell).strip().lower() for cell in row]
            if "product" in lowered and any("ds %" in cell for cell in lowered):
                header_idx = idx
                break
        if header_idx is None:
            return []

        header = [str(cell).strip() for cell in rows[header_idx]]
        index_by_name = {name: idx for idx, name in enumerate(header)}

        def _cell(row: list[str], key: str) -> str:
            idx = index_by_name.get(key)
            if idx is None or idx >= len(row):
                return ""
            return str(row[idx]).strip()

        catalog: list[dict[str, Any]] = []
        current_family = "uncategorized"
        for row in rows[header_idx + 1 :]:
            first_cells = [str(cell).strip() for cell in row[:3]]
            if not any(first_cells):
                continue
            product_name = _cell(row, "Product")
            if not product_name:
                continue
            if all(_cell(row, key) == "" for key in ("DS %", "OS van DS", "N (kg/ton)", "m_ CH4  /kg OS")):
                current_family = product_name
                continue

            dry_matter_pct = self._parse_percent(_cell(row, "DS %"))
            organic_solids_pct = self._parse_percent(_cell(row, "OS van DS"))
            n_kg_ton = _extract_numeric(_cell(row, "N (kg/ton)"))
            methane_yield = _extract_numeric(_cell(row, "m_ CH4  /kg OS"))
            biogas_potential = _extract_numeric(_cell(row, "Biogas potentieel (kg/ton)"))

            if dry_matter_pct is None or organic_solids_pct is None or n_kg_ton is None or methane_yield is None:
                continue

            catalog.append(
                {
                    "feedstock_name": product_name,
                    "feedstock_slug": _normalize_slug(product_name),
                    "family": current_family,
                    "dry_matter_pct": float(dry_matter_pct),
                    "organic_solids_pct": float(organic_solids_pct),
                    "n_kg_ton": float(n_kg_ton),
                    "methane_yield_nm3_kg_os": float(methane_yield),
                    "biogas_potential": None if biogas_potential is None else float(biogas_potential),
                    "source_confidence": 0.9,
                    "source_file": self.input_path.name,
                }
            )
        return catalog

    def _build_lab_observations(self) -> list[dict[str, Any]]:
        if not getattr(self.rag_engine, "enabled", False):
            return []
        observations: list[dict[str, Any]] = []
        thermo_assumptions = dict(load_business_case_assumptions().get("thermo", {}))
        sanity_bounds = dict(thermo_assumptions.get("sanity_bounds", {}))

        def _clamp(feedstock_id: str, metric_key: str, value: float) -> float:
            bounds = dict(sanity_bounds.get(feedstock_id, {}))
            lower = bounds.get(f"{metric_key}_min")
            upper = bounds.get(f"{metric_key}_max")
            clamped = float(value)
            if lower is not None:
                clamped = max(float(lower), clamped)
            if upper is not None:
                clamped = min(float(upper), clamped)
            return clamped

        try:
            pome_dm_pct = self.rag_engine.query_parameter(
                "What is the exact Dry Matter percentage for the carbon-rich wet organic residue feedstock according to the available laboratory and configurator documents?",
                fallback_value=8.0,
            )
            pome_bmp = self.rag_engine.query_parameter(
                "What is the methane yield or biochemical methane potential for the carbon-rich wet organic residue feedstock according to the available technical documents?",
                fallback_value=0.37,
            )
            observations.append(
                {
                    "feedstock_slug": "primair_slib",
                    "dry_matter_pct": _clamp("pome", "dry_matter_pct", float(pome_dm_pct) / 100.0 if pome_dm_pct > 1.0 else float(pome_dm_pct)),
                    "methane_yield_nm3_kg_os": _clamp("pome", "methane_yield_nm3_kg_os", float(pome_bmp)),
                    "source_confidence": 0.65,
                    "source_mode": "rag_extracted",
                }
            )
            poultry_dm_pct = self.rag_engine.query_parameter(
                "What is the exact Dry Matter percentage for poultry manure according to the Chemlab or manure laboratory reports?",
                fallback_value=40.0,
            )
            poultry_bmp = self.rag_engine.query_parameter(
                "What is the biochemical methane potential or methane yield for poultry manure in the thermodynamic laboratory reports?",
                fallback_value=0.085,
            )
            observations.append(
                {
                    "feedstock_slug": "vleeskuikenmest",
                    "dry_matter_pct": _clamp(
                        "poultry",
                        "dry_matter_pct",
                        float(poultry_dm_pct) / 100.0 if poultry_dm_pct > 1.0 else float(poultry_dm_pct),
                    ),
                    "methane_yield_nm3_kg_os": _clamp("poultry", "methane_yield_nm3_kg_os", float(poultry_bmp)),
                    "source_confidence": 0.7,
                    "source_mode": "rag_extracted",
                }
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("RAG thermodynamic extraction failed. Continuing without lab observations. Error: %s", exc)
        return observations

    def execute(self) -> dict[str, Any]:
        assumptions = load_business_case_assumptions()
        catalog = self._parse_catalog()
        by_slug = {entry["feedstock_slug"]: entry for entry in catalog}
        family_map = dict(assumptions.get("thermo", {}).get("client_feedstock_family_map", {}))
        client_mapping = {}
        for client_key, target_name in family_map.items():
            slug = _normalize_slug(str(target_name))
            matched = by_slug.get(slug)
            client_mapping[str(client_key)] = {
                "mapped_feedstock_name": matched["feedstock_name"] if matched else str(target_name),
                "mapped_feedstock_slug": slug,
                "source_confidence": 0.55 if str(client_key) == "pome" else 0.75,
            }

        payload = {
            "assumption_model_version": str(assumptions.get("assumption_model_version", "unknown")),
            "canonical_catalog": catalog,
            "client_feedstock_mapping": client_mapping,
            "lab_observations": self._build_lab_observations(),
        }
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.output_path, "w", encoding="utf-8") as file_obj:
            json.dump(payload, file_obj, indent=2)
        return payload


class BusinessRegistryBuilder:
    """Compatibility wrapper for newer call sites expecting a unified builder."""

    def __init__(self, run_context: RunContext | None = None):
        self.run_context = run_context or build_legacy_run_context()
        self.business_context_builder = BusinessContextRegistryBuilder(self.run_context)
        self.thermo_feedstock_builder = ThermoFeedstockRegistryBuilder(self.run_context)

    def execute(self) -> dict[str, Any]:
        return {
            "business_context_registry": self.business_context_builder.execute(),
            "thermo_feedstock_registry": self.thermo_feedstock_builder.execute(),
        }


if __name__ == "__main__":
    builder = BusinessRegistryBuilder()
    builder.execute()
