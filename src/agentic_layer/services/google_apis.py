"""Google Cloud API providers (M6) — incremental, each behind its own flag.

The platform already ships Google Places (New), Place Details, and the reverse
geocoder. M6 adds the next tranche of Google Maps Platform APIs as small,
self-contained provider classes that mirror that pattern exactly: key-gated
(`GOOGLE_*_API_KEY` → `GOOGLE_PLACES_API_KEY` → `GOOGLE_MAPS_API_KEY`),
flag-gated (each OFF by default), `tls_verify()` HTTP, defensive (any error or a
disabled flag → `None`/`available()=False`), and carrying a `cost_units` figure
for the `BudgetGovernor`.

Providers + platform need they serve (see docs/operations/api-strategy.md §3):
- `GoogleAddressValidationProvider` — canonical address + verdict → KG dedup blocking key.
- `GoogleAirQualityProvider` — ambient AQI → Environmental specialist hard rule.
- `GoogleSolarProvider` — rooftop solar potential → ESG optionality in the DCF.
- `GoogleElevationProvider` — real DEM metres → gradient costing (replaces synthetic).
- `GoogleRoutesProvider` — real distance/time → portfolio multi-site routing.

All are constructed cheaply and only touch the network inside their fetch
method, so importing this module is free on the offline default path.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from src.config.logger import get_logger
from src.runtime.net import tls_verify

logger = get_logger("Google.APIs")


def _clean_env(*keys: str) -> str | None:
    for key in keys:
        value = os.getenv(key, "").strip().strip('"').strip("'")
        if value:
            return value
    return None


def _flag_enabled(name: str) -> bool:
    return os.getenv(name, "0").strip().lower() in {"1", "true", "yes", "on"}


class _GoogleApiProvider:
    """Shared key/flag/TLS plumbing for a single Google API."""

    flag_env: str = ""
    cost_units: float = 1.0
    #: extra key env vars checked before the shared Places/Maps keys.
    key_env: tuple[str, ...] = ()

    def __init__(self, *, api_key: str | None = None, timeout_seconds: float | None = None) -> None:
        self.api_key = api_key or _clean_env(
            *self.key_env, "GOOGLE_PLACES_API_KEY", "GOOGLE_MAPS_API_KEY"
        )
        self.timeout_seconds = float(
            timeout_seconds
            if timeout_seconds is not None
            else os.getenv("WTB_GOOGLE_PLACES_TIMEOUT_SECONDS", "30")
        )

    def flag_on(self) -> bool:
        return _flag_enabled(self.flag_env) if self.flag_env else True

    def available(self) -> bool:
        """True only when a key is configured AND the provider's flag is on."""
        return bool(self.api_key) and self.flag_on()

    # ── HTTP helpers (defensive; never raise) ─────────────────────────

    def _get(self, url: str, *, params: dict[str, Any]) -> dict[str, Any] | None:
        try:
            with httpx.Client(timeout=self.timeout_seconds, verify=tls_verify()) as client:
                resp = client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001 — transient → degrade to None
            logger.warning("%s GET failed: %s", type(self).__name__, exc)
            return None

    def _post(
        self, url: str, *, json_body: dict[str, Any], headers: dict[str, str] | None = None
    ) -> dict[str, Any] | None:
        try:
            with httpx.Client(timeout=self.timeout_seconds, verify=tls_verify()) as client:
                resp = client.post(url, json=json_body, headers=headers or {})
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("%s POST failed: %s", type(self).__name__, exc)
            return None


class GoogleAddressValidationProvider(_GoogleApiProvider):
    """Address Validation API → canonical address + completeness verdict.

    Feeds the KG dedup blocking key (P3b): a stable `formattedAddress` lets two
    runs that found the same site under different raw addresses merge."""

    flag_env = "WTB_GOOGLE_ADDRESS_VALIDATION_ENABLED"
    cost_units = 1.0
    key_env = ("GOOGLE_ADDRESS_VALIDATION_API_KEY",)
    endpoint = "https://addressvalidation.googleapis.com/v1:validateAddress"

    def validate(
        self, address_lines: list[str], *, region_code: str | None = None
    ) -> dict[str, Any] | None:
        if not self.available() or not address_lines:
            return None
        address: dict[str, Any] = {"addressLines": list(address_lines)}
        if region_code:
            address["regionCode"] = region_code
        body = self._post(f"{self.endpoint}?key={self.api_key}", json_body={"address": address})
        if not body:
            return None
        result = body.get("result", {}) if isinstance(body, dict) else {}
        verdict = result.get("verdict", {}) or {}
        addr = result.get("address", {}) or {}
        return {
            "formattedAddress": addr.get("formattedAddress"),
            "addressComplete": bool(verdict.get("addressComplete", False)),
            "validationGranularity": verdict.get("validationGranularity"),
        }


class GoogleAirQualityProvider(_GoogleApiProvider):
    """Air Quality API → current AQI at a coordinate (Environmental rule)."""

    flag_env = "WTB_GOOGLE_AIR_QUALITY_ENABLED"
    cost_units = 1.0
    key_env = ("GOOGLE_AIR_QUALITY_API_KEY",)
    endpoint = "https://airquality.googleapis.com/v1/currentConditions:lookup"

    def current(self, lat: float, lon: float) -> dict[str, Any] | None:
        if not self.available():
            return None
        body = self._post(
            f"{self.endpoint}?key={self.api_key}",
            json_body={"location": {"latitude": lat, "longitude": lon}},
        )
        if not body:
            return None
        indexes = body.get("indexes", []) if isinstance(body, dict) else []
        if not indexes:
            return None
        idx = indexes[0]
        return {
            "aqi": idx.get("aqi"),
            "category": idx.get("category"),
            "dominantPollutant": idx.get("dominantPollutant"),
        }


class GoogleSolarProvider(_GoogleApiProvider):
    """Solar API → rooftop solar potential (ESG optionality in the DCF)."""

    flag_env = "WTB_GOOGLE_SOLAR_ENABLED"
    cost_units = 1.0
    key_env = ("GOOGLE_SOLAR_API_KEY",)
    endpoint = "https://solar.googleapis.com/v1/buildingInsights:findClosest"

    def building_insights(self, lat: float, lon: float) -> dict[str, Any] | None:
        if not self.available():
            return None
        body = self._get(
            self.endpoint,
            params={
                "location.latitude": lat,
                "location.longitude": lon,
                "key": self.api_key or "",
            },
        )
        if not body:
            return None
        potential = body.get("solarPotential", {}) if isinstance(body, dict) else {}
        return {
            "maxArrayPanelsCount": potential.get("maxArrayPanelsCount"),
            "maxArrayAreaMeters2": potential.get("maxArrayAreaMeters2"),
            "yearlyEnergyDcKwh": (potential.get("solarPanelConfigs") or [{}])[-1].get(
                "yearlyEnergyDcKwh"
            )
            if potential.get("solarPanelConfigs")
            else None,
        }


class GoogleElevationProvider(_GoogleApiProvider):
    """Elevation API → real DEM metres (replaces synthetic gradient costing)."""

    flag_env = "WTB_GOOGLE_ELEVATION_ENABLED"
    cost_units = 1.0
    key_env = ("GOOGLE_ELEVATION_API_KEY",)
    endpoint = "https://maps.googleapis.com/maps/api/elevation/json"

    def elevation_m(self, lat: float, lon: float) -> float | None:
        if not self.available():
            return None
        body = self._get(
            self.endpoint, params={"locations": f"{lat},{lon}", "key": self.api_key or ""}
        )
        if not body or body.get("status") != "OK":
            return None
        results = body.get("results", []) or []
        if not results:
            return None
        try:
            return float(results[0].get("elevation"))
        except (TypeError, ValueError):
            return None


class GoogleRoutesProvider(_GoogleApiProvider):
    """Routes API → real distance/time between two coordinates (portfolio routing)."""

    flag_env = "WTB_GOOGLE_ROUTES_ENABLED"
    cost_units = 1.0
    key_env = ("GOOGLE_ROUTES_API_KEY",)
    endpoint = "https://routes.googleapis.com/directions/v2:computeRoutes"

    def route(
        self,
        *,
        origin: tuple[float, float],
        destination: tuple[float, float],
        travel_mode: str = "DRIVE",
    ) -> dict[str, Any] | None:
        if not self.available():
            return None
        body = self._post(
            self.endpoint,
            json_body={
                "origin": {"location": {"latLng": {"latitude": origin[0], "longitude": origin[1]}}},
                "destination": {
                    "location": {
                        "latLng": {"latitude": destination[0], "longitude": destination[1]}
                    }
                },
                "travelMode": travel_mode,
            },
            headers={
                "X-Goog-Api-Key": self.api_key or "",
                "X-Goog-FieldMask": "routes.distanceMeters,routes.duration",
                "Content-Type": "application/json",
            },
        )
        if not body:
            return None
        routes = body.get("routes", []) if isinstance(body, dict) else []
        if not routes:
            return None
        route = routes[0]
        duration = route.get("duration", "")  # e.g. "1234s"
        seconds: float | None
        try:
            seconds = float(str(duration).rstrip("s")) if duration else None
        except (TypeError, ValueError):
            seconds = None
        return {"distanceMeters": route.get("distanceMeters"), "durationSeconds": seconds}


__all__ = [
    "GoogleAddressValidationProvider",
    "GoogleAirQualityProvider",
    "GoogleSolarProvider",
    "GoogleElevationProvider",
    "GoogleRoutesProvider",
]
