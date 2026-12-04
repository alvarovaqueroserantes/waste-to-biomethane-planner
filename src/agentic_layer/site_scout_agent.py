"""
Hidden Site Scout Agent (Autonomous Deal Sourcing).
Author: Lead AI Solutions Architect
Description:
Autonomous LLM-based agent equipped with web search and extraction tools.
Scours international markets for Gate Fees, corporate tax rates, and subsidies.
Supports hyper-local district/state-level targeting for Ground Truth parameters.
Synthesizes the findings into a valid synthetic business_context_registry.json
to enable zero-shot pipeline execution in new trans-national regions.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

from pydantic import BaseModel, Field, field_validator
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from src.agentic_layer.claude_provider import (
    build_claude_chat_model,
    build_reasoning_model,
    cached_system_message,
    has_llm_provider_keys,
    read_provider_status,
    require_llm_api_key,
    resolve_claude_api_key,
)
from src.agentic_layer.env_utils import (
    configure_env_bool,
    configure_env_float,
    configure_env_int,
)
from src.agentic_layer.feedstock_heuristics import (
    infer_location_context,
    normalize_feedstock_plan,
    queries_from_feedstock_plan,
    target_for_query,
)
from src.agentic_layer.maps_provider import BraveSearchProvider, BrightDataDatasetProvider, BrightDataMapsProvider, GooglePlacesProvider, OverpassMapsProvider
from src.agentic_layer.schemas.location_identity import LocationIdentity, completeness_gate_passes
from src.agentic_layer.schemas.provenance import compute_provenance_strength
from src.agentic_layer.services.dedup import cluster_and_keep_winners
from src.agentic_layer.services.location_identity_builder import build_location_identity_from_listing
from src.agentic_layer.services.priority_score import compute_priority_score, haversine_km
from src.agentic_layer.services.query_expander import QueryExpander
from src.agentic_layer.services import sitescout_helpers
from src.agentic_layer.services.maps_provider_router import MapsProviderRouter
from src.agentic_layer.services.sweep_tier_controller import (
    DEFAULT_EPSILON_MARGINAL,
    DEFAULT_K_PER_CATEGORY,
    DEFAULT_TIER_SCHEDULE_KM,
    SweepTierController,
    resolve_tier_schedule,
)
from src.config.logger import get_logger
from src.config.settings import build_anchor_bbox, config
from src.spatial_metric.feedstock_inventory import DEFAULT_INVENTORY_PATH, load_feedstock_inventory, resolve_feedstock_inventory_path

# Phase 1 (G-01 / G-24) — registry schema version emitted with every staged
# registry artifact. Bumps must add a row to
# docs/architecture/registry-schema-changelog.md §15 (Registry Changelog).
# Phase 2 → 2.0.1: adds `rag_status` block + per-query `rag_citations`.
# Phase 3 → 2.0.2: adds `provenance_bundle`, `priority_score`/`priority_components`,
#                  `dedup_cluster_id` / `dedup_confidence` / `duplicate_of`.
# Phase 4 → 2.0.3: adds `sweep_tiers` block + `sweep_final_stop_reason` from the
#                  progressive radius sweep controller (G-08).
# Phase 6 → 2.1.0: adds `qualification_warning` per candidate +
#                  `sitescout_health` block at the registry root (G-10 / G-14).
# Phase 7 → 2.1.1: adds `kg_links` per candidate + `kg_hints` on
#                  `discovery_plan` from the persistent supply-chain KG
#                  (G-11 / G-12). Persistent KG store lives at
#                  `cache/kg_store/v1.json`; FAISS RAG cache stays as the
#                  vector-store backend (pgvector-ready Protocol shipped).
# Phase 9 → 2.1.2: adds `streaming_artifact` pointer + `streaming` block
#                  on the canonical payload. Live NDJSON sidecar at
#                  `04_agentic/maps_candidate_registry.ndjson` lets the
#                  Decision Room render candidates as they arrive (G-15).
#                  Cognitive Circuit Breaker still gates ALNS on the
#                  canonical JSON's terminal `status: "completed"`.
SITESCOUT_REGISTRY_SCHEMA_VERSION = "3.0.0"


def _provider_to_evidence_source(provider_name: str) -> str:
    """Map an internal provider name to a Phase-3 EvidenceItem source token.

    Module-level so the assembly loop can call it without a `self` reference
    and unit tests can exercise it directly.
    """
    cleaned = (provider_name or "").strip().lower()
    if cleaned in {"google_places", "places"}:
        return "google_places"
    if cleaned in {"brightdata_dataset", "bright_data_dataset", "dataset"}:
        return "brightdata_dataset"
    if cleaned in {
        "brightdata",
        "bright_data",
        "brightdata_google_maps",
        "bright_data_google_maps",
        "brightdata_serp",
    }:
        return "brightdata_google_maps"
    if cleaned in {"overpass", "overpass_osm", "overpass_testing"}:
        return "overpass_osm"
    if cleaned in {"brave", "brave_search"}:
        return "brave_search"
    if cleaned in {"ddgs", "duckduckgo"}:
        return "ddgs"
    if cleaned in {"client_inventory", "inventory"}:
        return "client_inventory"
    if cleaned in {"rag", "graphrag"}:
        return cleaned
    return "client_inventory"

load_dotenv()
logger = get_logger("SiteScoutAgent")


class SyntheticBusinessContext(BaseModel):
    country: str = Field(description="Target country for the analysis.")
    district: str = Field(default="", description="District or state targeted within the country. Empty string if country-level only.")
    electricity_tariff_eur_mwh: float = Field(description="Average electricity price in EUR per MWh. Convert currencies if necessary.")
    corporate_tax_rate_pct: float = Field(description="Standard corporate tax rate percentage (e.g., 0.20 for 20%).")
    poultry_gate_fee_eur_ton: float = Field(description="Estimated gate fee received for processing poultry/chicken waste in EUR/ton. Use 0.0 if not found.")
    pome_gate_fee_eur_ton: float = Field(description="Estimated gate fee received for processing carbon-rich liquid organic residues in EUR/ton. Use 0.0 if not found.")
    subsidies_available: bool = Field(description="True if there are biogas or renewable energy subsidies available.")
    # S1 — Country-pack refactor (2026-05-26):
    # These fields were named `_myr_*` when the platform was CountryA-only.
    # Pydantic `alias`/`validation_alias` preserves wire-compatibility so
    # the existing LLM JSON outputs still parse, while the canonical name
    # becomes `_local_*` (the actual currency code is in the country pack).
    fit_rate_local_kwh: float = Field(
        default=0.0,
        validation_alias="fit_rate_myr_kwh",
        serialization_alias="fit_rate_myr_kwh",
        description="Feed-in Tariff rate for biogas in LOCAL CURRENCY per kWh (see country_pack.currency.iso). 0.0 if not applicable or not found.",
    )
    land_price_local_acre: float = Field(
        default=0.0,
        validation_alias="land_price_myr_acre",
        serialization_alias="land_price_myr_acre",
        description="Estimated industrial land price in LOCAL CURRENCY per acre at the target location. 0.0 if not found.",
    )
    carbon_credit_price_local_tco2: float = Field(
        default=0.0,
        validation_alias="carbon_credit_price_myr_tco2",
        serialization_alias="carbon_credit_price_myr_tco2",
        description="Voluntary or compliance carbon credit price in LOCAL CURRENCY per tCO2e. 0.0 if not found.",
    )
    eur_local_exchange_rate: float = Field(
        default=4.70,
        validation_alias="eur_myr_exchange_rate",
        serialization_alias="eur_myr_exchange_rate",
        description="EUR to LOCAL CURRENCY exchange rate. Default 4.70 (CountryA Ringgit baseline).",
    )
    market_insights: str = Field(description="Executive summary of the market opportunity, identifying hidden gems or risks.")


_DEFAULT_DISCOVERY_PLAN = normalize_feedstock_plan(None)
_SPATIAL_DISCOVERY_QUERIES = tuple(queries_from_feedstock_plan(_DEFAULT_DISCOVERY_PLAN)[:4])
_MAPS_SWEEP_QUERIES = tuple(queries_from_feedstock_plan(_DEFAULT_DISCOVERY_PLAN))
_DEFAULT_SUBREGIONS = ("",)


def _inventory_covers_anchor(lat: float, lon: float, inventory: dict[str, Any]) -> bool:
    """Return True if the anchor point falls within the inventory's declared coverage bbox.

    If no coverage_region is declared in the inventory, conservatively returns True
    (existing behaviour) so that haversine filtering still applies downstream.
    """
    coverage = inventory.get("coverage_region")
    if not isinstance(coverage, dict):
        return True
    bbox = coverage.get("bbox")
    if not isinstance(bbox, dict):
        return True
    try:
        return (
            float(bbox["south"]) <= lat <= float(bbox["north"])
            and float(bbox["west"]) <= lon <= float(bbox["east"])
        )
    except (KeyError, TypeError, ValueError):
        return True


def _h1_enrichment_enabled() -> bool:
    """H1 — Master switch for CRAG/FLARE/LongRAG evidence enrichment.

    Default True. Disable with `WTB_H1_EVIDENCE_ENRICHMENT=false` to fall
    back to the pre-H1 behavior (single-shot Brave snippet, no PDF read).
    """
    return configure_env_bool("WTB_H1_EVIDENCE_ENRICHMENT", True)


_CATEGORY_TO_COLLECTION = {
    "pome": "carbon_rich_sources",
    "poultry": "poultry_sources",
    "food_waste": "food_waste_sources",
    "other_waste": "other_waste_sources",
}


class QualifiedDiscoveryCandidate(BaseModel):
    company_name: str
    category: str
    # Phase 17.4 — tonnage is now nullable. Per user direction "nothing
    # hardcoded; the AI extracts a citable value or returns no info."
    # When extraction fails, `estimated_waste_tons_monthly` is None and
    # `tonnage_source = "no_info_extracted"` so downstream consumers can
    # filter for verified tonnage when they need it.
    estimated_waste_tons_monthly: float | None = None
    tonnage_source: str = "no_info_extracted"
    tonnage_citation: str | None = None
    # G3 — Specialist-agent audit trail. Populated when the post-LLM
    # specialist hook overrode the LLM's tonnage decision. None when the
    # LLM verdict was kept (e.g. for inventory_volume_tpd or strong
    # web_evidence_cited paths).
    specialist_audit: dict[str, Any] | None = None
    waste_relevance_score: float
    treatability: str
    handling_difficulty: str
    contact_priority: str
    confidence_score: float
    reasoning: str
    # H2.C — Self-RAG IsSup reflection: the LLM's self-grade of how well
    # the cited evidence supports the emitted tonnage. Allowed values:
    #   - "strong"   : LLM saw a specific number in the evidence; citation_url
    #                  points to it. Keeps tier=web_evidence_cited.
    #   - "weak"     : LLM inferred from a proxy or partial cue; demote to
    #                  scaled_estimate (downstream rule).
    #   - "uncited"  : LLM had no evidence at all; demote to
    #                  no_info_extracted (downstream rule).
    # Default "strong" so existing LLM calls without the new field stay
    # consistent with the pre-H2.C behaviour.
    tonnage_support: str = "strong"

    @field_validator("waste_relevance_score", "confidence_score", mode="before")
    @classmethod
    def _clamp_unit_scores(cls, value: Any) -> float:
        """Phase 17.9-D — coerce scores into [0.0, 1.0].

        Run 20260511T162007Z exposed candidates with `waste_relevance_score
        = 8.0` because the LLM emitted a 1-10 scale instead of 0-1. That
        value blew straight through `compute_priority_score` and clamped
        38 of 75 candidates at the upper bound, killing differentiation.
        This validator detects out-of-range outputs and rescales:
          • value in [0, 1]          → keep
          • value in (1, 10]         → divide by 10 (1-10 → 0.1-1.0)
          • value in (10, 100]       → divide by 100 (percent scale)
          • value < 0 or > 100       → clamp to 0 or 1
          • non-numeric              → 0.0 (defensive)
        """
        try:
            v = float(value)
        except (TypeError, ValueError):
            return 0.0
        if 0.0 <= v <= 1.0:
            return v
        if 1.0 < v <= 10.0:
            return round(v / 10.0, 4)
        if 10.0 < v <= 100.0:
            return round(v / 100.0, 4)
        if v < 0.0:
            return 0.0
        return 1.0


class BatchQualificationResult(BaseModel):
    """Wrapper for batch LLM scoring — holds exactly N QualifiedDiscoveryCandidate objects."""
    results: list[QualifiedDiscoveryCandidate]


class CognitiveProviderError(RuntimeError):
    """Raised when all LLM providers are unavailable due to auth/quota failures.

    Signals the orchestrator to abort ALNS/Monte Carlo rather than run on
    deterministic-fallback data that would produce meaningless financial projections.
    """


class GeneratedDiscoveryTarget(BaseModel):
    target_id: str
    thermo_role: str
    optimizer_category: str
    reference_feedstock: str
    search_terms: list[str]
    maps_queries: list[str]
    rationale: str
    low_confidence_reasons: list[str] = Field(
        default_factory=list,
        description="Explicit reasons explaining any uncertainty about query effectiveness or feedstock density in this target's category."
    )


class GeneratedDiscoveryPlan(BaseModel):
    locality_label: str = ""
    strategy_summary: str
    targets: list[GeneratedDiscoveryTarget]
    analytical_thinking: str = Field(
        description="Step-by-step industrial sourcing logic analyzing regional potential, prior heuristics, and geographic context before formulating queries."
    )


class TriageResult(BaseModel):
    valid_names: list[str] = Field(
        description="Strict list of company/facility names classified as MANUFACTURING (active production/processing capacity that generates organic waste suitable for Anaerobic Digestion)."
    )
    borderline_names: list[str] = Field(
        default_factory=list,
        description="Names where the facility TYPE is ambiguous (e.g., 'Fazenda São João' — could be a farm or a resort). These will be included conservatively in the pipeline for downstream web qualification to resolve. Do NOT include clear non-manufacturing entities here."
    )


class SiteScoutAgent:
    def __init__(self):
        logger.info("Initializing Hidden Site Scout Agent...")
        self.llm = None
        self.brightdata_dataset_provider = BrightDataDatasetProvider()
        # Phase 17.10-C — BrightData Places enrichment provider (post-trim).
        from src.agentic_layer.maps_provider import BrightDataPlacesEnrichmentProvider
        self.brightdata_enrichment_provider = BrightDataPlacesEnrichmentProvider()
        # P3 — Google Place Details enricher (reviews → Tier-1 evidence).
        # OFF by default (WTB_GOOGLE_PLACE_DETAILS_ENABLED); availability()
        # gates all work, so no Place Details quota is spent implicitly.
        from src.agentic_layer.maps_provider import GooglePlaceDetailsProvider
        self.google_place_details_provider = GooglePlaceDetailsProvider()
        self.brightdata_maps_provider = BrightDataMapsProvider()
        self.google_places_provider = GooglePlacesProvider()
        self.maps_provider_strategy = self._normalize_maps_provider_strategy(os.getenv("WTB_SITESCOUT_MAPS_PROVIDER", "auto"))
        self.overpass_provider = OverpassMapsProvider()
        # Phase-5b (D-011): MapsProviderRouter owns the provider cascade/health
        # logic; construct it here (before _select_maps_provider) so the agent's
        # thin provider wrappers can delegate. It reads agent state lazily.
        self.provider_router = MapsProviderRouter(agent=self)
        self.maps_provider = self._select_maps_provider()
        self.web_search_provider = BraveSearchProvider()
        self.search_tool = None

        self.output_dir = config.Paths.BASE_DIR / "data" / "04_external" / "synthetic_contexts"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.triage_llm = None  # lazy Haiku instance, separate from self.llm
        # Phase 17.1: dedicated Haiku-class LLM for batch qualification.
        # Same pattern as triage_llm: separate ChatAnthropic instance so
        # qualification doesn't burn Sonnet tokens (and doesn't fall back
        # to the same OpenAI model that hit TPM-200k limits in run
        # 20260511T133008Z). Built lazily by `_ensure_qualify_llm()`.
        self.qualify_llm = None
        # Phase 17.10-G: dedicated GraphRAG triplet LLM. Templated output,
        # nano-tier on OpenAI is fine. Built lazily by `_ensure_graphrag_llm()`.
        self.graphrag_llm = None
        self.llm_score_limit = max(0, int(configure_env_int("WTB_SITESCOUT_LLM_SCORE_LIMIT", 9999)))
        self.allow_llm_scoring = configure_env_bool("WTB_SITESCOUT_ALLOW_LLM_SCORING", True)
        self.safety_ceiling = max(1, int(configure_env_int("WTB_SITESCOUT_MAX_CANDIDATES", 500)))
        self.max_candidates = self.safety_ceiling  # backward-compat alias
        self.qualify_workers = max(1, int(configure_env_int("WTB_SITESCOUT_QUALIFY_WORKERS", 8)))
        # Phase 17.1: when Claude is unavailable and we fall back to OpenAI,
        # drop concurrency so the org-wide TPM-200k ceiling isn't tripped.
        self.qualify_workers_fallback = max(
            1, int(configure_env_int("WTB_SITESCOUT_QUALIFY_WORKERS_FALLBACK", 3))
        )
        # Sweet-spot envelope: Phase-14 verification top_n is env-gated
        # (default 20, sweet-spot 30, full-power 40). Both the optical
        # `FacilityVerifier` and the SAR Sentinel-1 verifier read this
        # same dial via the call sites in `_generate_maps_registry_for_anchor`.
        self.verification_top_n = max(
            0, int(configure_env_int("WTB_SITESCOUT_VERIFY_TOP_N", 20))
        )

        # Phase 5 (G-09 / TD-006) — typed service facades. Phase 5 ships them
        # as facades; Phase-N+ moves implementation behind these boundaries
        # without breaking call sites that already use the canonical surface.
        from src.agentic_layer.services.candidate_qualifier import CandidateQualifier
        from src.agentic_layer.services.discovery_plan_service import DiscoveryPlanService
        from src.agentic_layer.services.graphrag_extractor import GraphRAGExtractor
        from src.agentic_layer.services.health_emitter import HealthEmitter
        from src.agentic_layer.services.registry_builder import RegistryBuilder
        from src.agentic_layer.services.web_evidence_collector import WebEvidenceCollector

        # provider_router already constructed above (before _select_maps_provider).
        self.discovery_plan_service = DiscoveryPlanService(agent=self)
        self.web_evidence_collector = WebEvidenceCollector(agent=self)
        self.candidate_qualifier = CandidateQualifier(agent=self)
        self.graphrag_extractor = GraphRAGExtractor(agent=self)
        self.registry_builder = RegistryBuilder(agent=self)
        # Phase 6 (G-14) — health surface emitter. Stateless; called when the
        # agent assembles the registry payload.
        self.health_emitter = HealthEmitter()
        # Phase 14 (G-21) — facility verifier. Defaults to offline-default
        # adapters; production runs inject real Sentinel-2 fetchers and a
        # VLM detector behind the same Protocols. Tests construct their
        # own `FacilityVerifier(...)` and inject via `self.facility_verifier`.
        from src.agentic_layer.services.facility_verifier import FacilityVerifier

        self.facility_verifier = FacilityVerifier()

        # Polyglot Sourcing — native-language query translation for the
        # web search providers. LLM injected lazily so we don't pay the
        # auth check at agent construction time.
        from src.agentic_layer.services.polyglot_sourcing import PolyglotSourcing

        self.polyglot_sourcing = PolyglotSourcing()

        # SAR Sentinel-1 verifier — runs after the optical verifier so
        # cloud-blocked candidates in tropical geographies still get a
        # second confirmation signal. Anonymous public STAC, no creds.
        from src.agentic_layer.services.sar_verifier import SARSentinel1Verifier

        self.sar_verifier = SARSentinel1Verifier()

        # BrightData Dataset tier-batch cache. Populated once per tier
        # before the per-query loop runs (one /scrape call covers all
        # keywords for that tier). The per-query cascade reads from
        # here in O(1) instead of paying ~60-90s of trigger+poll+fetch
        # per keyword. Cleared at the start of every sweep.
        self._brightdata_tier_cache: dict[tuple[float, str], list[dict[str, Any]]] = {}

    @staticmethod
    def _normalize_maps_provider_strategy(value: str) -> str:
        normalized = str(value or "auto").strip().lower()
        if normalized in {"google", "google_places", "places"}:
            return "google_places"
        if normalized in {"brightdata_dataset", "bright_data_dataset", "dataset"}:
            return "brightdata_dataset"
        if normalized in {"brightdata", "bright_data", "brightdata_google_maps", "bright_data_google_maps"}:
            return "brightdata_google_maps"
        return "auto"

    def _select_maps_provider(self) -> Any:
        return self._candidate_maps_provider_chain()[0]

    def _candidate_maps_provider_chain(self, *, testing_mode: bool = False) -> list[Any]:
        return self.provider_router.candidate_chain(testing_mode=testing_mode)

    def _provider_health_snapshot(self) -> list[dict[str, Any]]:
        return self.provider_router.health_records()

    def _search_selected_maps_provider(
        self,
        *,
        anchor_lat: float,
        anchor_lon: float,
        radius_km: float,
        query: str,
        subregion: str,
        discovery_plan: dict[str, Any] | None = None,
        country_code: str | None = None,
        limit: int = 20,
        testing_mode: bool = False,
    ) -> dict[str, Any]:
        provider_attempts = []
        # BrightData's discover_new schema rejects the trigger with HTTP 400
        # "country: Required field" when `country` is empty (run-20260511T114439Z
        # regression). Derive ISO-2 from the discovery plan whenever the caller
        # did not pass one explicitly so the per-query fallback path stays alive.
        if not country_code and isinstance(discovery_plan, dict):
            loc_ctx = discovery_plan.get("location_context") or {}
            country_code = (loc_ctx.get("country_code") or "").strip().upper() or None
        if testing_mode or os.getenv("WTB_TESTING_MODE") == "1":
            bbox = build_anchor_bbox((anchor_lat, anchor_lon), radius_km=radius_km)
            provider_result = self.overpass_provider.search_osm(bbox=bbox, query=query, limit=limit)
            provider_attempts.append({**self.overpass_provider.availability().to_dict(), "strategy": "overpass_testing"})
            return {
                **provider_result,
                "strategy": "overpass_testing",
                "provider_attempts": provider_attempts,
                "normalized_candidates": [
                    {
                        "source_id": c["source_id"],
                        "name": c["name"],
                        "category": self._query_category_from_text(query),
                        "feedstock": "Generic Organic Waste",
                        "lat": c["lat"],
                        "lon": c["lon"],
                        "provider": "overpass_osm",
                        "matched_queries": [query],
                    }
                for c in provider_result.get("candidates", [])
            ]
                }
        last_result: dict[str, Any] = {}
        # Phase 12 (G-20) — derive an inferred geography for cost-router priors.
        # The agent doesn't always have an explicit ISO-2 here, so we fall back
        # on the subregion as a stable geography axis. The router normalizes.
        cost_geo = subregion or ""
        for provider in self._candidate_maps_provider_chain():
            availability = provider.availability().to_dict()
            provider_attempts.append({**availability, "strategy": getattr(provider, "provider_name", "unknown")})
            provider_name_str = getattr(provider, "provider_name", "")
            # Phase 12 (G-20) — when the run-level budget is exhausted, skip
            # every paid provider and only call the documented inventory
            # fallback (overpass_osm). cost_units == 0 providers stay in.
            try:
                if (
                    self.provider_router.cost_router.is_budget_exhausted()
                    and self.provider_router.cost_router.cost_units_for(provider_name_str) > 0
                ):
                    last_result = {
                        **availability,
                        "strategy": provider_name_str or self.maps_provider_strategy,
                        "query": query,
                        "subregion": subregion,
                        "candidates": [],
                        "normalized_candidates": [],
                        "provider_attempts": list(provider_attempts),
                        "status": "budget_exhausted",
                        "message": "SiteScout run budget exhausted — skipping paid providers.",
                    }
                    continue
            except Exception:
                # Cost router must never poison a sweep; fall through to the
                # legacy chain on any unexpected error.
                pass
            if availability.get("status") != "ready" and provider_name_str != self.overpass_provider.provider_name:
                last_result = {
                    **availability,
                    "strategy": provider_name_str or self.maps_provider_strategy,
                    "query": query,
                    "subregion": subregion,
                    "candidates": [],
                    "normalized_candidates": [],
                    "provider_attempts": list(provider_attempts),
                }
                continue

            if getattr(provider, "provider_name", "") == self.google_places_provider.provider_name:
                bbox = build_anchor_bbox((anchor_lat, anchor_lon), radius_km=radius_km)
                provider_result = self.google_places_provider.search_text(
                    query=f"{query} {subregion}".strip(),
                    bbox=bbox,
                    max_result_count=limit,
                )
                normalized_candidates = [
                    candidate
                    for candidate in (
                        self._normalize_google_place_candidate(place, query, discovery_plan=discovery_plan)
                        for place in provider_result.get("candidates", [])
                    )
                    if candidate is not None
                ]
            elif getattr(provider, "provider_name", "") == self.brightdata_dataset_provider.provider_name:
                # 🚀 Tier-batch cache check — if `_per_tier` prefetched the
                # whole tier's worth of keywords in one BrightData /scrape
                # call, the records are already keyed by (radius, keyword).
                # Reading the cache is O(1) and avoids re-triggering the
                # snapshot for every individual query.
                cache_key = (float(radius_km), str(query).strip().lower())
                cached_records = self._brightdata_tier_cache.get(cache_key)
                if cached_records is not None:
                    provider_result = {
                        "provider": self.brightdata_dataset_provider.provider_name,
                        "configured": True,
                        "status": "ok" if cached_records else "empty",
                        "query": query,
                        "subregion": subregion,
                        "candidates": cached_records,
                    }
                else:
                    provider_result = self.brightdata_dataset_provider.search_places(
                        anchor_lat=anchor_lat,
                        anchor_lon=anchor_lon,
                        radius_km=radius_km,
                        query=query,
                        subregion=subregion,
                        country_code=country_code,
                        limit=limit,
                    )
                normalized_candidates = [
                    self._provider_candidate_to_listing(
                        raw_candidate=raw_candidate,
                        query=str(provider_result.get("query", query)),
                        subregion=str(provider_result.get("subregion", subregion)),
                        discovery_plan=discovery_plan,
                    )
                    for raw_candidate in provider_result.get("candidates", [])
                    if isinstance(raw_candidate, dict)
                ]
            elif getattr(provider, "provider_name", "") == self.brightdata_maps_provider.provider_name:
                provider_result = self.brightdata_maps_provider.search_places(
                    anchor_lat=anchor_lat,
                    anchor_lon=anchor_lon,
                    radius_km=radius_km,
                    query=query,
                    subregion=subregion,
                    limit=limit,
                )
                normalized_candidates = [
                    self._provider_candidate_to_listing(
                        raw_candidate=raw_candidate,
                        query=str(provider_result.get("query", query)),
                        subregion=str(provider_result.get("subregion", subregion)),
                        discovery_plan=discovery_plan,
                    )
                    for raw_candidate in provider_result.get("candidates", [])
                    if isinstance(raw_candidate, dict)
                ]
            else:
                bbox = build_anchor_bbox((anchor_lat, anchor_lon), radius_km=radius_km)
                provider_result = self.overpass_provider.search_osm(bbox=bbox, query=query, limit=limit)
                normalized_candidates = [
                    {
                        "source_id": c["source_id"],
                        "name": c["name"],
                        "category": self._query_category_from_text(query),
                        "feedstock": "Generic Organic Waste",
                        "lat": c["lat"],
                        "lon": c["lon"],
                        "provider": "overpass_osm",
                        "matched_queries": [query],
                    }
                    for c in provider_result.get("candidates", [])
                ]

            result = {
                **provider_result,
                "strategy": getattr(provider, "provider_name", self.maps_provider_strategy),
                "subregion": subregion,
                "radius_km": float(radius_km),
                "normalized_candidates": normalized_candidates,
                "provider_attempts": list(provider_attempts),
            }
            # Phase 12 (G-20) — charge the cost ledger and update the success
            # prior for this (provider, query_pattern, geography) triple.
            try:
                self.provider_router.cost_router.record_query(
                    provider=provider_name_str,
                    query=query,
                    geography=cost_geo,
                    success=bool(normalized_candidates),
                    results_count=len(normalized_candidates),
                )
            except Exception:
                pass
            if normalized_candidates:
                return result
            last_result = result

        if last_result:
            return last_result
        return {
            "provider": self.overpass_provider.provider_name,
            "configured": True,
            "status": "empty",
            "message": "No discovery provider produced candidates.",
            "query": query,
            "subregion": subregion,
            "candidates": [],
            "normalized_candidates": [],
            "provider_attempts": provider_attempts,
            "strategy": self.maps_provider_strategy,
        }

    def _ensure_llm(self):
        """Return the main Sonnet-class reasoning LLM.

        TD-006 — build logic delegates to ``SiteScoutLLMClientFactory``;
        caching remains on the agent so the existing
        ``agent.llm = None`` test pattern still works.
        """
        if self.llm is None:
            from src.agentic_layer.services.sitescout_llm_clients import (
                SiteScoutLLMClientFactory,
            )

            self.llm = SiteScoutLLMClientFactory.build_reasoning_llm()
        return self.llm

    def _ensure_triage_llm(self):
        """Return a Haiku-class LLM with Claude→OpenAI ladder for batch triage.

        TD-006 — uses ``SiteScoutLLMClientFactory.build_triage_or_fallback``
        which encapsulates the Haiku → gpt-4.1-nano envelope. On
        factory failure the agent falls back to ``_ensure_llm`` exactly
        as before. Env-var overrides for the model names are honored by
        the factory (WTB_SITESCOUT_TRIAGE_MODEL /
        WTB_SITESCOUT_TRIAGE_FALLBACK_MODEL).
        """
        if self.triage_llm is not None:
            return self.triage_llm
        from src.agentic_layer.services.sitescout_llm_clients import (
            SiteScoutLLMClientFactory,
        )

        self.triage_llm = SiteScoutLLMClientFactory.build_triage_or_fallback(
            fallback=self._ensure_llm,
            # Threads the module-level `build_claude_chat_model` symbol so
            # existing patches (`patch.setattr("...site_scout_agent.build_claude_chat_model", ...)`)
            # continue to work after the TD-006 extraction.
            builder=build_claude_chat_model,
        )
        return self.triage_llm

    def _ensure_graphrag_llm(self):
        """GraphRAG triplet extraction LLM — Haiku → gpt-4.1-nano.

        TD-006 — delegates to ``SiteScoutLLMClientFactory``. Falls back
        to the qualify LLM (which itself falls back to the reasoning
        LLM) when factory construction fails, matching the original
        ladder.
        """
        if getattr(self, "graphrag_llm", None) is not None:
            return self.graphrag_llm
        from src.agentic_layer.services.sitescout_llm_clients import (
            SiteScoutLLMClientFactory,
        )

        self.graphrag_llm = SiteScoutLLMClientFactory.build_graphrag_or_fallback(
            fallback=self._ensure_qualify_llm,
            builder=build_claude_chat_model,
        )
        return self.graphrag_llm

    def _ensure_qualify_llm(self):
        """Return a Haiku-class LLM for batch qualification + GraphRAG triplet extraction.

        TD-006 — delegates to ``SiteScoutLLMClientFactory.build_qualify_or_fallback``.
        Timeout/fallback envelope is owned by the factory; the agent
        keeps the caching attribute so existing tests that do
        ``agent.qualify_llm = None`` continue to work.
        """
        if self.qualify_llm is not None:
            return self.qualify_llm
        from src.agentic_layer.services.sitescout_llm_clients import (
            SiteScoutLLMClientFactory,
        )

        self.qualify_llm = SiteScoutLLMClientFactory.build_qualify_or_fallback(
            fallback=self._ensure_llm,
            builder=build_claude_chat_model,
        )
        return self.qualify_llm

    def _resolve_coordinate_discovery_plan(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_km: float,
        discovery_plan: dict[str, Any] | None,
        regional_profile: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        seed_plan = normalize_feedstock_plan(
            discovery_plan,
            anchor_site={"lat": float(latitude), "lon": float(longitude)},
            radius_km=float(radius_km),
        )
        if not configure_env_bool("WTB_SITESCOUT_ALLOW_LLM_QUERY_GENERATION", True):
            return seed_plan
        if str(seed_plan.get("source", "")).strip().lower() not in {"", "deterministic_fallback"}:
            return seed_plan
        if not has_llm_provider_keys():
            seed_plan.setdefault("warnings", []).append("LLM query generation skipped because no cloud or local provider is configured.")
            return seed_plan

        try:
            # P9.B-fix · G1 — Use a dedicated Scout LLM with 16 384 output
            # tokens. The default reasoning-LLM ceiling of 4 096 truncated
            # the structured plan in run 20260602T115015Z and Pydantic
            # parsing failed, masking the failure behind the silent
            # fallback below. Scout LLM is built per-call so the higher
            # max_tokens does not bleed into other roles.
            from src.agentic_layer.services.sitescout_llm_clients import get_scout_llm
            llm = get_scout_llm() or self._ensure_llm()
            # P7 — Manifest-driven active categories. The Scout LLM emits
            # ONE target per active category instead of the legacy 2-slot
            # (carbon_rich → pome, nitrogen_rich → poultry) layout. The
            # active list comes from `manifest.discovery.per_category_quotas`
            # (via env-var plumbing) intersected with the corpus YAML.
            from src.agentic_layer.feedstock_heuristics import (
                _categories_to_emit,
                _known_categories,
            )
            active_categories = list(_categories_to_emit())
            if not active_categories:
                # Defensive: corpus + manifest both empty → fall back to
                # legacy 2-target plan so the run still completes.
                active_categories = ["pome", "poultry"]
            corpus_categories = sorted(_known_categories())
            # RAG injection of Wiki heuristics from overnight swarm logs
            from src.runtime.swarm.consolidation_daemon import LLMWikiStore
            wiki_store = LLMWikiStore()
            wiki_blocks = []
            
            # 1. Global heuristics
            heuristics_content = wiki_store.get_section("root", "heuristics")
            if heuristics_content:
                wiki_blocks.append(f"### GLOBAL SYSTEM HEURISTICS:\n{heuristics_content}")
            
            # 2. Regional profile
            loc_ctx = infer_location_context(
                anchor_site={"lat": float(latitude), "lon": float(longitude)}
            )
            country = str(loc_ctx.get("country", ""))
            if country:
                country_heuristics = wiki_store.get_section("regions", country)
                if country_heuristics:
                    wiki_blocks.append(f"### SWARM LEARNINGS FOR REGION ({country.upper()}):\n{country_heuristics}")
            
            # 3. Feedstock Guidelines
            for cat in active_categories:
                feedstock_content = wiki_store.get_section("feedstocks", cat)
                if feedstock_content:
                    wiki_blocks.append(f"### FEEDSTOCK GUIDE ({cat.upper()}):\n{feedstock_content}")
            
            wiki_heuristics_str = "\n\n".join(wiki_blocks) if wiki_blocks else "No prior swarm learnings/heuristics found."

            # The prompt template and .format_messages() both use {active_block} and {corpus_block};
            # c5d5346 dropped the two assignments, so every LLM-scout plan raised NameError and fell
            # back to the seed plan (re-os-itelligence carries the same fix).
            active_block = "\n".join(f"  • {cat}" for cat in active_categories)
            corpus_block = "\n".join(f"  • {cat}" for cat in corpus_categories)

            prompt = ChatPromptTemplate.from_messages(
                [
                    (
                        "system",
                        "You are the Lead Biogeochemical Sourcing Architect and Scout for a waste-to-biomethane sourcing platform.\n"
                        "Your objective: analyze the geographical anchor point and produce a discovery plan containing **one target per active category** "
                        "specifically optimized for sourcing Anaerobic Digestion (AD) feedstocks. Each target's queries must be STRICTLY restricted to that category.\n\n"

                        "═══════════════════════════════════════════════════════════════\n"
                        "  ROLE & CRITICAL AD CONTEXT\n"
                        "═══════════════════════════════════════════════════════════════\n"
                        "You look for organic-rich wastes suited for biogas production. You must evaluate targets through a biogeochemical lens:\n"
                        " - Carbon-rich feedstocks (high BMP: 300-600 Nm³/t VS): palm oil mill effluent, food waste, starches, fats/oils/greases (FOG).\n"
                        " - Nitrogen-rich feedstocks (low C:N: 3-8, high ammonia risk): poultry manure, abattoir wastes, slaughterhouses.\n"
                        "Your queries must target actual producing facilities, NOT head offices, retail, or unrelated commercial spaces.\n\n"

                        "═══════════════════════════════════════════════════════════════\n"
                        "  CATEGORY EXCLUSIVITY — the only rule that matters\n"
                        "═══════════════════════════════════════════════════════════════\n"
                        "Every target has an `optimizer_category`. The `maps_queries` array MUST contain queries that ONLY surface "
                        "businesses of that exact category. A query that could plausibly belong to a different category goes on the "
                        "OTHER target, never on this one. NEVER dump multiple types of business onto a single target.\n\n"

                        "═══════════════════════════════════════════════════════════════\n"
                        "  PER-CATEGORY QUERY LEXICON (strictly choose from this list)\n"
                        "═══════════════════════════════════════════════════════════════\n"
                        "Pick queries STRICTLY from the lexicon for each category. You may add 1-2 native-language synonyms per category but never cross category lines.\n\n"
                        "▸ `pome` target — palm oil mill effluent ONLY:\n"
                        "    palm oil mill, palm oil refinery, palm kernel mill, kilang sawit, FFB processing plant, oil palm processing plant, kilang minyak sawit, palm oil mill effluent treatment\n"
                        "    DO NOT include: rubber, rice, food, noodle, snack, dairy, brewery, slaughterhouse — those go on agro_industrial.\n\n"
                        "▸ `poultry` target — poultry / chicken / egg operations ONLY:\n"
                        "    poultry farm, chicken farm, egg farm, broiler farm, layer farm, reban ayam, hatchery, kalkun farm\n"
                        "    DO NOT include: pig, cattle, dairy, slaughterhouse, fish — those go on agro_industrial.\n\n"
                        "▸ `food_waste` target — F&B kitchen / institutional kitchen waste ONLY:\n"
                        "    food court, central kitchen, school canteen, hospital kitchen, catering company, food waste collector, kitchen waste recycler, cafeteria network, military mess hall\n"
                        "    DO NOT include: restaurant or hotel basins (those are horeca_basin), food MANUFACTURING (that is agro_industrial), municipal MSW (that is municipal_organic).\n\n"
                        "▸ `municipal_organic` target — district-scale MSW organic fraction ONLY:\n"
                        "    materials recovery facility, MRF, transfer station, municipal solid waste organic, AgencyH facility, landfill diversion organic, district concession waste\n"
                        "    DO NOT include: single-venue F&B (horeca_basin / food_waste).\n\n"
                        "▸ `agro_industrial` target — industrial wet-processing residues ONLY:\n"
                        "    slaughterhouse, abattoir, rumah sembelih, meat processing plant, dairy processing plant, brewery, distillery, starch factory, cassava starch, tapioca starch, rice mill, sugar mill, fish processing plant, tofu factory, kilang tauhu, rubber processing plant, latex processing plant, food manufacturing plant, snack manufacturer, beverage plant\n"
                        "    DO NOT include: palm oil (pome), poultry farms (poultry), restaurants / food courts (horeca_basin / food_waste).\n\n"
                        "▸ `horeca_basin` target — hospitality + restaurant + hotel clusters ONLY:\n"
                        "    hawker centre, mall food court, hotel cluster, restaurant district, cafe district, tourist food street, food street market, F&B basin, hospitality district\n"
                        "    DO NOT include: single central kitchens (food_waste), municipal MSW (municipal_organic).\n\n"

                        "═══════════════════════════════════════════════════════════════\n"
                        "  PRIOR SWARM HISTORICAL HEURISTICS (RAG)\n"
                        "═══════════════════════════════════════════════════════════════\n"
                        "{wiki_heuristics}\n\n"

                        "═══════════════════════════════════════════════════════════════\n"
                        "  WORKED EXAMPLES OF THE CATEGORY EXCLUSIVITY RULE\n"
                        "═══════════════════════════════════════════════════════════════\n"
                        "  ❌ WRONG (Mixed targets):\n"
                        "     pome target with maps_queries=[\"palm oil mill\", \"rubber processing\", \"rice mill\", \"noodle factory\"]\n"
                        "     → WRONG. Rubber/rice/noodle belong strictly under `agro_industrial`.\n\n"
                        "  ✅ CORRECT (Exclusion/Pure, CountryA example):\n"
                        "     pome target with maps_queries=[\"palm oil mill\", \"kilang sawit\", \"FFB processing plant\", \"palm oil refinery\"]\n\n"
                        "  ✅ CORRECT (Exclusion/Pure, US/Europe example):\n"
                        "     agro_industrial target with maps_queries=[\"slaughterhouse\", \"abattoir\", \"dairy processing plant\", \"brewery\", \"distillery\", \"sugar mill\", \"starch factory\", \"meat processing plant\"]\n\n"

                        "═══════════════════════════════════════════════════════════════\n"
                        "  ACTIVE OPTIMIZER CATEGORIES — emit ONE target per category\n"
                        "═══════════════════════════════════════════════════════════════\n"
                        "{active_block}\n\n"
                        "Use the category string verbatim as `optimizer_category`. Reference corpus: {corpus_block}\n\n"

                        "═══════════════════════════════════════════════════════════════\n"
                        "  REQUIRED FIELD SCHEMAS\n"
                        "═══════════════════════════════════════════════════════════════\n"
                        "  • locality_label — short readable name for the coordinate locality.\n"
                        "  • strategy_summary — clear explanation of the local sourcing target layout.\n"
                        "  • analytical_thinking — MUST step through the local agricultural/industrial profiles, explain how regional or language-specific queries were adapted, and apply prior Wiki heuristics before generating the targets.\n"
                        "  • target_id — slug `<category>_<short-region>` (e.g. `food_waste_region_a`).\n"
                        "  • optimizer_category — verbatim active category string.\n"
                        "  • thermo_role — `carbon_rich` or `nitrogen_rich`.\n"
                        "  • reference_feedstock — phrase describing local feedstock type (e.g., 'dairy manure / abattoir waste').\n"
                        "  • search_terms / maps_queries — MUST contain **at least 10** valid, distinct queries from this category's lexicon or local synonyms. Less than 10 is unacceptable.\n"
                        "  • rationale — detailed explanation of why this target fits this anchor.\n"
                        "  • low_confidence_reasons — list of strings. If the location lacks density for this category (e.g. palm oil in Europe), list the clear reasons for low confidence. Otherwise return an empty list.",
                    ),
                    (
                        "user",
                        "Anchor coordinate: {latitude},{longitude}\n"
                        "Search radius km: {radius_km}\n"
                        "Seed fallback plan:\n{seed_plan}\n\n"
                        "Regional industry evidence from live web research:\n{regional_evidence}\n\n"
                        "Formulate the discovery plan based on this context. Apply the CATEGORY EXCLUSIVITY rule strictly. Each target MUST have at least 10 queries.",
                    ),
                ]
            )
            structured = llm.with_structured_output(GeneratedDiscoveryPlan)
            result = structured.invoke(
                prompt.format_messages(
                    latitude=f"{float(latitude):.6f}",
                    longitude=f"{float(longitude):.6f}",
                    radius_km=f"{float(radius_km):.1f}",
                    seed_plan=json.dumps(seed_plan, ensure_ascii=True, default=str),
                    regional_evidence=(regional_profile or {}).get(
                        "combined_evidence",
                        "No regional profiling performed.",
                    ),
                    active_block=active_block,
                    corpus_block=corpus_block,
                    wiki_heuristics=wiki_heuristics_str,
                )
            )
            llm_plan = {
                **seed_plan,
                "status": "ready",
                "source": "llm_coordinate_scout",
                "locality_label": result.locality_label,
                "strategy_summary": result.strategy_summary,
                "analytical_thinking": result.analytical_thinking,
                "targets": [target.model_dump() for target in result.targets],
            }
            # P9.B-fix · F2 — Hard guardrail. Reroute every query that
            # the LLM placed on the wrong target. Even with the strict
            # prompt the LLM can dump rubber / rice / food queries onto
            # the `pome` target (run 20260602T080750Z shipped 15
            # candidates all stamped `pome` because of this). The
            # validator is the safety net.
            from src.agentic_layer.services.category_query_router import (
                validate_and_reroute_plan,
            )
            llm_plan, reroute_audit = validate_and_reroute_plan(
                llm_plan, active_categories=active_categories
            )
            if reroute_audit:
                logger.info(
                    "SiteScout P9.B-fix F2: rerouted %d mis-categorised queries "
                    "across the LLM plan.",
                    len(reroute_audit),
                )
                # Stash the audit on the plan so the registry can show
                # which queries were corrected — important for the PO
                # debrief.
                llm_plan.setdefault("warnings", []).append(
                    f"category_router rerouted {len(reroute_audit)} queries"
                )
                llm_plan["category_router_audit"] = reroute_audit
            return normalize_feedstock_plan(
                llm_plan,
                anchor_site={"lat": float(latitude), "lon": float(longitude)},
                radius_km=float(radius_km),
            )
        except Exception as exc:
            # P9.B-fix · G3 — Loud failure. The previous "silent swallow"
            # path returned a 2-target legacy seed_plan whenever the LLM
            # truncated or errored. That made run 20260602T115015Z report
            # `success: true` while shipping 14 POME-only candidates.
            # Now we:
            #   1. Log the LLM failure prominently (ERROR, not debug)
            #   2. Build a deterministic 6-category fallback plan from
            #      the corpus YAMLs (G2 below) so all active categories
            #      still get queries
            #   3. Stamp the plan with a `llm_scout_failure` warning so
            #      downstream reports surface the degraded path
            logger.error(
                "SiteScout Scout LLM failed (max_tokens / parse / network) — "
                "falling back to deterministic corpus-driven 6-category plan. "
                "Exception: %s",
                exc,
            )
            try:
                # Recompute `active_categories` for the fallback path —
                # the `try` block above may have failed BEFORE the
                # categories were resolved.
                from src.agentic_layer.feedstock_heuristics import (
                    _categories_to_emit,
                )
                _active_categories = list(_categories_to_emit())
            except Exception:
                _active_categories = ["pome", "poultry", "food_waste",
                                      "municipal_organic", "agro_industrial",
                                      "horeca_basin"]
            fallback_plan = self._build_corpus_fallback_plan(
                active_categories=_active_categories,
                anchor_lat=float(latitude),
                anchor_lon=float(longitude),
                radius_km=float(radius_km),
                seed_plan=seed_plan,
                exc=exc,
            )
            return normalize_feedstock_plan(
                fallback_plan,
                anchor_site={"lat": float(latitude), "lon": float(longitude)},
                radius_km=float(radius_km),
            )

    def _build_corpus_fallback_plan(
        self,
        *,
        active_categories: list[str],
        anchor_lat: float,
        anchor_lon: float,
        radius_km: float,
        seed_plan: dict[str, Any],
        exc: Exception,
    ) -> dict[str, Any]:
        """P9.B-fix · G2 — Deterministic 6-category discovery plan
        sourced from the corpus YAML.

        Each ``config/discovery_keywords/<category>.yaml`` carries
        curated native-language synonyms + maps queries. When the LLM
        Scout fails, we assemble a plan from these directly: one target
        per active category, with the corpus's `maps_queries` (or
        synonyms) verbatim. No 2-target legacy fallback, no POME
        catch-all — every active category gets coverage.
        """
        try:
            from src.agentic_layer.config.keyword_corpus import load_corpus
            corpus = load_corpus()
        except Exception as corp_exc:
            logger.error(
                "Corpus load failed inside fallback — last-resort seed_plan. (%s)",
                corp_exc,
            )
            seed_plan.setdefault("warnings", []).append(
                f"llm_scout_failure_AND_corpus_load_failure: {exc} / {corp_exc}"
            )
            seed_plan["cognitive_failure"] = True
            return seed_plan

        targets: list[dict[str, Any]] = []
        for cat_key in active_categories:
            cat = corpus.get(cat_key)
            if cat is None:
                logger.warning("corpus has no entry for %r — skipping in fallback", cat_key)
                continue
            # Pull English synonyms first, then merge any other languages.
            languages = cat.languages or {}
            queries: list[str] = []
            for lang in ("en", "ms", "zh", "ta", "hi"):
                lang_block = (languages.get(lang, {}) or {})
                queries.extend(str(q) for q in (lang_block.get("synonyms") or []))
            # Dedupe while preserving order.
            seen: set[str] = set()
            unique_queries: list[str] = []
            for q in queries:
                if q and q not in seen:
                    unique_queries.append(q)
                    seen.add(q)
            if not unique_queries:
                continue
            thermo_role = (
                "nitrogen_rich"
                if cat_key in {"poultry"}
                else "carbon_rich"
            )
            targets.append({
                "target_id": f"{cat_key}_corpus_fallback",
                "optimizer_category": cat_key,
                "thermo_role": thermo_role,
                "reference_feedstock": cat.raw.get(
                    "reference_feedstock",
                    cat_key.replace("_", " "),
                ),
                "search_terms": unique_queries[:15],
                "maps_queries": unique_queries[:15],
                "rationale": (
                    f"Deterministic fallback for {cat_key} — LLM Scout was "
                    "unavailable; queries pulled from "
                    f"config/discovery_keywords/{cat_key}.yaml."
                ),
                "corpus_source": "yaml_fallback",
            })

        if not targets:
            logger.error(
                "Corpus fallback emitted 0 targets — LAST-RESORT seed_plan path. "
                "Cognitive failure flagged."
            )
            seed_plan.setdefault("warnings", []).append(
                f"llm_scout_failure_AND_corpus_emitted_no_targets: {exc}"
            )
            seed_plan["cognitive_failure"] = True
            return seed_plan

        logger.info(
            "P9.B-fix G2: corpus fallback emitted %d targets for active categories %s",
            len(targets), active_categories,
        )

        return {
            **seed_plan,
            "status": "ready",
            "source": "corpus_fallback_after_llm_failure",
            "locality_label": "",
            "strategy_summary": (
                "Deterministic corpus-driven discovery plan emitted after "
                "the LLM Scout failed. Covers all active categories from "
                "the manifest. No 2-target legacy fallback."
            ),
            "targets": targets,
            "warnings": list(seed_plan.get("warnings", [])) + [
                f"llm_scout_failure: {type(exc).__name__}: {str(exc)[:200]}",
                f"used_corpus_fallback: {len(targets)} targets",
            ],
            "llm_scout_failure": str(exc)[:500],
        }

    def _prefetch_brightdata_tier_batch(
        self,
        *,
        tier_radius_km: float,
        queries: list[str],
        anchor_lat: float,
        anchor_lon: float,
        plan_country_iso2: str | None,
        discovery_plan: dict[str, Any] | None,
    ) -> None:
        """Pull every keyword for this tier in a single BrightData snapshot.

        Per-query Dataset triggers cost ~60-90s each (snapshot poll +
        download). For a 30-keyword tier that's ~30 minutes; over 3 tiers
        that's ~90 minutes of dead time per sweep. One `/scrape` call
        with `input: [<all keywords>]` covers the same surface area in
        ~60-120s. We populate `self._brightdata_tier_cache` keyed by
        `(radius, keyword.lower())` so the per-query cascade serves
        records directly from memory without re-triggering BrightData.

        Defensive: any exception falls through to the per-query cascade
        (which still works, just slower). Empty results are also cached
        with an empty list so the cascade doesn't keep retrying.
        """
        if not queries:
            return
        provider = self.brightdata_dataset_provider
        if provider.availability().status != "ready":
            return
        # Dedupe keywords (the agent's plan can have repeats across subregions).
        unique_keywords = list(dict.fromkeys(q.strip() for q in queries if q and q.strip()))
        if not unique_keywords:
            return
        # Resolve country code — prefer the plan's ISO-2, fall back to inference.
        country_code: str | None = (plan_country_iso2 or "").strip().upper() or None
        if not country_code and isinstance(discovery_plan, dict):
            loc_ctx = discovery_plan.get("location_context") or {}
            country_code = (loc_ctx.get("country_code") or "").strip().upper() or None

        logger.info(
            "BrightData tier prefetch | radius=%.0fkm | keywords=%d | country=%s",
            tier_radius_km, len(unique_keywords), country_code or "?",
        )
        buckets = provider.search_places_batch(
            anchor_lat=float(anchor_lat),
            anchor_lon=float(anchor_lon),
            radius_km=float(tier_radius_km),
            keywords=unique_keywords,
            country_code=country_code,
            limit_per_keyword=20,
        )
        for keyword, records in buckets.items():
            cache_key = (float(tier_radius_km), keyword.strip().lower())
            self._brightdata_tier_cache[cache_key] = records
        total = sum(len(v) for v in buckets.values())
        logger.info(
            "BrightData tier prefetch complete | radius=%.0fkm | total_records=%d",
            tier_radius_km, total,
        )

    def _ensure_polyglot_llm(self) -> None:
        """Wire the polyglot LLM lazily.

        TD-006 — build logic delegates to ``SiteScoutLLMClientFactory``.
        The factory returns ``None`` on construction failure; the agent
        then attempts to share the main reasoning LLM, matching the
        original deferred wiring behavior. Polyglot is best-effort, so
        all paths swallow exceptions silently — translation skips are
        documented as a degraded mode, not a hard error.
        """
        if self.polyglot_sourcing is None:
            return
        if getattr(self.polyglot_sourcing, "_llm", None) is not None:
            return
        from src.agentic_layer.services.sitescout_llm_clients import (
            SiteScoutLLMClientFactory,
        )

        polyglot_llm = SiteScoutLLMClientFactory.build_polyglot_or_none(
            builder=build_claude_chat_model,
        )
        if polyglot_llm is not None:
            try:
                self.polyglot_sourcing.set_llm(polyglot_llm)
            except Exception as exc:  # noqa: BLE001 — best-effort
                logger.debug("Polyglot LLM set failed: %s", exc)
            return
        # Factory failed → try sharing the reasoning LLM as last resort.
        try:
            self.polyglot_sourcing.set_llm(self._ensure_llm())
        except Exception as exc2:
            logger.debug("Polyglot fallback wiring also failed: %s", exc2)

    def _country_iso2_from_country_label(self, country: str) -> str | None:
        """Best-effort coerce a free-text country name to ISO-2 by
        scanning the heuristic table; on miss returns None (the polyglot
        resolver still works — it has its own LLM path)."""
        if not country:
            return None
        from src.agentic_layer.services.polyglot_sourcing import _COUNTRY_LANGUAGE_HINTS  # noqa: PLC0415

        upper = country.strip().upper()
        if upper in _COUNTRY_LANGUAGE_HINTS:
            return upper
        lookup = {
            "COUNTRYA": "MY",
            "COUNTRYD": "ID",
            "COUNTRYE": "TH",
            "COUNTRYB": "VN",
            "COUNTRYF": "PH",
            "COUNTRYC": "SG",
            "INDIA": "IN",
            "CHINA": "CN",
            "JAPAN": "JP",
            "SOUTH KOREA": "KR",
            "SPAIN": "ES",
            "PORTUGAL": "PT",
            "BRAZIL": "BR",
            "FRANCE": "FR",
            "GERMANY": "DE",
            "ITALY": "IT",
            "ARGENTINA": "AR",
            "MEXICO": "MX",
        }
        return lookup.get(upper)

    def _polyglot_translate_queries(
        self,
        queries: list[str],
        *,
        country: str,
        region_label: str,
    ) -> tuple[list[str], Any]:
        """Translate `queries` to the anchor's native commercial
        language. Returns `(translated_queries, language_profile)`.
        Defensive on every path — fallback yields the input unchanged."""
        try:
            self._ensure_polyglot_llm()
            iso2 = self._country_iso2_from_country_label(country)
            profile = self.polyglot_sourcing.resolve_language(
                country=iso2 or country, region_label=region_label
            )
            translated = self.polyglot_sourcing.translate_queries(
                queries, target=profile
            )
            return translated, profile
        except Exception as exc:
            logger.debug("Polyglot translate fell through: %s", exc)
            return list(queries), None

    @staticmethod
    def _market_intel_cache_path(locality_label: str, country: str) -> Path:
        """Cross-process disk-cache path for one region's market-intel profile.

        Keyed by (locality_label, country) — the only inputs that shape the
        profile's queries — so the per-feedstock pipeline subprocesses the swarm
        spawns for the *same* region all reuse one computed profile instead of
        each re-running the Brave search + Sonnet extraction (up to 6× fewer
        market-intel passes per region)."""
        from src.config.settings import config as _app_config

        digest = hashlib.sha256(
            f"{locality_label.strip().lower()}|{country.strip().lower()}".encode()
        ).hexdigest()[:24]
        return (
            _app_config.Paths.BASE_DIR
            / "data" / "cache" / "market_intel" / f"{digest}.json"
        )

    def _load_market_intel_cache(
        self, locality_label: str, country: str
    ) -> dict[str, Any] | None:
        """Return a fresh cached profile for this region, or None (miss/stale/off)."""
        if os.getenv("WTB_SITESCOUT_MARKET_INTEL_CACHE", "1").strip().lower() in {"0", "false", "no", "off"}:
            return None
        path = self._market_intel_cache_path(locality_label, country)
        if not path.exists():
            return None
        try:
            ttl = float(os.getenv("WTB_SITESCOUT_MARKET_INTEL_CACHE_TTL_SECONDS", "86400"))
        except ValueError:
            ttl = 86400.0
        try:
            if ttl > 0 and (time.time() - path.stat().st_mtime) > ttl:
                return None
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 — a bad cache entry must never break discovery
            logger.debug("Market-intel cache read failed (%s) — recomputing.", exc)
            return None
        if not isinstance(payload, dict):
            return None
        logger.info(
            "SiteScout market-intel cache HIT | locality=%s country=%s (reused, no Brave/LLM spend)",
            locality_label, country,
        )
        return payload

    def _store_market_intel_cache(
        self, locality_label: str, country: str, profile: dict[str, Any]
    ) -> None:
        """Persist a computed profile (atomic; failure is non-fatal)."""
        if os.getenv("WTB_SITESCOUT_MARKET_INTEL_CACHE", "1").strip().lower() in {"0", "false", "no", "off"}:
            return
        path = self._market_intel_cache_path(locality_label, country)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        except Exception as exc:  # noqa: BLE001 — caching is best-effort
            logger.debug("Market-intel cache write skipped (%s).", exc)

    def _fetch_regional_industry_profile(
        self,
        *,
        locality_label: str,
        country: str,
        testing_mode: bool = False,
    ) -> dict[str, Any]:
        # Cross-process reuse (Lever 1): the swarm runs one pipeline subprocess
        # per (region × feedstock); they share a region's market intel, so serve
        # it from the disk cache when fresh. Skipped in testing mode (no spend
        # there anyway, and tests assert on the recomputed path).
        if not testing_mode:
            cached = self._load_market_intel_cache(locality_label, country)
            if cached is not None:
                return cached
        english_queries = [
            f"{locality_label} {country} major organic waste industries agriculture food processing",
            f"{locality_label} {country} largest agro-industrial sectors waste generation",
            f"{locality_label} {country} food processing plants wastewater effluent biogas potential",
            f"{locality_label} {country} agricultural residues biomass feedstock industries",
            f"{locality_label} {country} industrial organic waste treatment facilities",
        ]
        # Polyglot Sourcing — translate to native commercial language
        # before hitting Brave/DDGS. English queries returned by the
        # provider when translation fails (defensive fallback).
        translated_queries, language_profile = self._polyglot_translate_queries(
            english_queries, country=country, region_label=locality_label
        )
        search_queries = translated_queries
        snippets: list[str] = []
        for original, q in zip(english_queries, search_queries):
            result = self._search_web_with_backoff(q, count=5, testing_mode=testing_mode)
            for item in result.get("results", []):
                title = str(item.get("title", "")).strip()
                url = str(item.get("url", item.get("href", ""))).strip()
                body = str(item.get("description", item.get("body", ""))).strip()
                if body:
                    snippets.append(
                        f"QUERY (EN): {original}\nQUERY (NATIVE): {q}\n"
                        f"SOURCE: {title} ({url})\nEVIDENCE: {body}"
                    )
        combined = "\n\n".join(snippets) if snippets else (
            "No regional web evidence retrieved. Using coordinate-heuristic baseline."
        )
        profile = {
            "locality_label": locality_label,
            "country": country,
            "queries_run": english_queries,
            "queries_run_native": search_queries,
            "language_profile": (
                language_profile.to_dict() if language_profile is not None else None
            ),
            "snippets": snippets,
            "combined_evidence": combined,
            "result_count": len(snippets),
        }
        # Persist for the sibling per-feedstock subprocesses of this region.
        if not testing_mode and snippets:
            self._store_market_intel_cache(locality_label, country, profile)
        return profile

    @staticmethod
    def _should_use_deterministic_scoring(*, source_type: str, llm_scored_count: int, llm_score_limit: int) -> bool:
        return sitescout_helpers.should_use_deterministic_scoring(
            source_type=source_type, llm_scored_count=llm_scored_count, llm_score_limit=llm_score_limit
        )

    @staticmethod
    def _candidate_id(name: str, lat: float | None, lon: float | None, source_type: str, provider: str) -> str:
        return sitescout_helpers.candidate_id(name, lat, lon, source_type, provider)

    @staticmethod
    def _haversine_km(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
        return sitescout_helpers.haversine_km(lat_a, lon_a, lat_b, lon_b)

    @staticmethod
    def _query_tokens(query: str) -> list[str]:
        return sitescout_helpers.query_tokens(query)

    @staticmethod
    def _resolve_query_categories(query: str) -> set[str]:
        return sitescout_helpers.resolve_query_categories(query)

    @staticmethod
    def _source_search_text(source: dict[str, Any]) -> str:
        return sitescout_helpers.source_search_text(source)

    @staticmethod
    def _discovery_dedupe_key(site: dict[str, Any]) -> tuple[str, str, str]:
        return sitescout_helpers.discovery_dedupe_key(site)

    @staticmethod
    def _query_category_from_text(query: str) -> str:
        return sitescout_helpers.query_category_from_text(query)

    def _search_web_with_fallback(self, query: str, *, count: int = 5, testing_mode: bool = False) -> dict[str, Any]:
        return self.web_evidence_collector.search_web(query, count=count, testing_mode=testing_mode)

    def _search_web_with_backoff(
        self,
        query: str,
        *,
        count: int = 5,
        testing_mode: bool = False,
        max_retries: int = 3,
    ) -> dict[str, Any]:
        return self.web_evidence_collector.search_web_with_backoff(
            query, count=count, testing_mode=testing_mode, max_retries=max_retries
        )

    @staticmethod
    def _normalize_triage_name(s: Any) -> str:
        """Normalize a candidate name for triage set membership.

        Phase 17.2 — run 20260511T133008Z showed `_triage_candidates`
        returning 603 valid names while the downstream filter retained 835
        because the LLM's output capitalization / whitespace didn't match
        each candidate's raw `name`. Casefold + whitespace collapse on
        BOTH sides of the `in valid_names` check fixes that.
        """
        text = "" if s is None else str(s)
        return re.sub(r"\s+", " ", text.strip()).casefold()

    def _triage_candidates(
        self,
        candidates: list[dict[str, Any]],
        *,
        testing_mode: bool = False,
        chunk_size: int = 40,
        max_triage_workers: int = 4,
    ) -> set[str]:
        """Chunked concurrent Haiku triage — each chunk of 40 sent in parallel.

        Splits raw candidates into chunks of `chunk_size`, fires each chunk as a
        separate Haiku call concurrently (up to `max_triage_workers` in parallel),
        and merges the valid_names sets. Falls back to passing all candidates on
        any per-chunk failure.

        Returns a set of *normalized* names (casefold + whitespace-collapsed).
        Callers must apply `_normalize_triage_name(...)` to candidate names
        before checking membership.
        """
        if testing_mode or not candidates:
            return {self._normalize_triage_name(c.get("name", "")) for c in candidates if c.get("name", "")}
        if len(candidates) < 5:
            return {self._normalize_triage_name(c.get("name", "")) for c in candidates if c.get("name", "")}

        _SYSTEM = (
            "You are a Senior Industrial Facility Triage Specialist for a global Waste-to-Biomethane sourcing platform. "
            "Your mission is to rapidly filter a raw map result set and retain ONLY entities with genuine physical production, "
            "processing, or agricultural capacity that generate organic waste streams suitable as "
            "Anaerobic Digestion (AD) feedstock (e.g., POME, manure, food-processing effluent, FOG, slaughterhouse waste).\n\n"
            "You receive a JSON batch with fields: name, category, feedstock, address, main_category.\n"
            "Use ALL available fields — especially 'address' (street/industrial zone cues), 'main_category' (BrightData/Google "
            "Maps category tag), 'category' (platform feedstock category), and 'feedstock' — to make your decision.\n\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  CLASSIFICATION RULES\n"
            "═══════════════════════════════════════════════════════════════\n"
            "RETAIN in valid_names (MANUFACTURING / PRODUCTION) if:\n"
            "  • Active processing site: mill, refinery, slaughterhouse, abattoir, farm, central kitchen, brewery, "
            "distillery, packing house, cannery, rendering plant, biogas digester.\n"
            "  • Address shows industrial zone, processing park, or plantation estate.\n"
            "  • main_category contains: 'food processing', 'manufacturing', 'farm', 'slaughterhouse', "
            "'factory', 'food producer', 'wholesale food'.\n"
            "  • Category/feedstock strongly indicate feedstock generation even if name is borderline "
            "(e.g., 'Fazenda Paraíso' with category='poultry' and address='Zona Industrial').\n\n"
            "REJECT (NON-MANUFACTURING) if:\n"
            "  • Administrative HQ, corporate office, management suite, legal/audit office.\n"
            "  • Pure logistics: trucking depot, cold-chain warehouse, distribution center with no processing.\n"
            "  • Security post, worker dormitory, canteen, retail shop, showroom, museum.\n"
            "  • Association, trade body, industry chamber, government regulator.\n\n"
            "BORDERLINE (use borderline_names) if the facility type is genuinely ambiguous from the name AND "
            "no address/category signal resolves it — downstream web qualification will decide.\n\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  MULTI-GEOGRAPHY EXAMPLES\n"
            "═══════════════════════════════════════════════════════════════\n"
            "SE Asia:\n"
            "  {'name':'Example Site Palm Oil Mill HQ Office','category':'pome','address':'Wisma Example, Jalan Example Street'} → REJECT: HQ office.\n"
            "  {'name':'Ladang Sawit Ltd','category':'pome','address':'KM 34, Jalan Example Town'} → RETAIN: Estate processing.\n"
            "  {'name':'Security Post - Desa Poultry','category':'poultry','main_category':'security'} → REJECT: Guard post.\n"
            "  {'name':'Ayam Mas Integrated Farm','category':'poultry','address':'Lot 47, Kawasan Perindustrian'} → RETAIN.\n\n"
            "Europe / West Africa:\n"
            "  {'name':'Brabant Vleesverwerkingsbedrijf','category':'slaughterhouse','address':'Industrieweg 12, Tilburg'} → RETAIN: Processing plant.\n"
            "  {'name':'Société Avicole du Burkina — Bureau Régional','category':'poultry','main_category':'government office'} → REJECT: Regional bureau.\n"
            "  {'name':'Agri-Koeln GmbH','category':'agro_industrial','address':'Gewerbegebiet Köln-West','main_category':'food manufacturer'} → RETAIN.\n\n"
            "Latin America:\n"
            "  {'name':'Frigorífico Don Compañero B S.A.','category':'slaughterhouse','address':'Ruta 5 km 312, Río Negro'} → RETAIN: Slaughterhouse.\n"
            "  {'name':'Fazenda São João — Administração','category':'poultry','main_category':'corporate office'} → REJECT: Admin arm.\n"
            "  {'name':'Cooperativa Agroindustrial Goiás','category':'agro_industrial','address':'Zona Rural, Jataí'} → RETAIN.\n"
        )
        _USER_TMPL = (
            "Classify these {n} facilities into manufacturing (RETAIN) vs non-manufacturing (REJECT) vs ambiguous (BORDERLINE).\n"
            "Use name, category, feedstock, address, AND main_category for each decision.\n\n"
            "{batch_json}\n\n"
            "Return valid_names (clear MANUFACTURING), borderline_names (ambiguous — needs web verification), "
            "and omit clear non-manufacturing entities entirely."
        )

        def _triage_chunk(chunk: list[dict[str, Any]]) -> set[str]:
            try:
                llm = self._ensure_triage_llm()
                structured_llm = llm.with_structured_output(TriageResult)
                batch = [
                    {
                        "name": c.get("name", ""),
                        "category": c.get("category", ""),
                        "feedstock": c.get("feedstock", ""),
                        # Enrich with address and main_category from provider_payload
                        # These BrightData/Google Maps fields give the LLM critical
                        # address-zone and place-type signal for borderline decisions.
                        "address": (
                            c.get("address")
                            or c.get("provider_payload", {}).get("address")
                            or c.get("provider_payload", {}).get("formatted_address")
                            or ""
                        ),
                        "main_category": (
                            c.get("provider_payload", {}).get("main_category")
                            or c.get("provider_payload", {}).get("category")
                            or ""
                        ),
                    }
                    for c in chunk
                ]
                user_text = _USER_TMPL.format(
                    n=len(batch), batch_json=json.dumps(batch, ensure_ascii=True),
                )
                result = structured_llm.invoke([
                    cached_system_message(_SYSTEM),
                    HumanMessage(content=user_text),
                ])
                # Retain both confirmed manufacturing AND borderline (conservative)
                retained = {self._normalize_triage_name(n) for n in result.valid_names if n}
                borderline = {self._normalize_triage_name(n) for n in (result.borderline_names or []) if n}
                if borderline:
                    logger.debug(
                        "Triage chunk: %d confirmed manufacturing, %d borderline (passing conservatively)",
                        len(retained), len(borderline),
                    )
                return retained | borderline
            except Exception as e:
                logger.warning("Structured triage failed, falling back to unstructured JSON parsing: %s", str(e))
                try:
                    llm = self._ensure_triage_llm()
                    batch = [
                        {"name": c.get("name", ""), "category": c.get("category", ""), "feedstock": c.get("feedstock", "")}
                        for c in chunk
                    ]
                    user_text = _USER_TMPL.format(
                        n=len(batch), batch_json=json.dumps(batch, ensure_ascii=True),
                    )
                    result = llm.invoke([
                        cached_system_message(_SYSTEM),
                        HumanMessage(content=user_text),
                    ])
                    json_match = re.search(r'\{[^{}]*"valid_names"[^{}]*\}', result.content, re.DOTALL)
                    if json_match:
                        parsed = json.loads(json_match.group())
                        return {self._normalize_triage_name(n) for n in parsed.get("valid_names", []) if n} | {self._normalize_triage_name(n) for n in parsed.get("borderline_names", []) if n}
                except Exception as inner_e:
                    logger.error("All triage chunk parsing attempts failed: %s", str(inner_e))
                return set()

        chunks = [candidates[i:i + chunk_size] for i in range(0, len(candidates), chunk_size)]
        actual_workers = min(max_triage_workers, len(chunks))
        logger.info(
            "SiteScout triage: %d candidates → %d chunks × %d workers (Haiku)",
            len(candidates), len(chunks), actual_workers,
        )

        valid_names: set[str] = set()
        fallback_names: set[str] = {
            self._normalize_triage_name(c.get("name", "")) for c in candidates if c.get("name", "")
        }
        chunk_failures = 0

        # Phase 17.11-F2 — start the triage step timer BEFORE the threadpool
        # work, so duration_ms reflects the real LLM round-trip cost.
        _telem = getattr(self, "_step_telemetry", None)
        _triage_step = _telem.begin("triage") if _telem is not None else None

        with concurrent.futures.ThreadPoolExecutor(max_workers=actual_workers) as executor:
            futures = {executor.submit(_triage_chunk, chunk): chunk for chunk in chunks}
            for future in concurrent.futures.as_completed(futures):
                try:
                    chunk_valid = future.result()
                    valid_names |= chunk_valid
                except Exception as exc:
                    chunk_failures += 1
                    chunk = futures[future]
                    logger.warning(
                        "Triage chunk failed (%d items), including all conservatively: %s",
                        len(chunk), exc,
                    )
                    # On chunk failure: include all names from that chunk (conservative,
                    # normalized so downstream membership check works).
                    valid_names |= {
                        self._normalize_triage_name(c.get("name", "")) for c in chunk if c.get("name", "")
                    }

        # Commit the triage step (begin() ran BEFORE the threadpool).
        if valid_names:
            retained = len(valid_names)
            total = len(candidates)
            logger.info(
                "SiteScout triage complete: %d/%d retained (%.0f%%) | chunk_failures=%d",
                retained, total, 100 * retained / total, chunk_failures,
            )
            if _triage_step is not None:
                _triage_step.set_metrics({
                    "retained": retained, "total": total,
                    "chunks": len(chunks),
                    "chunk_failures": chunk_failures,
                })
                _triage_step.set_status("degraded" if chunk_failures > 0 else "ok")
                _telem.commit(_triage_step)
            return valid_names

        # Phase 17.2 — bump silent fallback to WARNING so we see the failure
        # mode in production logs instead of guessing why 835/835 proceeded.
        logger.warning(
            "SiteScout triage returned no valid names (chunks=%d, chunk_failures=%d) "
            "— falling back to ALL %d candidates. Triage LLM may be misconfigured.",
            len(chunks), chunk_failures, len(candidates),
        )
        if _triage_step is not None:
            _triage_step.set_metrics({
                "retained": len(fallback_names),
                "total": len(candidates),
                "chunks": len(chunks),
                "chunk_failures": chunk_failures,
            })
            _triage_step.set_status("degraded")
            _triage_step.set_error("no valid names returned; falling back to ALL candidates")
            _telem.commit(_triage_step)
        return fallback_names

    def _fetch_candidate_web_evidence(
        self,
        listing: dict[str, Any],
        *,
        location_label: str,
        testing_mode: bool = False,
        timeout_seconds: int = 15,
        anchor_country: str | None = None,
    ) -> str:
        """Fetch web evidence for one candidate.

        Phase 17.10-B — 2-stage Brave deep search. The previous single
        long query (`"company" location production capacity waste tonnage
        sustainability`) returned 0 results for ~30% of candidates because
        the boolean was too narrow. Stage 1 runs the specific query; if
        it returns 0 results, Stage 2 retries with `"company" country` —
        broad enough that Brave almost always returns ≥1 result. Per-URL
        snippets are concatenated (top-3) with explicit `URL:` markers
        so downstream provenance retains traceability.
        """
        company_name = str(listing.get("name", listing.get("company_name", ""))).strip()
        if not company_name:
            return "No web evidence found, using regional heuristic baseline"

        # Polyglot country hint — same logic as before. Used by both stages.
        country_hint = (
            (anchor_country or "").strip()
            or str(listing.get("country", "")).strip()
            or location_label
        )

        # Read tunables once per call.
        try:
            snippets_per_candidate = max(
                1, min(5, int(os.getenv("WTB_BRAVE_SNIPPETS_PER_CANDIDATE", "3")))
            )
        except ValueError:
            snippets_per_candidate = 3
        try:
            snippet_max_chars = max(
                100, int(os.getenv("WTB_BRAVE_SNIPPET_MAX_CHARS", "600"))
            )
        except ValueError:
            snippet_max_chars = 600

        # Stage 1 — specific query
        stage1_query = (
            f'"{company_name}" {location_label} production capacity waste tonnage sustainability'
        )
        translated, language_profile = self._polyglot_translate_queries(
            [stage1_query], country=country_hint, region_label=location_label
        )
        stage1_translated = translated[0] if translated else stage1_query
        stage1_result = self._search_web_with_backoff(
            stage1_translated, count=5, testing_mode=testing_mode
        )
        stage1_items = list(stage1_result.get("results", []))

        # Stage 2 — broad fallback when stage 1 returns nothing
        stage2_items: list[dict[str, Any]] = []
        used_stage2 = False
        if not stage1_items:
            used_stage2 = True
            country_token = (country_hint or "").strip() or location_label
            stage2_query = f'"{company_name}" {country_token}'
            stage2_translated_list, _stage2_lp = self._polyglot_translate_queries(
                [stage2_query], country=country_hint, region_label=location_label
            )
            stage2_translated = stage2_translated_list[0] if stage2_translated_list else stage2_query
            stage2_result = self._search_web_with_backoff(
                stage2_translated, count=5, testing_mode=testing_mode
            )
            stage2_items = list(stage2_result.get("results", []))

        # Merge items in stage-priority order; cap to `snippets_per_candidate`.
        merged_items = (stage1_items or stage2_items)[:snippets_per_candidate]

        parts: list[str] = []
        for item in merged_items:
            title = str(item.get("title", "")).strip()
            url = str(item.get("url", item.get("href", ""))).strip()
            body = str(item.get("description", item.get("body", ""))).strip()
            if body:
                trimmed_body = body[:snippet_max_chars]
                if len(body) > snippet_max_chars:
                    trimmed_body += " […]"
                parts.append(f"- {title} ({url}): {trimmed_body}")

        # Optional language header for the synthesis LLM.
        if language_profile is not None and not language_profile.is_english:
            header = (
                f"[LANGUAGE: {language_profile.name} ({language_profile.code}). "
                "Read the native-language evidence below and synthesize the "
                "executive reasoning in English.]\n"
            )
        else:
            header = ""
        # A small marker so downstream provenance can tell which stage hit.
        if used_stage2 and parts:
            header = (
                ("[BRAVE_STAGE2 — fallback broad query used because the candidate-"
                 "specific query returned 0 results.]\n") + header
            )

        if not parts:
            blob = "No web evidence found, using regional heuristic baseline"
        else:
            blob = header + "\n".join(parts)

        # H1 — Active evidence enrichment (CRAG + FLARE + LongRAG).
        # Gated by WTB_H1_EVIDENCE_ENRICHMENT (default ON). Falls back to
        # the unenriched blob if anything goes wrong, so the legacy path
        # remains the safety net.
        if _h1_enrichment_enabled():
            try:
                blob = self._h1_enrich_blob(
                    blob,
                    listing=listing,
                    location_label=location_label,
                    testing_mode=testing_mode,
                    anchor_country=anchor_country,
                    snippet_max_chars=snippet_max_chars,
                )
            except Exception as exc:  # noqa: BLE001
                logger.debug("H1 enrichment failed for %s: %s", company_name, exc)
        return blob

    def _h1_enrich_blob(
        self,
        blob: str,
        *,
        listing: dict[str, Any],
        location_label: str,
        testing_mode: bool,
        anchor_country: str | None,
        snippet_max_chars: int,
    ) -> str:
        """H1.B/C — wrap a Brave-Stage-1/2 blob with CRAG grading +
        FLARE re-search + LongRAG PDF extraction. Returns the augmented
        blob (with `[H1_VERDICT ...]` / `[H1_PDF ...]` headers prepended)."""
        from src.agentic_layer.services.evidence_enrichment import enrich_evidence_blob

        category = (listing.get("category") or listing.get("optimizer_category") or "").strip().lower()
        country_hint = (
            (anchor_country or "").strip()
            or str(listing.get("country", "")).strip()
            or location_label
        )

        def _search(query: str) -> list[dict[str, Any]]:
            translated, _lp = self._polyglot_translate_queries(
                [query], country=country_hint, region_label=location_label
            )
            q = translated[0] if translated else query
            res = self._search_web_with_backoff(q, count=5, testing_mode=testing_mode)
            return list(res.get("results", []) or [])

        enable_pdf = configure_env_bool("WTB_H1_PDF_EXTRACT", True)
        enable_research = configure_env_bool("WTB_H1_ACTIVE_RESEARCH", True)
        enriched = enrich_evidence_blob(
            blob,
            candidate=listing,
            category=category,
            search_callback=_search,
            snippet_max_chars=snippet_max_chars,
            enable_active_research=enable_research,
            enable_pdf_extraction=enable_pdf,
        )
        # Light telemetry — surfaces in the per-candidate log when DEBUG.
        if enriched.verdict.grade.value != "noise":
            logger.debug(
                "H1 verdict for %s: grade=%s confidence=%.2f hops=%d pdf=%d",
                str(listing.get("name", listing.get("company_name", ""))).strip()[:48],
                enriched.verdict.grade.value,
                enriched.verdict.confidence,
                enriched.research_hops_used,
                len(enriched.pdf_results),
            )
        return enriched.blob

    def _fetch_all_candidates_web_evidence(
        self,
        candidates: list[dict[str, Any]],
        *,
        location_label: str,
        testing_mode: bool = False,
        max_workers: int = 4,
        timeout_seconds: int = 15,
        anchor_country: str | None = None,
        top_n: int | None = None,
    ) -> dict[str, str]:
        """Fetch web evidence with chunked batching and per-task timeout enforcement.

        Implements speculative sourcing cascade:
        1. Batch candidates into chunks of 10
        2. Process each chunk with explicit timeout
        3. Gracefully skip slow searches to prevent rate-limit thrashing

        Lever 4 — when ``top_n`` is set, only the first ``top_n`` candidates (the
        provider/triage priority order) get a paid Brave fetch; the lower-ranked
        tail is assigned the regional-heuristic baseline string, exactly the
        graceful path a Brave timeout already produces. Downstream qualification
        still runs on every candidate — it just qualifies the tail without web
        evidence. Caps Brave spend on the long tail without dropping candidates.
        """
        if not candidates:
            return {}

        evidence_map: dict[str, str] = {}
        if top_n is not None and top_n > 0 and len(candidates) > top_n:
            tail = candidates[top_n:]
            candidates = candidates[:top_n]
            for listing in tail:
                name_key = str(
                    listing.get("name", listing.get("company_name", ""))
                ).strip() or "unknown"
                evidence_map.setdefault(
                    name_key, "No web evidence found, using regional heuristic baseline"
                )
            logger.info(
                "SiteScout web evidence Top-N | fetching=%d | baseline_tail=%d (WTB_SITESCOUT_WEB_EVIDENCE_TOP_N=%d)",
                len(candidates), len(tail), top_n,
            )

        def _work(listing: dict[str, Any]) -> tuple[str, str]:
            key = str(listing.get("name", listing.get("company_name", ""))).strip() or str(listing.get("source_id", "")) or "unknown"
            evidence = self._fetch_candidate_web_evidence(
                listing,
                location_label=location_label,
                testing_mode=testing_mode,
                timeout_seconds=timeout_seconds,
                anchor_country=anchor_country,
            )
            return key, evidence

        # `evidence_map` already holds the Top-N tail baselines (if any) — keep
        # accumulating into it rather than resetting.
        # Sweet-spot envelope: web-evidence worker cap is env-gated (default 4,
        # sweet-spot 6, full-power 8). Anchor invariant: must not exceed
        # `max_workers` nor the candidate count.
        try:
            web_evidence_cap = max(1, int(os.getenv("WTB_SITESCOUT_WEB_EVIDENCE_MAX_WORKERS", "4")))
        except ValueError:
            web_evidence_cap = 4
        actual_workers = min(max_workers, len(candidates), web_evidence_cap)
        chunk_size = 10

        for chunk_idx in range(0, len(candidates), chunk_size):
            chunk = candidates[chunk_idx : chunk_idx + chunk_size]
            logger.info("SiteScout web evidence batch | chunk=%s | size=%s | timeout=%ss",
                       chunk_idx // chunk_size + 1, len(chunk), timeout_seconds)

            with concurrent.futures.ThreadPoolExecutor(max_workers=actual_workers) as executor:
                futures = {executor.submit(_work, listing): listing for listing in chunk}
                # Run-20260511T114439Z regression: `as_completed(timeout=...)`
                # *raises* `TimeoutError` when even one future is still pending
                # after the deadline, taking down the whole run. We instead use
                # `wait(...)` which returns (done, not_done) sets without
                # raising. Pending futures are cancelled and recorded as a
                # graceful skip so the pipeline can move on.
                wait_result = concurrent.futures.wait(
                    futures.keys(),
                    timeout=float(timeout_seconds) + 5.0,
                    return_when=concurrent.futures.ALL_COMPLETED,
                )
                done_futures, pending_futures = wait_result.done, wait_result.not_done
                for future in done_futures:
                    listing = futures[future]
                    name_key = str(listing.get("name", listing.get("company_name", ""))).strip() or "unknown"
                    try:
                        key, evidence = future.result(timeout=0)
                        evidence_map[key] = evidence
                    except concurrent.futures.TimeoutError:
                        logger.debug("Web evidence timeout for '%s' (>%ss). Skipping.", name_key, timeout_seconds)
                        evidence_map[name_key] = "No web evidence found, using regional heuristic baseline"
                    except Exception as exc:
                        logger.warning("Web evidence fetch failed for '%s': %s", name_key, exc)
                        evidence_map[name_key] = "No web evidence found, using regional heuristic baseline"
                if pending_futures:
                    straggler_names = []
                    for future in pending_futures:
                        future.cancel()
                        listing = futures[future]
                        name_key = str(listing.get("name", listing.get("company_name", ""))).strip() or "unknown"
                        straggler_names.append(name_key)
                        evidence_map[name_key] = "No web evidence found, using regional heuristic baseline"
                    logger.warning(
                        "Web evidence stragglers (>%.0fs) cancelled: %d candidate(s) — %s",
                        float(timeout_seconds) + 5.0,
                        len(straggler_names),
                        ", ".join(straggler_names[:5]) + (" ..." if len(straggler_names) > 5 else ""),
                    )

        return evidence_map

    @staticmethod
    def _query_summary_status(*, poi_status: str, web_status: str) -> str:
        lowered_poi = poi_status.strip().lower()
        lowered_web = web_status.strip().lower()
        if lowered_poi in {"error", "failed"}:
            return "error"
        if lowered_poi in {"ok", "empty"} and lowered_web in {"ok", "empty"}:
            return "ok"
        if lowered_poi in {"ready"} and lowered_web in {"ok", "empty"}:
            return "ok"
        return "degraded"

    def _normalize_google_place_candidate(
        self,
        place: dict[str, Any],
        query: str,
        *,
        discovery_plan: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        location = place.get("location", {})
        if not isinstance(location, dict):
            return None
        lat = location.get("latitude")
        lon = location.get("longitude")
        if lat in (None, "") or lon in (None, ""):
            return None
        display_name = place.get("displayName", {})
        if isinstance(display_name, dict):
            name = str(display_name.get("text", "")).strip()
        else:
            name = str(display_name or "").strip()
        if not name:
            name = str(place.get("formattedAddress", "")).strip() or "Unnamed place"
        target = target_for_query(discovery_plan, query)
        category = str(target.get("optimizer_category") or self._query_category_from_text(query)).strip().lower()
        feedstock = str(
            target.get("reference_feedstock")
            or ("Poultry manure" if category == "poultry" else "Carbon-rich wet organic residue" if category == "pome" else "Unknown")
        )
        return {
            "source_id": str(place.get("id", "")).strip(),
            "name": name,
            "category": category,
            "feedstock": feedstock,
            "thermo_role": str(target.get("thermo_role", "")),
            "matched_target_id": str(target.get("target_id", "")),
            "lat": float(lat),
            "lon": float(lon),
            "distance_km": None,
            "volume_tpd": 0.0,
            "matched_terms": self._query_tokens(query),
            "matched_queries": [query],
            "provider": self.google_places_provider.provider_name,
            "formatted_address": str(place.get("formattedAddress", "")).strip(),
            "map_link": str(place.get("googleMapsUri", "")).strip(),
            "place_types": [str(value) for value in place.get("types", [])] if isinstance(place.get("types"), list) else [],
            "primary_type": str(place.get("primaryType", "")).strip(),
        }

    def spatial_query(
        self,
        latitude: float,
        longitude: float,
        radius_km: float,
        query: str,
        *,
        inventory_path: Path | None = None,
        max_results: int = 25,
        testing_mode: bool = False,
    ) -> dict[str, Any]:
        """Radially search the stakeholder source catalog around an anchor site."""

        resolved_inventory_path = resolve_feedstock_inventory_path(inventory_path or DEFAULT_INVENTORY_PATH)
        inventory = load_feedstock_inventory(resolved_inventory_path)
        query_categories = self._resolve_query_categories(query)
        query_tokens = self._query_tokens(query)
        candidates: list[dict[str, Any]] = []

        for category in query_categories:
            collection_name = _CATEGORY_TO_COLLECTION[category]
            for source in inventory.get(collection_name, []):
                source_lat = float(source.get("lat", 0.0) or 0.0)
                source_lon = float(source.get("lon", 0.0) or 0.0)
                distance_km = self._haversine_km(latitude, longitude, source_lat, source_lon)
                if distance_km > float(radius_km):
                    continue
                search_text = self._source_search_text(source)
                matched_terms = [token for token in query_tokens if token in search_text]
                match_score = len(matched_terms)
                if query_tokens and match_score == 0 and category not in {"food_waste", "other_waste"}:
                    continue
                candidates.append(
                    {
                        "source_id": str(source.get("source_id", "")),
                        "name": str(source.get("name", "")).strip(),
                        "category": str(source.get("category", category)).strip().lower() or category,
                        "feedstock": str(source.get("feedstock", "")).strip(),
                        "lat": source_lat,
                        "lon": source_lon,
                        "distance_km": round(float(distance_km), 3),
                        "volume_tpd": float(source.get("volume_tpd", 0.0) or 0.0),
                        "district": str(source.get("district", source.get("location", ""))).strip(),
                        "province": str(source.get("province", "")).strip(),
                        "is_countryc": bool(source.get("is_countryc", False)),
                        "matched_terms": matched_terms,
                        "match_score": int(match_score),
                        "inventory_collection": collection_name,
                    }
                )

        candidates.sort(
            key=lambda item: (
                -int(item.get("match_score", 0)),
                float(item.get("distance_km", 0.0)),
                -float(item.get("volume_tpd", 0.0)),
                str(item.get("name", "")),
            )
        )

        evidence_query = f"{query} within {radius_km:.0f} km of {latitude:.6f},{longitude:.6f}"
        web_search = self._search_web_with_fallback(evidence_query, testing_mode=testing_mode)

        return {
            "query": query,
            "radius_km": float(radius_km),
            "inventory_path": str(resolved_inventory_path),
            "query_categories": sorted(query_categories),
            "candidate_count": int(len(candidates)),
            "web_search": web_search,
            "candidates": candidates[: max(1, int(max_results))],
        }

    def discover_spatial_pois(
        self,
        latitude: float,
        longitude: float,
        *,
        radius_km: float = 50.0,
        queries: list[str] | None = None,
        discovery_plan: dict[str, Any] | None = None,
        inventory_path: Path | None = None,
        allow_inventory_fallback: bool = True,
        testing_mode: bool = False,
    ) -> dict[str, Any]:
        """Replicate the manual radial Google-Maps-style sourcing workflow around an anchor site."""

        if queries:
            resolved_plan = normalize_feedstock_plan(
                discovery_plan,
                anchor_site={"lat": float(latitude), "lon": float(longitude)},
                radius_km=float(radius_km),
            )
        else:
            resolved_plan = self._resolve_coordinate_discovery_plan(
                latitude=float(latitude),
                longitude=float(longitude),
                radius_km=float(radius_km),
                discovery_plan=discovery_plan,
            )
        resolved_queries = list(queries or queries_from_feedstock_plan(resolved_plan) or _SPATIAL_DISCOVERY_QUERIES)
        bbox = build_anchor_bbox((latitude, longitude), radius_km=radius_km)

        discovered_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        query_summaries: list[dict[str, Any]] = []

        selected_provider = self.maps_provider.availability().to_dict()
        resolved_inventory_path = resolve_feedstock_inventory_path(inventory_path or DEFAULT_INVENTORY_PATH)
        inventory_used = False
        _inventory_data = load_feedstock_inventory(resolved_inventory_path)
        _inventory_in_region = _inventory_covers_anchor(float(latitude), float(longitude), _inventory_data)

        # ISO-2 for the anchor — flows down to BrightData /trigger so the call
        # passes BrightData's `country: Required field` validator. Falls back to
        # uppercased country_code from the discovery plan when not supplied.
        spatial_country_iso2 = (
            (resolved_plan.get("location_context") or {}).get("country_code") or ""
        ).strip().upper() or None

        # Pre-warm the tier batch cache at THIS function's radius. Without
        # this, the per-query cascade misses (cache is only populated by the
        # sweep tiers, typically 25/50/75 km), every miss triggers a fresh
        # BrightData /scrape, and on cache miss we paid ~60-90s × N keywords.
        # Run-20260511T114439Z saw ~45 wasted /trigger calls (all HTTP 400
        # before this fix) for the post-sweep discover_spatial_pois pass.
        try:
            self._prefetch_brightdata_tier_batch(
                tier_radius_km=float(radius_km),
                queries=list(resolved_queries),
                anchor_lat=float(latitude),
                anchor_lon=float(longitude),
                plan_country_iso2=spatial_country_iso2,
                discovery_plan=resolved_plan,
            )
        except Exception as exc:
            logger.warning(
                "discover_spatial_pois BrightData prefetch failed (radius=%.0fkm): %s — "
                "falling through to per-query cascade.",
                float(radius_km), exc,
            )

        for query in resolved_queries:
            evidence_query = f"{query} within {radius_km:.0f} km of {latitude:.6f},{longitude:.6f}"
            provider_result = self._search_selected_maps_provider(
                anchor_lat=latitude,
                anchor_lon=longitude,
                radius_km=radius_km,
                query=query,
                subregion="",
                discovery_plan=resolved_plan,
                country_code=spatial_country_iso2,
                limit=20,
                testing_mode=testing_mode,
            )
            normalized_candidates = list(provider_result.get("normalized_candidates", []))
            web_search = provider_result.get("web_search", {})
            provider_status = str(provider_result.get("status", "unknown"))
            provider_name = str(provider_result.get("provider", selected_provider.get("provider", "unknown")))
            if not web_search:
                web_search = self._search_web_with_fallback(evidence_query, testing_mode=testing_mode)
            query_summaries.append(
                {
                    "query": query,
                    "candidate_count": len(normalized_candidates),
                    "provider": provider_name,
                    "provider_status": provider_status,
                    "message": provider_result.get("message") or web_search.get("message"),
                    "poi_provider": provider_name,
                    "poi_provider_status": provider_status,
                    "poi_provider_message": provider_result.get("message"),
                    "web_search_provider": web_search.get("provider", self.web_search_provider.provider_name),
                    "web_search_status": web_search.get("status", "unknown"),
                    "web_search_message": web_search.get("message"),
                    "web_search_primary_provider": web_search.get("primary_provider"),
                    "web_search_primary_status": web_search.get("primary_status"),
                    "web_search_primary_message": web_search.get("primary_message"),
                    "web_search_fallback_provider": web_search.get("fallback_provider"),
                    "provider_attempts": provider_result.get("provider_attempts", []),
                }
            )
            for candidate in normalized_candidates:
                dedupe_key = self._discovery_dedupe_key(candidate)
                current = discovered_by_key.get(dedupe_key)
                if current is None:
                    discovered_by_key[dedupe_key] = dict(candidate)
                    continue
                merged_queries = list(current.get("matched_queries", []))
                if query not in merged_queries:
                    merged_queries.append(query)
                current["matched_queries"] = merged_queries

        if not discovered_by_key and allow_inventory_fallback:
            if not _inventory_in_region:
                coverage_name = (_inventory_data.get("coverage_region") or {}).get("name", "declared coverage area")
                logger.warning(
                    "Inventory coverage region (%s) does not include anchor lat=%.4f lon=%.4f. "
                    "Skipping inventory fallback to avoid cross-region data leakage.",
                    coverage_name,
                    float(latitude),
                    float(longitude),
                )
            else:
                inventory_used = True
            for query in resolved_queries if _inventory_in_region else []:
                result = self.spatial_query(
                    latitude=latitude,
                    longitude=longitude,
                    radius_km=radius_km,
                    query=query,
                    inventory_path=resolved_inventory_path,
                )
                for summary in query_summaries:
                    if summary.get("query") == query:
                        summary["fallback_provider"] = "feedstock_inventory"
                        summary["fallback_status"] = "used"
                        summary["fallback_message"] = "Client inventory fallback supplied the nearby candidates for this query."
                        summary["candidate_count"] = int(result.get("candidate_count", 0))
                        summary["web_search_provider"] = result.get("web_search", {}).get("provider", self.web_search_provider.provider_name)
                        summary["web_search_status"] = result.get("web_search", {}).get("status", "unknown")
                        summary["web_search_message"] = result.get("web_search", {}).get("message")
                        summary["web_search_primary_provider"] = result.get("web_search", {}).get("primary_provider")
                        summary["web_search_primary_status"] = result.get("web_search", {}).get("primary_status")
                        summary["web_search_primary_message"] = result.get("web_search", {}).get("primary_message")
                        summary["web_search_fallback_provider"] = result.get("web_search", {}).get("fallback_provider")
                        summary["provider_status"] = self._query_summary_status(
                            poi_status="ok",
                            web_status=str(result.get("web_search", {}).get("status", "unknown")),
                        )
                        summary["message"] = result.get("web_search", {}).get("message") or summary.get("message")
                for candidate in result.get("candidates", []):
                    target = target_for_query(resolved_plan, query)
                    dedupe_key = self._discovery_dedupe_key(candidate)
                    current = discovered_by_key.get(dedupe_key)
                    if current is None:
                        discovered_by_key[dedupe_key] = {
                            **candidate,
                            "category": str(candidate.get("category") or target.get("optimizer_category") or "other_waste"),
                            "feedstock": str(candidate.get("feedstock") or target.get("reference_feedstock") or ""),
                            "thermo_role": str(target.get("thermo_role", "")),
                            "matched_target_id": str(target.get("target_id", "")),
                            "provider": "feedstock_inventory",
                            "matched_queries": [query],
                        }
                        continue
                    merged_queries = list(current.get("matched_queries", []))
                    if query not in merged_queries:
                        merged_queries.append(query)
                    current["matched_queries"] = merged_queries
                    existing_terms = set(current.get("matched_terms", []))
                    existing_terms.update(candidate.get("matched_terms", []))
                    current["matched_terms"] = sorted(existing_terms)
                    current["match_score"] = max(
                        int(current.get("match_score", 0)),
                        int(candidate.get("match_score", 0)),
                    )

        discovered_sites = sorted(
            discovered_by_key.values(),
            key=lambda item: (
                float(item.get("distance_km", 0.0) or 0.0),
                -len(list(item.get("matched_queries", []))),
                -float(item.get("volume_tpd", 0.0) or 0.0),
                str(item.get("name", "")),
            ),
        )
        counts_by_category: dict[str, int] = {}
        for site in discovered_sites:
            category = str(site.get("category", "unknown")).strip().lower() or "unknown"
            counts_by_category[category] = counts_by_category.get(category, 0) + 1

        web_statuses = [str(item.get("web_search_status", "idle")) for item in query_summaries]
        web_messages = [str(item.get("web_search_message", "")).strip() for item in query_summaries if str(item.get("web_search_message", "")).strip()]
        fallback_providers = [
            str(item.get("web_search_fallback_provider", "")).strip()
            for item in query_summaries
            if str(item.get("web_search_fallback_provider", "")).strip()
        ]
        if any(status in {"error", "failed"} for status in web_statuses):
            overall_web_status = "error"
        elif any(status in {"degraded", "unavailable"} for status in web_statuses):
            overall_web_status = "degraded"
        elif any(status in {"ok", "empty"} for status in web_statuses):
            overall_web_status = "ok"
        else:
            overall_web_status = "idle"

        return {
            "status": "ok" if discovered_sites else "empty",
            "anchor_site": {
                "lat": float(latitude),
                "lon": float(longitude),
            },
            "radius_km": float(radius_km),
            "target_bbox": bbox,
            "discovery_plan": resolved_plan,
            "queries": resolved_queries,
            "inventory_path": str(resolved_inventory_path),
            "provider": selected_provider,
            "provider_health": self._provider_health_snapshot(),
            "graph_preflight": {
                "expected_backend": "provider_sweep",
                "fallback_backend": "feedstock_inventory" if allow_inventory_fallback else "synthetic_fallback",
                "status": "ready" if resolved_queries else "warning",
                "reason": "SiteScout will sweep live providers before inventory or synthetic fallback.",
            },
            "inventory_fallback_used": inventory_used,
            "web_search": {
                "primary_provider": self.web_search_provider.provider_name,
                "primary_availability": self.web_search_provider.availability().to_dict(),
                "status": overall_web_status,
                "message": web_messages[0] if web_messages else "",
                "fallback_provider": fallback_providers[0] if fallback_providers else None,
            },
            "counts": {
                "total_sites": int(len(discovered_sites)),
                "by_category": counts_by_category,
            },
            "query_summaries": query_summaries,
            "sites": discovered_sites,
        }

    @staticmethod
    def _default_subregions(anchor_lat: float, anchor_lon: float) -> list[str]:
        del anchor_lat, anchor_lon
        return list(_DEFAULT_SUBREGIONS)

    def _deterministic_qualification(self, listing: dict[str, Any]) -> QualifiedDiscoveryCandidate:
        category = str(listing.get("category", "unknown")).strip().lower() or "unknown"
        query_terms = " ".join(str(value) for value in listing.get("matched_queries", []))
        volume_tpd = float(listing.get("volume_tpd", 0.0) or 0.0)
        # Phase 17.4 — NO hardcoded category-prior tonnage. If the listing
        # carries a real `volume_tpd` from inventory, keep it; otherwise
        # return None and let the registry show `tonnage_source =
        # no_info_extracted` so the AI's lack of citation is auditable.
        if volume_tpd > 0:
            tons_monthly: float | None = round(volume_tpd * 30.0, 1)
            tonnage_source = "inventory_volume_tpd"
        else:
            tons_monthly = None
            tonnage_source = "no_info_extracted"
        relevance = 0.92 if category == "pome" else 0.85 if category == "poultry" else 0.58 if "processing" in query_terms else 0.42
        treatability = "high" if category in {"pome", "poultry"} else "medium"
        handling = "high" if category == "pome" else "medium" if category == "poultry" else "medium"
        priority = "high" if relevance >= 0.8 else "medium" if relevance >= 0.55 else "low"
        confidence = 0.78 if volume_tpd > 0 else 0.55
        return QualifiedDiscoveryCandidate(
            company_name=str(listing.get("name", "Unknown candidate")).strip() or "Unknown candidate",
            category=category,
            estimated_waste_tons_monthly=tons_monthly,
            tonnage_source=tonnage_source,
            tonnage_citation=None,
            waste_relevance_score=relevance,
            treatability=treatability,
            handling_difficulty=handling,
            contact_priority=priority,
            confidence_score=confidence,
            reasoning=(
                f"Deterministic qualification based on category='{category}', "
                f"matched queries={list(listing.get('matched_queries', []))}, volume_tpd={volume_tpd:.1f}."
            ),
        )

    def _apply_rag_query_expansion(
        self, resolved_plan: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Phase 2 (G-03 / G-04) — invoke the RAG-grounded QueryExpander.

        Returns `(rag_status, expanded_plan)`. Both objects are always returned;
        on any error path the rag_status carries `ingest_status: "degraded"`
        with a populated `degradation` reason and the plan is returned
        unchanged. Never raises — the sweep must continue even when RAG fails.
        """
        try:
            from src.agentic_layer.rag_knowledge_base import CorporateKnowledgeBase

            kb = CorporateKnowledgeBase()
            rag_status = kb.get_rag_status()
        except Exception as exc:
            logger.warning("Phase-2: failed to initialize RAG knowledge base: %s", exc)
            rag_status = {
                "sources": [],
                "doc_count": 0,
                "embedding_model": os.getenv(
                    "WTB_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
                ),
                "index_hash": None,
                "ingested_at": None,
                "ingest_status": "degraded",
                "degradation": f"knowledge base initialization failed: {exc}",
                "mode": "auto",
            }
            return rag_status, resolved_plan

        try:
            llm = self.llm or self._ensure_llm()
        except Exception as exc:
            logger.info("Phase-2 query expander: LLM unavailable (%s); RAG-only mode.", exc)
            llm = None

        try:
            expander = QueryExpander(kb=kb if rag_status.get("ingest_status") == "ok" else None, llm=llm)
            expanded_plan = expander.expand_plan(resolved_plan)
        except Exception as exc:
            logger.warning("Phase-2 query expander failed: %s; falling back to deterministic plan.", exc)
            expanded_plan = resolved_plan

        return rag_status, expanded_plan

    def sweep_multi_anchor(
        self,
        *,
        anchors: list[dict[str, Any]],
        max_workers: int | None = None,
        common_kwargs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Phase 4 (G-08) — cross-target concurrency primitive.

        Runs `build_maps_candidate_registry` for every anchor in `anchors` in
        parallel using a thread pool. Each anchor gets its own run directory
        and an isolated provider quota counter — one anchor's failure does NOT
        poison the others.

        Each entry in `anchors` is a dict with at least:
          • `run_dir`        : Path | str — anchor-scoped output directory
          • `run_ref`        : str
          • `anchor_lat`     : float
          • `anchor_lon`     : float
          • `radius_km`      : float (optional; falls back to common_kwargs)
          • plus any optional kwargs accepted by `build_maps_candidate_registry`

        `common_kwargs` are merged into every anchor's call (anchor-specific
        keys win). Useful for shared `tier_schedule_km`, `discovery_plan`, etc.

        Returns a dict:
          {
            "anchor_count":    int,
            "succeeded_count": int,
            "failed_count":    int,
            "results": [
              { "run_ref": "...", "status": "completed|degraded|failed",
                "registry": {…}, "error": str | None },
              …
            ]
          }
        """
        common = dict(common_kwargs or {})
        max_workers = max(1, int(max_workers or min(4, max(1, len(anchors)))))
        results: list[dict[str, Any]] = []

        def _run_one(payload: dict[str, Any]) -> dict[str, Any]:
            merged = {**common, **payload}
            run_ref = str(merged.get("run_ref") or "")
            try:
                registry = self.build_maps_candidate_registry(**merged)
                return {
                    "run_ref": run_ref,
                    "status": str(registry.get("status") or "unknown"),
                    "registry": registry,
                    "error": None,
                }
            except CognitiveProviderError as cpe:
                logger.error(
                    "sweep_multi_anchor: cognitive failure for run_ref=%s — %s", run_ref, cpe,
                )
                return {
                    "run_ref": run_ref,
                    "status": "failed",
                    "registry": None,
                    "error": f"COGNITIVE_API_UNAVAILABLE: {cpe}",
                }
            except Exception as exc:  # pragma: no cover — defensive
                logger.error("sweep_multi_anchor: anchor %s failed: %s", run_ref, exc)
                return {
                    "run_ref": run_ref,
                    "status": "failed",
                    "registry": None,
                    "error": str(exc),
                }

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(_run_one, anchor) for anchor in anchors]
            for future in concurrent.futures.as_completed(futures):
                results.append(future.result())

        # Sort results by input order (consumers expect deterministic ordering)
        run_ref_order = {str(a.get("run_ref")): idx for idx, a in enumerate(anchors)}
        results.sort(key=lambda r: run_ref_order.get(r["run_ref"], len(anchors)))

        succeeded = sum(1 for r in results if r["status"] not in {"failed", "unknown"})
        failed = sum(1 for r in results if r["status"] == "failed")
        return {
            "anchor_count": len(anchors),
            "succeeded_count": succeeded,
            "failed_count": failed,
            "results": results,
        }

    @staticmethod
    def _is_cognitive_failure(exc: Exception) -> bool:
        """Return True if exc is an auth or quota error that means all LLM providers are dead."""
        return sitescout_helpers.is_cognitive_failure(exc)

    @staticmethod
    def _resolve_strict_zero_quota_categories() -> set[str]:
        """P6 — categories with ``quota=0`` under ``quota_strategy='strict'``
        (see ``sitescout_helpers.resolve_strict_zero_quota_categories``)."""
        return sitescout_helpers.resolve_strict_zero_quota_categories()

    @classmethod
    def _filter_strict_zero_quota(
        cls,
        candidates_with_context: list[tuple[str, str, dict[str, Any], str]],
    ) -> tuple[list[tuple[str, str, dict[str, Any], str]], int]:
        """P6 + P9.A1 — drop candidates whose category sits at ``quota=0`` under the
        strict quota strategy (see ``sitescout_helpers.filter_strict_zero_quota``).
        ``zero_cats`` is resolved via ``cls`` to preserve class-level dispatch."""
        return sitescout_helpers.filter_strict_zero_quota(
            candidates_with_context, zero_cats=cls._resolve_strict_zero_quota_categories()
        )

    @staticmethod
    def _is_transient_tpm_failure(exc: Exception) -> bool:
        """P6 — True for a *transient* 429 (TPM exhausted) safe to retry
        (see ``sitescout_helpers.is_transient_tpm_failure``)."""
        return sitescout_helpers.is_transient_tpm_failure(exc)

    def _qualify_candidate(
        self,
        listing: dict[str, Any],
        *,
        prefer_deterministic: bool = False,
        web_evidence: str | None = None,
        source_type: str = "unknown",
        regional_context: str | None = None,
    ) -> tuple[QualifiedDiscoveryCandidate, str, str | None]:
        if prefer_deterministic:
            fallback = self._deterministic_qualification(listing)
            return fallback, "deterministic_fallback", None
        try:
            llm = self._ensure_llm()
            # Fall back to run-scoped regional context if caller didn't provide one.
            # This is set by build_maps_candidate_registry from the fetched regional
            # Wiki profile so every per-candidate LLM call gets regional benchmarks.
            if regional_context is None:
                regional_context = getattr(self, "_run_regional_context", None)
            # Prompt caching: build the system + user messages directly
            # instead of going through ``ChatPromptTemplate`` so we can
            # mark the constant system rubric as cacheable. Per-candidate
            # qualification fires ~75× per run with the same system text,
            # so this is the highest-frequency SiteScout cache target.
            _PER_CANDIDATE_SYSTEM = (
                "You are a Senior Biogeochemical Sourcing Architect and Siting Analyst specializing in Anaerobic Digestion (AD) feedstock selection.\n"
                "Your objective is to evaluate a single candidate facility and its web/map evidence to determine its suitability and feedstock potential for supplying a biomethane plant.\n\n"
                "═══════════════════════════════════════════════════════════════\n"
                "  ANAEROBIC DIGESTION BIOGEOCHEMICAL REFERENCE\n"
                "═══════════════════════════════════════════════════════════════\n"
                "Evaluate biochemical properties based on feedstock characteristics:\n"
                " - POME: BMP 280-320 Nm³/t VS | C:N 15-20 | Inhibitors: Phenolics (requires pre-treatment)\n"
                " - Poultry litter: BMP 200-240 Nm³/t VS | C:N 6-8 | Inhibitors: NH₃ ammonia (requires dilution/co-digestion)\n"
                " - Food waste: BMP 300-450 Nm³/t VS | C:N 14-18 | Inhibitors: Salt/fat overload (requires OLR/HRT monitoring)\n"
                " - HoReCa (FOG): BMP 550-650 Nm³/t VS | C:N 25-30 | Extremely stable, ideal co-substrate\n"
                " - Dairy effluent: BMP 150-200 Nm³/t VS | C:N 8-12 | Inhibitors: Seasonal antibiotics\n"
                " - Slaughterhouse: BMP 200-280 Nm³/t VS | C:N 3-5 | Inhibitors: High NH₃; strict pH control needed\n"
                " - Rubber effluent: BMP 180-220 Nm³/t VS | C:N 35-40 | Ammonia-tolerant\n"
                " - Rice husk: BMP 80-120 Nm³/t VS | C:N 40-80 | Low biodegradability\n"
                " - Cassava starch: BMP 250-350 Nm³/t VS | C:N 20-25 | Inhibitors: CN⁻ cyanide from fresh peel\n"
                "───────────────────────────────────────────────────────────────\n"
                "OLR limit (CSTR): ≤ 4 kg VS/m³/day | HRT optimum: 20-30 days | pH optimum: 6.8-7.4\n\n"
                "═══════════════════════════════════════════════════════════════\n"
                "  CONFIDENCE SCORE METRIC CALIBRATION\n"
                "═══════════════════════════════════════════════════════════════\n"
                "  - 0.90 to 1.00 (HIGH): Sourced from explicit numerical values in candidate's web evidence.\n"
                "  - 0.70 to 0.89 (MEDIUM): Inferred via candidate's industry code (NACE) and verified scale cues.\n"
                "  - 0.40 to 0.69 (LOW): Scaled estimates derived from listing rating, reviews, or basic regional heuristics.\n"
                "  - <0.40 (UNCERTAIN): Highly speculative or missing basic locality cues.\n\n"
                "Generate structured assessments only. Format reasoning as a detailed McKinsey-style Executive Brief."
            )
            _regional_ctx_block = (
                f"\n\n═══════════════════════════════════════════════════════════════\n"
                f"  REGIONAL INTELLIGENCE (from Platform Wiki)\n"
                f"═══════════════════════════════════════════════════════════════\n"
                f"{regional_context}\n"
                f"Use the above regional benchmarks to calibrate your tonnage estimate and confidence score.\n"
            ) if regional_context else ""
            user_text = (
                f"Candidate listing:\n{json.dumps(listing, ensure_ascii=True, default=str)}\n\n"
                f"Web evidence for this company:\n"
                f"{web_evidence or 'No web evidence found, using regional heuristic baseline'}"
                f"{_regional_ctx_block}\n\n"
                "Score this candidate for waste-to-biomethane sourcing around an anchored industrial plant.\n\n"
                "═══════════════════════════════════════════════════════════════\n"
                "  TONNAGE EXTRACTION & CONVERSION LADDER (in t/month)\n"
                "═══════════════════════════════════════════════════════════════\n"
                "Choose the first applicable method in this preference order:\n"
                "  1. CITED — number explicitly in web_evidence (e.g. '1,200 t FFB/day', '500 birds/day', '25 t/h capacity'). Convert to t/month:\n"
                "        • t/day × 30      → t/month\n"
                "        • t/hour × 24 × 30 → t/month (assumes continuous operation)\n"
                "        • birds/day × 0.12 kg/bird/day × 30 / 1000 → t/month manure\n"
                "     Set `tonnage_source = web_evidence_cited` and put the verbatim snippet (≤ 120 chars) in `tonnage_citation`.\n\n"
                "  2. INDUSTRY-CODE INFERRED — when no number is cited but the listing's industry code (NACE) + visible scale cues (review count, photos, claimed status, etc.) allow an order-of-magnitude estimate:\n"
                "        • Palm oil mill: typical capacity 30-90 t FFB/hr → 13,000-40,000 t POME/month\n"
                "        • Rubber processing: typical → 200-2,000 t latex effluent/month\n"
                "        • Poultry farm: scale by review_count (≤10=small ~50, 10-50=medium ~250, >50=large ~1,500 t manure/month)\n"
                "        • Rice mill: typical → 100-2,000 t husk/month\n"
                "     Set `tonnage_source = industry_code_inferred` and put a 1-line rationale in `tonnage_citation`.\n\n"
                "  3. SCALED ESTIMATE — neither 1 nor 2 applies, scale using listing metrics (rating, reviews, claimed status).\n"
                "     Set `tonnage_source = scaled_estimate` and put scale logic in `tonnage_citation`.\n\n"
                "═══════════════════════════════════════════════════════════════\n"
                "  REASONING STRUCTURE CONSTRAINTS\n"
                "═══════════════════════════════════════════════════════════════\n"
                "Provide reasoning containing exactly these three sections:\n"
                "**Evidence:** Factual findings from web or map data. If none, state: 'No web evidence found, using regional heuristic baseline.'\n"
                "**Biochemical Assessment:** Explicitly evaluate: 1. Moisture content, 2. C:N ratio, 3. Primary inhibitors (NH3, phenolics, salt, cyanide), 4. Pre-treatment and co-digestion potential based on the AD Biochemical reference.\n"
                "**Conclusion:** Final justification of estimated tonnage, confidence score calibration level, and contact priority (high/medium/low based on volume and contract readiness).\n\n"
                "H2.C — Self-grade the tonnage support. Set `tonnage_support` to:\n"
                "  - 'strong'  if you cited a specific tonnage figure from the web evidence\n"
                "  - 'weak'    if you inferred it from scale cues or industry category baseline\n"
                "  - 'uncited' if you had to rely on a general scaled estimate or fallback baseline."
            )
            structured = llm.with_structured_output(QualifiedDiscoveryCandidate)
            result = structured.invoke([
                cached_system_message(_PER_CANDIDATE_SYSTEM),
                HumanMessage(content=user_text),
            ])
            # H2.C — Self-RAG IsSup demotion: when the LLM self-grades the
            # cited tonnage as 'weak' or 'uncited', refuse to keep the
            # Tier-1 claim. This catches the failure mode "LLM emitted a
            # number that looked cited but wasn't". The specialist hook
            # below then re-runs to give the candidate a properly tiered
            # estimate.
            result = self._apply_h2c_support_demotion(result)
            # G3 — Specialist post-LLM hook (W19+).
            # When the LLM punted ("no_info_extracted") or returned an
            # uncited scaled estimate, route the candidate to the matching
            # specialist agent. The specialist may override with a sourced,
            # citation-backed estimate (Tier-1 web_evidence_cited or
            # public_registry_lookup or scaled_estimate w/ factor citation).
            try:
                result = self._apply_specialist_override(
                    result=result,
                    listing=listing,
                    web_evidence=web_evidence,
                )
            except Exception as spec_exc:  # noqa: BLE001
                logger.debug(
                    "Specialist override skipped for candidate %s: %s",
                    listing.get("name") or listing.get("title"),
                    spec_exc,
                )
            provider_event = read_provider_status() or {}
            provider = str(provider_event.get("provider", "")).strip().lower()
            fallback_provider = str(provider_event.get("fallback_provider", "")).strip().lower()
            status = str(provider_event.get("status", "")).strip().lower()
            if provider == "openai":
                scoring_mode = "openai_fallback"
            elif provider == "ollama":
                scoring_mode = "ollama_local"
            elif provider == "claude" and fallback_provider == "openai" and status == "warning":
                scoring_mode = "openai_fallback"
            else:
                scoring_mode = "claude"
            return result, scoring_mode, None
        except Exception as exc:
            if self._is_cognitive_failure(exc):
                raise CognitiveProviderError(
                    f"LLM provider auth/quota failure in _qualify_candidate: {exc}"
                ) from exc
            # P6 — Transient TPM 429: fail SOFT for this one candidate so
            # the rest of the batch still gets qualified. Set the env
            # var ``WTB_SITESCOUT_FAIL_SOFT_ON_TPM=false`` to restore
            # legacy "abort on first 429" behaviour.
            fail_soft_on_tpm = configure_env_bool("WTB_SITESCOUT_FAIL_SOFT_ON_TPM", True)
            if fail_soft_on_tpm and self._is_transient_tpm_failure(exc):
                logger.warning(
                    "SiteScout: transient TPM 429 for candidate %r — "
                    "marking as no_info_extracted and continuing. (%s)",
                    listing.get("name") or listing.get("title"),
                    exc,
                )
                fallback = self._deterministic_qualification(listing)
                # Stamp the fallback so downstream telemetry can count
                # how many candidates fell back due to TPM pressure.
                try:
                    fallback = fallback.model_copy(update={
                        "tonnage_source": "no_info_extracted",
                        "reasoning": (
                            (fallback.reasoning or "")
                            + " [P6 fail-soft: transient TPM 429]"
                        ).strip(),
                    })
                except Exception:  # noqa: BLE001
                    pass
                return fallback, "deterministic_fallback_tpm", str(exc)
            # Phase 17.10-D — strict mode (WTB_SITESCOUT_FAIL_OPEN=false,
            # default) refuses to silently substitute a deterministic
            # qualification for an LLM error. Set FAIL_OPEN=true for the
            # legacy fail-soft behavior in operational emergencies.
            fail_open = configure_env_bool("WTB_SITESCOUT_FAIL_OPEN", False)
            if not fail_open:
                raise CognitiveProviderError(
                    f"LLM provider failure in _qualify_candidate and "
                    f"WTB_SITESCOUT_FAIL_OPEN=false: {exc}"
                ) from exc
            fallback = self._deterministic_qualification(listing)
            return fallback, "deterministic_fallback", str(exc)

    def _apply_specialist_override(
        self,
        *,
        result: "QualifiedDiscoveryCandidate",
        listing: dict[str, Any],
        web_evidence: str | None,
    ) -> "QualifiedDiscoveryCandidate":
        """G3 — Post-LLM specialist hook.

        When the LLM's tonnage_source is `no_info_extracted` or
        `scaled_estimate`, route to the matching specialist agent. The
        specialist may override with a citation-backed estimate from
        a higher tier (web_evidence_cited / public_registry_lookup /
        scaled_estimate with a sourced factor block).

        Specialists never override `inventory_volume_tpd` (Client's
        curated data) or `web_evidence_cited` set by the LLM (the LLM
        has more context to interpret the evidence than the specialist's
        regex). This preserves the strongest tiers.
        """
        from src.agentic_layer.specialists import (  # local import — avoid cycles
            get_specialist_for,
            TonnageTier,
        )

        if result is None:
            return result
        # Don't touch tiers already resolved with stronger provenance.
        if result.tonnage_source in (
            TonnageTier.INVENTORY_VOLUME_TPD.value,
            TonnageTier.WEB_EVIDENCE_CITED.value,
        ):
            # Even when LLM/inventory wins, we still want the verified
            # entity persisted in the KG for the next run's seed-on-load.
            self._kg_persist_candidate(result=result, listing=listing)
            return result

        category = (result.category or "").strip().lower()
        specialist = get_specialist_for(category)
        if specialist is None:
            return result

        # H2.B — Seed-on-load: consult the persistent entity capacity KG
        # first. If a previous run verified this operator at a higher tier,
        # use that record rather than re-running the registry fan-out.
        kg_upgraded = self._maybe_apply_kg_seed(
            result=result, listing=listing,
        )
        if kg_upgraded is not None:
            self._kg_persist_candidate(result=kg_upgraded, listing=listing)
            return kg_upgraded

        # H1 — short-circuit on a structured evidence verdict. When the
        # H1 enrichment pipeline encoded an explicit-tonnage or
        # capacity-proxy verdict into the blob, lift the candidate to
        # Tier-1 (web_evidence_cited) directly. The specialist's factor
        # scaling is the safety net of last resort; it should not run
        # when the evidence has already produced a sourced number.
        h1_upgraded = self._maybe_apply_h1_verdict(
            result=result,
            listing=listing,
            web_evidence=web_evidence,
            specialist=specialist,
        )
        if h1_upgraded is not None:
            self._kg_persist_candidate(result=h1_upgraded, listing=listing)
            return h1_upgraded

        # Coerce web_evidence string → list-of-dicts compatible with the
        # specialist's evidence regex helper. The LLM call uses a flat
        # text blob; specialists work with structured evidence items.
        evidence_items: list[dict[str, Any]] = []
        if isinstance(web_evidence, str) and web_evidence.strip():
            evidence_items = [
                {"source": "qualify_inline_blob", "snippet": web_evidence, "url": None}
            ]
        elif isinstance(web_evidence, list):
            evidence_items = web_evidence

        verdict = specialist.estimate_tonnage(
            candidate=listing,
            evidence_items=evidence_items,
            llm_verdict=result.model_dump() if hasattr(result, "model_dump") else None,
        )

        # Only override if the specialist actually produced a number.
        if verdict.estimated_t_per_month is None:
            return result

        # Build updated candidate with specialist verdict.
        updates: dict[str, Any] = {
            "estimated_waste_tons_monthly": float(verdict.estimated_t_per_month),
            "tonnage_source": verdict.tier.value,
            "tonnage_citation": verdict.citation,
            "specialist_audit": verdict.to_audit_dict(),
        }
        # Confidence reconciliation: the specialist's floor lifts the LLM's
        # confidence when the LLM was uncertain. Don't lower an already-high
        # LLM confidence.
        if (result.confidence_score or 0.0) < verdict.confidence:
            updates["confidence_score"] = float(verdict.confidence)

        # P8 — when the specialist produced a rich McKinsey-style brief,
        # use it verbatim (it carries the KG-prior + evidence + factor
        # provenance trail). Fall back to the legacy "[Specialist
        # override: tier=…]" tag-append only when the verdict didn't
        # ship a reasoning string.
        verdict_reasoning = (getattr(verdict, "reasoning", "") or "").strip()
        if verdict_reasoning:
            audit_tag = (
                f"\n\n_[Audit: tier={verdict.tier.value} · "
                f"method={verdict.method_detail} · "
                f"confidence={verdict.confidence:.2f}]_"
            )
            updates["reasoning"] = verdict_reasoning + audit_tag
        else:
            updates["reasoning"] = (
                f"{result.reasoning} [Specialist override: tier={verdict.tier.value}, "
                f"method={verdict.method_detail}]"
            )

        updated = result.model_copy(update=updates)
        self._kg_persist_candidate(result=updated, listing=listing)
        return updated

    def _apply_h2c_support_demotion(
        self, result: "QualifiedDiscoveryCandidate",
    ) -> "QualifiedDiscoveryCandidate":
        """H2.C — Self-RAG IsSup demotion.

        When the LLM emitted `tonnage_source = web_evidence_cited` but
        self-graded `tonnage_support` as `weak` or `uncited`, downgrade
        the tier so the downstream specialist hook re-runs and the
        candidate doesn't claim Tier-1 with no real backing.

        Default `tonnage_support = "strong"` preserves the legacy
        behaviour for runs that haven't yet been re-graded.
        """
        if result is None:
            return result
        support = (getattr(result, "tonnage_support", "strong") or "strong").lower()
        if support == "strong":
            return result

        # Demote Tier-1 claims when self-grade says they're not strong.
        if result.tonnage_source == "web_evidence_cited":
            new_tier = "scaled_estimate" if support == "weak" else "no_info_extracted"
            updates = {
                "tonnage_source": new_tier,
                "reasoning": (
                    f"{result.reasoning} "
                    f"[H2.C demotion: tonnage_support='{support}' "
                    f"→ tier downgraded to {new_tier}]"
                ),
            }
            # If it's now no_info_extracted, also null the tonnage —
            # the specialist hook will repopulate from registries / factors.
            if support == "uncited":
                updates["estimated_waste_tons_monthly"] = None
                updates["tonnage_citation"] = None
            return result.model_copy(update=updates)
        return result

    @staticmethod
    def _listing_universal_ids(listing: dict[str, Any]) -> dict[str, str | None]:
        """P4 — gather any universal IDs carried on the candidate listing.

        Tolerates the different shapes upstream providers use:
          - top-level keys (`wikidata_qid`, `qid`, `lei`, `opencorporates_id`)
          - nested `universal_ids` dict
          - nested `kg_seed.universal_ids` dict (when the discovery plan
            already attached a prior-run seed dossier)

        Returns a dict keyed by canonical field name with `None` values
        when missing — never raises.
        """
        ids: dict[str, str | None] = {
            "wikidata_qid": None,
            "opencorporates_id": None,
            "gleif_lei": None,
            "ror_id": None,
        }

        def _pick(value: Any) -> str | None:
            return str(value).strip() if isinstance(value, str) and value.strip() else None

        if not isinstance(listing, dict):
            return ids

        # Top-level shorthand keys.
        ids["wikidata_qid"] = (
            _pick(listing.get("wikidata_qid")) or _pick(listing.get("qid"))
        )
        ids["opencorporates_id"] = (
            _pick(listing.get("opencorporates_id")) or _pick(listing.get("oc_id"))
        )
        ids["gleif_lei"] = _pick(listing.get("gleif_lei")) or _pick(listing.get("lei"))
        ids["ror_id"] = _pick(listing.get("ror_id"))

        # Nested `universal_ids` block.
        nested = listing.get("universal_ids")
        if isinstance(nested, dict):
            ids["wikidata_qid"] = ids["wikidata_qid"] or _pick(nested.get("wikidata_qid"))
            ids["opencorporates_id"] = ids["opencorporates_id"] or _pick(
                nested.get("opencorporates_id")
            )
            ids["gleif_lei"] = ids["gleif_lei"] or _pick(nested.get("gleif_lei"))
            ids["ror_id"] = ids["ror_id"] or _pick(nested.get("ror_id"))

        # Discovery-plan seed dossier passthrough.
        kg_seed = listing.get("kg_seed")
        if isinstance(kg_seed, dict):
            seed_ids = kg_seed.get("universal_ids")
            if isinstance(seed_ids, dict):
                ids["wikidata_qid"] = ids["wikidata_qid"] or _pick(
                    seed_ids.get("wikidata_qid")
                )
                ids["opencorporates_id"] = ids["opencorporates_id"] or _pick(
                    seed_ids.get("opencorporates_id")
                )
                ids["gleif_lei"] = ids["gleif_lei"] or _pick(seed_ids.get("gleif_lei"))
                ids["ror_id"] = ids["ror_id"] or _pick(seed_ids.get("ror_id"))

        return ids

    def _maybe_apply_kg_seed(
        self,
        *,
        result: "QualifiedDiscoveryCandidate",
        listing: dict[str, Any],
    ) -> "QualifiedDiscoveryCandidate | None":
        """H2.B — Consult the persistent entity capacity KG.

        Returns an upgraded candidate when a prior run verified the same
        entity at a higher confidence than what the current path has
        produced. Skipped when `WTB_H2_KG_SEED_ON_LOAD=false`.
        """
        try:
            from src.agentic_layer.env_utils import configure_env_bool
            if not configure_env_bool("WTB_H2_KG_SEED_ON_LOAD", True):
                return None
            from src.agentic_layer.services.entity_capacity_kg import (
                get_entity_capacity_kg,
            )
            from src.agentic_layer.specialists import TonnageTier
        except Exception:
            return None

        try:
            kg = get_entity_capacity_kg()
            record = kg.seed_from_kg(listing)
        except Exception as exc:  # noqa: BLE001
            logger.debug("KG seed lookup failed: %s", exc)
            return None

        # P4 — universal-ID fallback. When the canonical-name lookup misses
        # but the listing carries a Wikidata QID / OpenCorporates ID / LEI
        # (typically attached upstream by the discovery plan's seed
        # dossier, by BrightData structured metadata, or by a prior run's
        # KG persistence), try the cross-country lookup. This is the
        # contextual-inheritance path: the same operator under a different
        # name spelling, H3 cell, or country still seeds.
        if record is None:
            uid_lookup = self._listing_universal_ids(listing)
            if any(uid_lookup.values()):
                try:
                    record = kg.seed_from_universal_id(
                        wikidata_qid=uid_lookup.get("wikidata_qid"),
                        opencorporates_id=uid_lookup.get("opencorporates_id"),
                        gleif_lei=uid_lookup.get("gleif_lei"),
                        ror_id=uid_lookup.get("ror_id"),
                        category=(
                            (result.category or listing.get("category") or "")
                            .strip()
                            .lower()
                            or None
                        ),
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.debug("KG universal-id seed lookup failed: %s", exc)
                    record = None

        if record is None:
            return None

        # Only seed when the KG record carries a stronger tier than the
        # current result. (The 'web_evidence_cited' / 'inventory_volume_tpd'
        # bypass at the top of the override function has already returned
        # in that case, so here we only seed when the result is at
        # no_info_extracted / scaled_estimate / industry_code_inferred.)
        from src.agentic_layer.services.entity_capacity_kg import _TIER_RANK
        new_rank = _TIER_RANK.get(record.tonnage_source, 0)
        current_rank = _TIER_RANK.get(result.tonnage_source, 0)
        if new_rank <= current_rank:
            return None

        audit = {
            "tier": record.tonnage_source,
            "estimated_t_per_month": round(float(record.estimated_t_per_month), 1),
            "confidence": float(record.confidence),
            "citation": record.citation,
            "method_detail": (
                f"h2b_kg_seed_on_load (from run_ref={record.run_ref}, "
                f"first_seen={record.first_seen_utc[:10]})"
            ),
            "inputs": {
                "canonical_name": record.canonical_name,
                "h3_r10_cell": record.h3_r10_cell,
                "kg_sources": list(record.sources),
                "kg_first_seen_utc": record.first_seen_utc,
                "kg_last_seen_utc": record.last_seen_utc,
            },
            "factor_block": {},
            "warnings": [],
        }
        updates = {
            "estimated_waste_tons_monthly": float(record.estimated_t_per_month),
            "tonnage_source": record.tonnage_source,
            "tonnage_citation": record.citation,
            "specialist_audit": audit,
        }
        if (result.confidence_score or 0.0) < record.confidence:
            updates["confidence_score"] = float(record.confidence)
        updates["reasoning"] = (
            f"{result.reasoning} [KG seed-on-load: {record.tonnage_source}, "
            f"canonical={record.canonical_name}, run_ref={record.run_ref}]"
        )
        return result.model_copy(update=updates)

    def _kg_persist_candidate(
        self,
        *,
        result: "QualifiedDiscoveryCandidate",
        listing: dict[str, Any],
    ) -> None:
        """H2.B — Persist a qualified candidate into the entity capacity KG.

        Fire-and-forget: any failure is logged and swallowed so a KG
        outage cannot break qualification.
        """
        try:
            from src.agentic_layer.env_utils import configure_env_bool
            if not configure_env_bool("WTB_H2_KG_PERSIST", True):
                return
            from src.agentic_layer.services.entity_capacity_kg import (
                _canonical_name,
                _candidate_h3_cell,
                get_entity_capacity_kg,
            )
        except Exception:
            return

        t_per_month = result.estimated_waste_tons_monthly
        if t_per_month is None:
            return
        canonical = _canonical_name(listing) or _canonical_name(
            {"company_name": result.company_name}
        )
        if not canonical:
            return
        cell = _candidate_h3_cell(listing) or "no_h3"
        category = (result.category or "").strip().lower() or "unknown"

        sources: list[str] = []
        unified_ids: dict[str, str] = {}
        audit = getattr(result, "specialist_audit", None) or {}
        if isinstance(audit, dict):
            inputs = audit.get("inputs", {}) or {}
            if isinstance(inputs.get("sources"), list):
                sources = [str(s) for s in inputs["sources"]]
            elif isinstance(inputs.get("kg_sources"), list):
                sources = [str(s) for s in inputs["kg_sources"]]
            # S2 — Universal IDs may have flowed in via the registry fan-out
            # (`unified_ids`) or via a KG seed-on-load record (`universal_ids`).
            for key in ("unified_ids", "universal_ids"):
                ids_block = inputs.get(key) if isinstance(inputs, dict) else None
                if isinstance(ids_block, dict):
                    for k, v in ids_block.items():
                        if isinstance(v, str) and v:
                            unified_ids.setdefault(k, v)

        # S2 — Universal Entity Resolver (Level-1.5).
        # When the feature flag is set and the registry hits did not
        # already populate the QID/LEI/OC-ID slots, run the resolver to
        # fill them in. The cascade is opt-in via `WTB_USE_UNIVERSAL_IDS`
        # so it stays TPM-neutral in legacy runs.
        try:
            from src.agentic_layer.services.universal_entity_resolver import (
                get_universal_entity_resolver,
                universal_ids_enabled,
            )
        except Exception:
            universal_ids_enabled = lambda: False  # type: ignore[assignment]
        if universal_ids_enabled() and not unified_ids:
            try:
                resolver = get_universal_entity_resolver()
                id_set = resolver.resolve(
                    canonical_name=result.company_name or canonical,
                    country_iso2=(
                        str(listing.get("country_iso2") or listing.get("country") or "").upper()[:2]
                        or None
                    ),
                    category=category,
                )
                if id_set.wikidata_qid:
                    unified_ids.setdefault("wikidata_qid", id_set.wikidata_qid)
                if id_set.opencorporates_id:
                    unified_ids.setdefault("opencorporates_id", id_set.opencorporates_id)
                if id_set.gleif_lei:
                    unified_ids.setdefault("gleif_lei", id_set.gleif_lei)
                if id_set.ror_id:
                    unified_ids.setdefault("ror_id", id_set.ror_id)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Universal-entity resolver failed: %s", exc)

        try:
            kg = get_entity_capacity_kg()
            kg.upsert(
                canonical_name=canonical,
                h3_r10_cell=cell,
                category=category,
                estimated_t_per_month=float(t_per_month),
                confidence=float(result.confidence_score or 0.5),
                tonnage_source=str(result.tonnage_source or "unknown"),
                citation=(str(result.tonnage_citation) if result.tonnage_citation else None),
                sources=sources,
                run_ref=str(getattr(self, "current_run_ref", "unknown")),
                # S2 — Universal IDs (additive; preserved across upserts).
                wikidata_qid=unified_ids.get("wikidata_qid"),
                opencorporates_id=unified_ids.get("opencorporates_id"),
                gleif_lei=unified_ids.get("gleif_lei"),
                ror_id=unified_ids.get("ror_id"),
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("KG persist failed for %s: %s", canonical, exc)

        # S4.7 — Queue intake. Fire-and-forget enqueue when the
        # candidate carries a disagreement or weak-support signal.
        # Active-learning surface stays opt-in via env flag so legacy
        # MY runs don't accidentally fill the queue.
        try:
            from src.agentic_layer.env_utils import configure_env_bool
            queue_enabled = configure_env_bool("WTB_S4_ACTIVE_LEARNING_QUEUE", False)
        except Exception:
            queue_enabled = False
        if queue_enabled:
            self._maybe_enqueue_for_review(
                result=result, listing=listing,
                canonical=canonical, cell=cell, category=category,
                audit=audit,
            )

    def _maybe_enqueue_for_review(
        self,
        *,
        result: "QualifiedDiscoveryCandidate",
        listing: dict[str, Any],
        canonical: str,
        cell: str,
        category: str,
        audit: dict[str, Any] | None,
    ) -> None:
        """S4.7 — Enqueue a candidate when its provenance is shaky.

        Three triggers:
          1. `tonnage_support` ∈ {'weak', 'uncited'} (set by the H2.C
             IsSup demotion rule).
          2. Registry fan-out flagged `disagreement=True`.
          3. The qualified candidate sits on `industry_code_inferred`
             or below — usually means no Tier-1/Tier-2 path succeeded.
        """
        try:
            from src.agentic_layer.services.active_learning_queue import (
                QueueReason,
                get_active_learning_queue,
            )
        except Exception:
            return

        country_iso2 = (
            str(listing.get("country_iso2") or listing.get("country") or "").upper()[:2]
            or None
        )
        queue = get_active_learning_queue()

        # Trigger 1 — weak / uncited tonnage support.
        support = (getattr(result, "tonnage_support", "strong") or "strong").lower()
        if support in {"weak", "uncited"}:
            try:
                queue.enqueue_weak_support(
                    canonical_name=canonical,
                    h3_r10_cell=cell,
                    category=category,
                    tonnage_support=support,
                    country_iso2=country_iso2,
                    original_citation=result.tonnage_citation,
                    original_t_per_month=result.estimated_waste_tons_monthly,
                )
            except Exception as exc:  # noqa: BLE001
                logger.debug("ActiveLearningQueue weak-support enqueue failed: %s", exc)

        # Trigger 2 — registry fan-out disagreement (surfaced via specialist_audit).
        if isinstance(audit, dict):
            inputs = audit.get("inputs", {}) or {}
            if inputs.get("disagreement") is True:
                try:
                    queue.enqueue(
                        canonical_name=canonical,
                        h3_r10_cell=cell,
                        category=category,
                        country_iso2=country_iso2,
                        reason=QueueReason.REGISTRY_DISAGREEMENT,
                        payload={
                            "sources": list(inputs.get("sources", []) or []),
                            "median_t_per_month": inputs.get("median_t_per_month"),
                            "agreement_count": inputs.get("agreement_count", 0),
                            "unified_ids": dict(inputs.get("unified_ids", {}) or {}),
                        },
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.debug("ActiveLearningQueue disagreement enqueue failed: %s", exc)

    def _maybe_apply_h1_verdict(
        self,
        *,
        result: "QualifiedDiscoveryCandidate",
        listing: dict[str, Any],
        web_evidence: str | None,
        specialist: Any,
    ) -> "QualifiedDiscoveryCandidate | None":
        """H1 — Lift a candidate to Tier-1 when the H1 enrichment pipeline
        encoded a structured verdict into the evidence blob.

        Returns the updated candidate when an upgrade fires, or None to
        signal the legacy specialist factor-scaling path should run.

        - `contains_explicit_tonnage`  → tonnage from regex + citation_url
          → tier=web_evidence_cited, confidence=0.85.
        - `contains_capacity_proxy`    → feed the proxy into the specialist
          via `evidence_items` so the specialist's own factor block runs,
          then promote tier to web_evidence_cited because the source is
          cited. The Tier-1 floor confidence is 0.75.
        """
        from src.agentic_layer.services.evidence_enrichment import parse_structured_verdict
        from src.agentic_layer.specialists import TonnageTier

        if not isinstance(web_evidence, str) or not web_evidence.strip():
            return None
        parsed = parse_structured_verdict(web_evidence)
        if parsed is None:
            return None

        category = (result.category or listing.get("category") or "").strip().lower()

        # Apply per-category constitutional clamping using the specialist's
        # helper so a freak regex hit (e.g. 10× off) can't blow the bound.
        def _clamp(value: float) -> tuple[float, list[str]]:
            return specialist._constitutional_clamp(value)  # noqa: SLF001

        # Path 1 — explicit tonnage extracted directly from the blob/PDF.
        if parsed.grade == "contains_explicit_tonnage" and (parsed.t_per_month or parsed.pdf_t_per_month):
            t_per_month = parsed.pdf_t_per_month or parsed.t_per_month
            assert t_per_month is not None
            clamped, warns = _clamp(float(t_per_month))
            citation = parsed.pdf_citation_url or parsed.citation_url
            method = "h1_pdf_extraction" if parsed.pdf_t_per_month else "h1_evidence_regex"
            audit = {
                "tier": TonnageTier.WEB_EVIDENCE_CITED.value,
                "estimated_t_per_month": round(float(clamped), 1),
                "confidence": 0.85,
                "citation": citation,
                "method_detail": method,
                "inputs": {
                    "h1_grade": parsed.grade,
                    "raw_t_per_month": float(t_per_month),
                    "pdf_page": parsed.pdf_page,
                    "pdf_method": parsed.pdf_method,
                },
                "factor_block": {},
                "warnings": warns,
            }
            updates = {
                "estimated_waste_tons_monthly": float(clamped),
                "tonnage_source": TonnageTier.WEB_EVIDENCE_CITED.value,
                "tonnage_citation": citation,
                "specialist_audit": audit,
            }
            if (result.confidence_score or 0.0) < 0.85:
                updates["confidence_score"] = 0.85
            updates["reasoning"] = (
                f"{result.reasoning} [H1 upgrade: explicit tonnage from "
                f"{method} → {clamped:.0f} t/month]"
            )
            return result.model_copy(update=updates)

        # Path 2 — capacity proxy (FFB t/hr, bird count, etc.). Apply the
        # specialist's factor block inline against the H1 proxy. This
        # bypasses `specialist.estimate_tonnage` (which would re-read the
        # corpus default operator proxy and ignore our injected value)
        # and keeps the math transparent in the audit trail.
        if parsed.grade == "contains_capacity_proxy":
            t_per_month, method_detail, inputs = self._h1_apply_factor_to_proxy(
                specialist=specialist,
                category=category,
                parsed=parsed,
            )
            if t_per_month is None:
                return None
            clamped, warns = _clamp(t_per_month)
            citation = parsed.citation_url
            audit = {
                "tier": TonnageTier.WEB_EVIDENCE_CITED.value,
                "estimated_t_per_month": round(float(clamped), 1),
                "confidence": 0.78,
                "citation": citation,
                "method_detail": f"h1_capacity_proxy → {method_detail}",
                "inputs": {
                    "h1_grade": parsed.grade,
                    **inputs,
                },
                "factor_block": specialist._factor_block(),  # noqa: SLF001
                "warnings": warns,
            }
            updates = {
                "estimated_waste_tons_monthly": float(clamped),
                "tonnage_source": TonnageTier.WEB_EVIDENCE_CITED.value,
                "tonnage_citation": citation,
                "specialist_audit": audit,
            }
            if (result.confidence_score or 0.0) < 0.78:
                updates["confidence_score"] = 0.78
            updates["reasoning"] = (
                f"{result.reasoning} [H1 upgrade: capacity proxy "
                f"({parsed.ffb_t_per_hour or parsed.bird_count}) → "
                f"{clamped:.0f} t/month via specialist factor]"
            )
            return result.model_copy(update=updates)

        return None

    def _h1_apply_factor_to_proxy(
        self,
        *,
        specialist: Any,
        category: str,
        parsed: Any,
    ) -> tuple[float | None, str, dict[str, Any]]:
        """H1 — Compute t/month from an H1-extracted capacity proxy using
        the specialist's factor block. Pure math, no LLM, no enricher.

        Returns (t_per_month_or_None, method_detail, inputs_for_audit).
        """
        factors = specialist._factor_block()  # noqa: SLF001
        if not factors:
            return None, "no factor block", {}

        # POME — proxy is FFB t/hr.
        if category == "pome" and parsed.ffb_t_per_hour is not None:
            ffb_per_hr = float(parsed.ffb_t_per_hour)
            ops_hrs = 352.0  # BODYB standard operating window
            ffb_factor = float(factors.get("pome_t_per_t_ffb", 0.65))
            monthly_t = ffb_per_hr * ops_hrs * ffb_factor
            return (
                monthly_t,
                (
                    f"{ffb_per_hr:.0f} t FFB/hr × {ops_hrs:.0f} hr/mo × "
                    f"{ffb_factor:.2f} t POME/t FFB"
                ),
                {
                    "ffb_t_per_hour": ffb_per_hr,
                    "operating_hours_per_month": ops_hrs,
                    "pome_t_per_t_ffb": ffb_factor,
                },
            )

        # Poultry — proxy is bird count (broiler vs layer different factor).
        if category == "poultry" and parsed.bird_count is not None:
            birds = float(parsed.bird_count)
            bird_kind = (parsed.bird_kind or "broiler").lower()
            manure_factors = factors.get("manure_kg_per_bird_per_year", {}) or {}
            kg_per_year = float(
                manure_factors.get(bird_kind, manure_factors.get("broiler", 30.0))
            )
            # t/month = (birds × kg/year ÷ 1000) ÷ 12
            monthly_t = (birds * kg_per_year / 1000.0) / 12.0
            return (
                monthly_t,
                (
                    f"{birds:,.0f} {bird_kind} × {kg_per_year} kg manure/yr ÷ 12"
                ),
                {
                    "bird_count": birds,
                    "bird_kind": bird_kind,
                    "manure_kg_per_bird_per_year": kg_per_year,
                },
            )

        return None, "no proxy → factor mapping for category", {}

    def _provider_candidate_to_listing(
        self,
        raw_candidate: dict[str, Any],
        query: str,
        subregion: str,
        *,
        discovery_plan: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        lat = raw_candidate.get("latitude", raw_candidate.get("lat"))
        lon = raw_candidate.get("longitude", raw_candidate.get("lon"))
        address = raw_candidate.get("address") or raw_candidate.get("formatted_address") or ""
        title = raw_candidate.get("title") or raw_candidate.get("name") or "Unknown listing"
        target = target_for_query(discovery_plan, query)
        raw_category = str(raw_candidate.get("category") or raw_candidate.get("main_category") or "").strip().lower()
        category = str(target.get("optimizer_category") or "").strip().lower()
        if category not in {"pome", "poultry"}:
            category = "pome" if any(token in raw_category for token in ("mill", "brewery", "distillery", "wastewater")) else "poultry" if "poultry" in raw_category or "farm" in raw_category else "food_waste" if "processing" in raw_category or "food" in raw_category else "other_waste"
        return {
            "source_id": str(raw_candidate.get("place_id") or raw_candidate.get("id") or title),
            "name": str(title).strip(),
            "category": category,
            "feedstock": str(target.get("reference_feedstock") or raw_candidate.get("category") or raw_candidate.get("main_category") or category).strip(),
            "thermo_role": str(target.get("thermo_role", "")),
            "matched_target_id": str(target.get("target_id", "")),
            "lat": float(lat) if lat not in (None, "") else None,
            "lon": float(lon) if lon not in (None, "") else None,
            "distance_km": None,
            "volume_tpd": 0.0,
            "district": subregion,
            "province": "",
            "matched_queries": [query],
            "address": str(address).strip(),
            "map_link": str(raw_candidate.get("map_link") or raw_candidate.get("url") or "").strip(),
            "provider_payload": raw_candidate,
        }

    def _compile_regional_dossier(
        self,
        *,
        run_ref: str,
        locality_label: str,
        regional_profile: dict[str, Any],
        qualified_candidates: list[dict[str, Any]],
        evidence_map: dict[str, str],
    ) -> tuple[str, str]:
        market_dynamics_section: str = ""
        lines = [
            f"# Regional Intelligence Dossier — {locality_label}",
            f"**Run Reference:** {run_ref}",
            f"**Generated:** {datetime.now(UTC).isoformat()}",
            "",
            "## Regional Industry Profile",
            "",
            regional_profile.get("combined_evidence", "No regional evidence available."),
            "",
            "## Candidate Web Evidence",
            "",
        ]
        for candidate in qualified_candidates:
            name = str(candidate.get("company_name", "Unknown"))
            category = str(candidate.get("category", ""))
            score = candidate.get("waste_relevance_score", 0.0)
            evidence = evidence_map.get(name, "No web evidence found, using regional heuristic baseline")
            lines.extend([
                f"### {name}",
                f"- Category: {category}",
                f"- Relevance Score: {score}",
                "- Web Evidence:",
                evidence,
                "",
            ])
        dossier_md = "\n".join(lines)

        # ── GraphRAG: extract competitive relational triplets ─────────────
        # Phase 17.9-F — skip the triplet round-trip when the OpenAI budget
        # guard is degraded. The KG triplet pass is non-critical (the KG
        # accumulates run-over-run via the FAISS dossier injection too) and
        # costs ~30k tokens per run; on a degraded TPM ceiling those tokens
        # are better spent on additional qualification batches.
        try:
            from src.agentic_layer.services.openai_budget_guard import OpenAIBudgetGuard
            _graphrag_budget_degraded = OpenAIBudgetGuard.instance().is_degraded()
        except Exception:
            _graphrag_budget_degraded = False
        if _graphrag_budget_degraded:
            logger.warning(
                "GraphRAG triplet extraction SKIPPED — OpenAI budget guard "
                "in degraded mode; preserving TPM headroom for qualification "
                "(triplets resume next run when budget resets)."
            )
        try:
            if (not _graphrag_budget_degraded
                    and self.llm is not None
                    and len(qualified_candidates) >= 2):
                candidate_names_block = "\n".join(
                    f"- {c.get('company_name', 'Unknown')} (category: {c.get('category', '')}, "
                    f"lat/lon: {c.get('latitude') or c.get('lat') or 0.0:.4f}/{c.get('longitude') or c.get('lon') or 0.0:.4f}, "
                    f"tonnage: {c.get('estimated_waste_tons_monthly', 0.0):.1f} t/m)"
                    for c in qualified_candidates
                )
                _GRAPHRAG_TRIPLET_SYSTEM = (
                    "You are a Senior Spatial Intelligence and Supply-Chain Graphs Analyst specializing in waste-to-energy logistics networks.\n"
                    "Your task: extract competitive, spatial, and supply-chain relationships between industrial facilities based on names, coordinates, and feedstocks.\n\n"
                    "For each pair of facilities that likely interact, output ONE triplet per line in EXACTLY this format (with confidence score suffix):\n"
                    "(Company A) -[RELATIONSHIP_TYPE:CONFIDENCE_SCORE]-> (Company B)\n\n"
                    "Where:\n"
                    "  - RELATIONSHIP_TYPE must be one of the following exact strings:\n"
                    "    • COMPETES_FOR_FEEDSTOCK_WITH  (same category, overlapping supply radius)\n"
                    "    • SHARES_LOGISTICS_CORRIDOR_WITH  (close physical proximity or shared infrastructure)\n"
                    "    • POTENTIAL_FEEDSTOCK_BUYER_OF  (subject produces a byproduct object can purchase)\n"
                    "    • DOWNSTREAM_OF  (subject processes output of object)\n"
                    "    • CONTRACTED_TO_SUPPLY  (known supply contract or MOU between entities; infer from name tokens 'Biogas', 'Energy', 'Power Plant' pairing with a feedstock producer)\n"
                    "    • SAME_CORPORATE_PARENT_AS  (same corporate group; infer when two names share a distinctive brand token, e.g. 'Example Site Sawit Mill' and 'Example Site Sawit Refinery')\n"
                    "    • REGULATOR_OF  (a government/licensing body that regulates the other facility; infer from names containing 'Department', 'Authority', 'Board', 'BODYB', 'AGENCYS', 'AgencyH')\n"
                    "  - CONFIDENCE_SCORE is a float in [0.0, 1.0] representing relationship likelihood.\n\n"
                    "═══════════════════════════════════════════════════════════════\n"
                    "  SPATIAL & LOGISTICS REASONING RULES\n"
                    "═══════════════════════════════════════════════════════════════\n"
                    "1. COMPETES_FOR_FEEDSTOCK_WITH:\n"
                    "   - If two facilities have the SAME feedstock category and are within a close distance (e.g. < 20km / 0.18 degrees lat/lon deviation), "
                    "     they compete for feedstock. Confidence is higher (e.g. 0.90) for larger tonnage players (>1,000 t/m) and closer distance.\n"
                    "2. SHARES_LOGISTICS_CORRIDOR_WITH:\n"
                    "   - If two facilities are extremely close (e.g. < 3km / 0.027 degrees lat/lon deviation), they share local logistics roads. Confidence starts at 0.85.\n"
                    "   - If they are within 15km, confidence is lower (e.g. 0.60).\n"
                    "3. CONTRACTED_TO_SUPPLY / SAME_CORPORATE_PARENT_AS:\n"
                    "   - Only emit if the evidence strongly supports it (shared name token, or 'Biogas Plant' next to a feedstock producer). Cap confidence at 0.75 unless name evidence is unambiguous.\n"
                    "4. REGULATOR_OF:\n"
                    "   - Only emit for entity names that are explicitly government bodies/licensing authorities. Do not guess.\n\n"
                    "═══════════════════════════════════════════════════════════════\n"
                    "  WORKED EXAMPLES — SE Asia\n"
                    "═══════════════════════════════════════════════════════════════\n"
                    "  - Input:\n"
                    "    - Example Site Sawit Mill (category: pome, lat/lon: 1.5540/20.5, tonnage: 15,000.0 t/m)\n"
                    "    - Example Site Biogas Plant (category: pome, lat/lon: 1.5562/20.5, tonnage: 0.0 t/m)\n"
                    "    - Example Site Rubber Processing (category: agro_industrial, lat/lon: 1.5535/20.5, tonnage: 800.0 t/m)\n"
                    "    - BODYB Regional Office (category: regulator, lat/lon: 10.5163/19.9239, tonnage: 0.0 t/m)\n"
                    "  - Output:\n"
                    "    (Example Site Sawit Mill) -[SHARES_LOGISTICS_CORRIDOR_WITH:0.95]-> (Example Site Rubber Processing)\n"
                    "    (Example Site Biogas Plant) -[CONTRACTED_TO_SUPPLY:0.72]-> (Example Site Sawit Mill)\n"
                    "    (Example Site Sawit Mill) -[COMPETES_FOR_FEEDSTOCK_WITH:0.80]-> (Example Site Rubber Processing)\n"
                    "    (BODYB Regional Office) -[REGULATOR_OF:0.90]-> (Example Site Sawit Mill)\n\n"
                    "  WORKED EXAMPLES — West Africa\n"
                    "═══════════════════════════════════════════════════════════════\n"
                    "  - Input:\n"
                    "    - Frigorífico Accra S.A. (category: slaughterhouse, lat/lon: 5.6037/-0.1870, tonnage: 800.0 t/m)\n"
                    "    - Accra Biogas Ltd (category: food_waste, lat/lon: 5.6041/-0.1868, tonnage: 0.0 t/m)\n"
                    "    - Ghana EPA Office (category: regulator, lat/lon: 5.6050/-0.1855, tonnage: 0.0 t/m)\n"
                    "  - Output:\n"
                    "    (Accra Biogas Ltd) -[POTENTIAL_FEEDSTOCK_BUYER_OF:0.85]-> (Frigorífico Accra S.A.)\n"
                    "    (Ghana EPA Office) -[REGULATOR_OF:0.88]-> (Frigorífico Accra S.A.)\n\n"
                    "Only emit triplets where you have reasonable evidence based on coordinate proximity, category, or name tokens. "
                    "Do NOT fabricate. Output ONLY the triplet lines, no explanations."
                )
                triplet_user_text = (
                    f"Industrial facilities discovered in {locality_label}:\n"
                    f"{candidate_names_block}"
                )
                triplet_messages = [
                    cached_system_message(_GRAPHRAG_TRIPLET_SYSTEM),
                    HumanMessage(content=triplet_user_text),
                ]
                # Phase 17.10-G: route triplet extraction through the dedicated
                # nano-tier ladder (Haiku → gpt-4.1-nano). Templated output
                # doesn't need 4.1-mini quality.
                triplet_llm = self._ensure_graphrag_llm()
                # Phase 17.8-E — wrap the triplet call in a 60s ThreadPool
                # timeout + 1 retry. Run 20260511T152803Z hit a "read
                # operation timed out" on the inner httpx client, which
                # the langchain wrapper didn't surface cleanly. The
                # explicit deadline guarantees the dossier finishes even
                # when the LLM provider degrades.
                triplet_text = ""
                triplet_timeout_seconds = float(
                    os.getenv("WTB_GRAPHRAG_TRIPLET_TIMEOUT_SECONDS", "60")
                )
                triplet_retries = 1
                for attempt in range(triplet_retries + 1):
                    try:
                        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as triplet_executor:
                            future = triplet_executor.submit(triplet_llm.invoke, triplet_messages)
                            triplet_response = future.result(timeout=triplet_timeout_seconds)
                        triplet_text = str(
                            getattr(triplet_response, "content", triplet_response)
                        ).strip()
                        break
                    except concurrent.futures.TimeoutError:
                        logger.warning(
                            "GraphRAG triplet attempt %d timed out after %.0fs; %s",
                            attempt + 1, triplet_timeout_seconds,
                            "retrying" if attempt < triplet_retries else "skipping triplet extraction",
                        )
                    except Exception as exc:
                        logger.warning(
                            "GraphRAG triplet attempt %d failed: %s; %s",
                            attempt + 1, exc,
                            "retrying" if attempt < triplet_retries else "skipping triplet extraction",
                        )
                if triplet_text:
                    market_dynamics_section = triplet_text
                    dossier_md += (
                        "\n\n## Market Dynamics — Relational Graph\n"
                        "<!-- Auto-extracted competitive topology for GraphRAG reasoning -->\n"
                        + triplet_text
                        + "\n"
                    )
                    logger.info("GraphRAG: %d triplet lines extracted for %s.", triplet_text.count("\n") + 1, locality_label)
        except Exception as exc:
            logger.warning("GraphRAG triplet extraction failed (non-fatal): %s", exc)

        dossier_dir = config.Paths.BASE_DIR / "data" / "00_client_inputs" / "feedstock"
        dossier_dir.mkdir(parents=True, exist_ok=True)
        dossier_path = dossier_dir / f"{run_ref}_regional_dossier.md"
        dossier_path.write_text(dossier_md, encoding="utf-8")
        logger.info("Regional dossier written: %s", dossier_path)

        try:
            from src.agentic_layer.rag_knowledge_base import CorporateKnowledgeBase
            kb = CorporateKnowledgeBase()
            kb.inject_text_into_store(
                text=dossier_md,
                metadata={
                    "source": f"{run_ref}_regional_dossier.md",
                    "domain": "feedstock_intelligence",
                    "feedstock_scope": "generic",
                    "geography_scope": locality_label[:40],
                    "source_type": "md",
                },
            )
        except Exception as exc:
            logger.warning("Dossier RAG injection failed (non-fatal): %s", exc)

        return dossier_md, market_dynamics_section

    def _batch_qualify_candidates(
        self,
        batch: list[tuple[str, str, dict[str, Any], str]],
    ) -> list[tuple[str, str, dict[str, Any], QualifiedDiscoveryCandidate, str, str | None]]:
        """Send up to 10 candidates in a single Sonnet prompt and parse the array response.

        Each item in batch is (source_type, provider_name, listing, web_evidence).
        inventory_grounded candidates bypass the LLM and are scored deterministically.
        Falls back to individual _qualify_candidate() calls if the batch LLM call fails
        or returns a mismatched number of results.

        Phase 17.9 — when the OpenAI budget guard is degraded (any prior 429
        seen this run), shrink the evidence text aggressively and pre-acquire
        a token budget slot so we don't stampede the org-wide TPM ceiling.
        """
        if not batch:
            return []

        # inventory_grounded candidates bypass LLM — handle them immediately.
        # Phase 17.10-D — for inventory rows the deterministic path is the
        # legitimate non-LLM data source (they carry a real `volume_tpd`),
        # so we label them `inventory_deterministic` instead of the legacy
        # `deterministic_fallback` to keep them out of the failure metrics.
        deterministic_results = []
        llm_batch: list[tuple[str, str, dict[str, Any], str]] = []
        for item in batch:
            source_type, provider_name, listing, web_evidence = item
            if source_type == "inventory_grounded":
                fallback = self._deterministic_qualification(listing)
                deterministic_results.append((source_type, provider_name, listing, fallback, "inventory_deterministic", None))
            else:
                llm_batch.append(item)

        if not llm_batch:
            return deterministic_results

        # Phase 17.9-A — when OpenAI fallback fired earlier, every byte
        # counts against the org TPM-200k ceiling. Aggressively trim per-
        # facility evidence so a 10-row batch costs ~40k tokens instead of ~150k.
        from src.agentic_layer.services.openai_budget_guard import (
            OpenAIBudgetGuard,
            estimate_tokens_for_qualify_batch,
        )
        guard = OpenAIBudgetGuard.instance()
        is_degraded = guard.is_degraded()
        evidence_char_cap = 400 if is_degraded else 1500

        # RAG injection of Wiki heuristics from overnight swarm logs based on coordinate of the first candidate
        from src.runtime.swarm.consolidation_daemon import LLMWikiStore
        wiki_store = LLMWikiStore()
        wiki_blocks = []
        
        # Determine coordinates/country from first candidate in batch
        first_listing = llm_batch[0][2] if llm_batch else {}
        lat_val = first_listing.get("lat") or first_listing.get("latitude")
        lon_val = first_listing.get("lon") or first_listing.get("longitude")
        batch_country = first_listing.get("country")
        
        try:
            lat_f = float(lat_val) if lat_val is not None else None
            lon_f = float(lon_val) if lon_val is not None else None
        except (ValueError, TypeError):
            lat_f = None
            lon_f = None
            
        # 1. Global heuristics
        heuristics_content = wiki_store.get_section("root", "heuristics")
        if heuristics_content:
            wiki_blocks.append(f"### GLOBAL SYSTEM HEURISTICS:\n{heuristics_content}")
        
        # 2. Regional profile
        if lat_f is not None and lon_f is not None:
            loc_ctx = infer_location_context(anchor_site={"lat": lat_f, "lon": lon_f})
            inferred_country = str(loc_ctx.get("country", ""))
            if inferred_country:
                batch_country = inferred_country
        
        if batch_country:
            country_heuristics = wiki_store.get_section("regions", batch_country)
            if country_heuristics:
                wiki_blocks.append(f"### SWARM LEARNINGS FOR REGION ({batch_country.upper()}):\n{country_heuristics}")
        
        # 3. Feedstock Guidelines (active categories)
        from src.agentic_layer.feedstock_heuristics import _categories_to_emit
        active_categories = list(_categories_to_emit())
        if not active_categories:
            active_categories = ["pome", "poultry", "food_waste", "agro_industrial", "horeca_basin", "municipal_organic"]
        for cat in active_categories:
            feedstock_content = wiki_store.get_section("feedstocks", cat)
            if feedstock_content:
                wiki_blocks.append(f"### FEEDSTOCK GUIDE ({cat.upper()}):\n{feedstock_content}")
        
        wiki_heuristics_str = "\n\n".join(wiki_blocks) if wiki_blocks else "No prior swarm learnings/heuristics found."

        _SYSTEM = (
            "You are a waste-to-biomethane sourcing analyst scoring facility candidates.\n"
            "You will receive multiple facilities and their web evidence. Score EACH ONE independently and conservatively.\n"
            "Return a JSON object with a 'results' array containing exactly the same number of scoring "
            "objects as there are facilities — one per facility, in the same order.\n"
            "Each object must include: company_name, category (pome/poultry/food_waste/other_waste), "
            "waste_relevance_score (FLOAT in [0.0, 1.0]), treatability (high/medium/low), "
            "handling_difficulty (high/medium/low), contact_priority (high/medium/low), "
            "confidence_score (FLOAT in [0.0, 1.0]), reasoning (Executive Brief: Evidence / Biochemical Assessment / Conclusion).\n\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  ANAEROBIC DIGESTION BIOGEOCHEMICAL REFERENCE\n"
            "═══════════════════════════════════════════════════════════════\n"
            "Evaluate biochemical properties based on feedstock characteristics:\n"
            " - POME: BMP 280-320 Nm³/t VS | C:N 15-20 | Inhibitors: Phenolics (requires pre-treatment)\n"
            " - Poultry litter: BMP 200-240 Nm³/t VS | C:N 6-8 | Inhibitors: NH₃ ammonia (requires dilution/co-digestion)\n"
            " - Food waste: BMP 300-450 Nm³/t VS | C:N 14-18 | Inhibitors: Salt/fat overload (requires OLR/HRT monitoring)\n"
            " - HoReCa (FOG): BMP 550-650 Nm³/t VS | C:N 25-30 | Extremely stable, ideal co-substrate\n"
            " - Dairy effluent: BMP 150-200 Nm³/t VS | C:N 8-12 | Inhibitors: Seasonal antibiotics\n"
            " - Slaughterhouse: BMP 200-280 Nm³/t VS | C:N 3-5 | Inhibitors: High NH₃; strict pH control needed\n"
            " - Rubber effluent: BMP 180-220 Nm³/t VS | C:N 35-40 | Ammonia-tolerant\n"
            " - Rice husk: BMP 80-120 Nm³/t VS | C:N 40-80 | Low biodegradability\n"
            " - Cassava starch: BMP 250-350 Nm³/t VS | C:N 20-25 | Inhibitors: CN⁻ cyanide from fresh peel\n"
            "───────────────────────────────────────────────────────────────\n"
            "OLR limit (CSTR): ≤ 4 kg VS/m³/day | HRT optimum: 20-30 days | pH optimum: 6.8-7.4\n\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  PRIOR SWARM HISTORICAL HEURISTICS (RAG)\n"
            "═══════════════════════════════════════════════════════════════\n"
            + wiki_heuristics_str + "\n\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  CONTACT PRIORITY DEFINITIONS\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  - high: Large waste volumes (>1000 t/month) AND strong/medium verification signals indicating high likelihood of contract readiness.\n"
            "  - medium: Moderate volumes (200-1000 t/month) OR high-volume facilities with some regional/regulatory risks requiring verification.\n"
            "  - low: Small volumes (<200 t/month) OR facilities with high handling/inhibitor risks or questionable validity.\n\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  REASONING DEPTH RULES\n"
            "═══════════════════════════════════════════════════════════════\n"
            "The `reasoning` field MUST be at least 800 characters across the three sections. Each section must satisfy the following minimums:\n"
            "  • Evidence: ≥200 characters detailing factual findings from web or map data (capacity, products, location relevance).\n"
            "  • Biochemical Assessment: ≥350 characters explaining why the stream is suitable/risky for AD (moisture, C:N ratio, inhibitors, seasonality).\n"
            "  • Conclusion: ≥250 characters justifying tonnage, confidence score calibration, and next steps.\n\n"
            "═══════════════════════════════════════════════════════════════\n"
            "  TONNAGE EXTRACTION (Phase 17.10-E — 3-tier ladder)\n"
            "═══════════════════════════════════════════════════════════════\n"
            "Determine `estimated_waste_tons_monthly` (in t/month) using THIS preference order:\n"
            "  1. CITED — number explicitly in web_evidence. Convert to t/month:\n"
            "        • t/day × 30      → t/month\n"
            "        • t/hour × 24 × 30 → t/month (assumes continuous operation)\n"
            "        • birds/day × 0.12 kg/bird/day × 30 / 1000 → t/month manure\n"
            "     Set `tonnage_source = web_evidence_cited` and put the verbatim snippet (≤ 120 chars) in `tonnage_citation`.\n\n"
            "  2. INDUSTRY-CODE INFERRED — no number cited but industry code (NACE) + visible scale cues allow estimate:\n"
            "        • 10.41 palm oil mill, typical capacity 30-90 t FFB/hr → 13,000-40,000 t POME/month\n"
            "        • 22.19 rubber processing → 200-2,000 t latex effluent/month\n"
            "        • 01.47 layer/broiler farm, scale by review_count (≤10=small ~50, 10-50=medium ~250, >50=large ~1,500 t manure/month)\n"
            "        • 10.61 rice mill → 100-2,000 t husk/month\n"
            "     Set `tonnage_source = industry_code_inferred` and put a 1-line rationale in `tonnage_citation`.\n\n"
            "  3. SCALED ESTIMATE — scale using listing metrics:\n"
            "        • `reviews` count: ≤ 5 reviews → micro ~30 t/m; 6-25 → small ~120 t/m; 26-100 → medium ~600 t/m; 101-500 → large ~2,000 t/m; > 500 → very large ~6,000 t/m\n"
            "        • `is_claimed=true` AND `phone` present → multiply by 1.5×\n"
            "        • `rating ≥ 4.0` AND `reviews > 20` → keep mid-range estimate\n"
            "        • Otherwise: default to 50 / 250 / 1,000 / 5,000 based on overall narrative scale.\n"
            "     Set `tonnage_source = scaled_estimate` and cite trigger fields in `tonnage_citation`.\n\n"
            "  4. NO INFO — only when listing is completely speculative/unrelated. Set `tonnage_source = no_info_extracted` and return null tonnage.\n\n"
            "Special: if the listing carries an explicit `volume_tpd` field (inventory-grounded), multiply by 30 and set `tonnage_source = inventory_volume_tpd`.\n\n"
            "DO NOT guess wildly. Be conservative. Prefer rule 1 > 2 > 3 > 4. Target: ≥ 70% of candidates in tiers 1-3."
        )

        # Build numbered facility list. Trim evidence per the degraded mode.
        # D-005: listing/web text is attacker-influenceable, so wrap it as
        # delimited data-only + sanitize before embedding in the prompt whose
        # structured output sets tonnage/approval (indirect prompt injection).
        from src.runtime.prompt_safety import wrap_untrusted

        facility_blocks = []
        for idx, (source_type, provider_name, listing, web_evidence) in enumerate(llm_batch, start=1):
            trimmed_evidence = (web_evidence or "")[:evidence_char_cap]
            if not trimmed_evidence:
                trimmed_evidence = "No web evidence found, use conservative regional heuristic estimates."
            elif len(web_evidence or "") > evidence_char_cap:
                trimmed_evidence += " […truncated]"
            listing_json = json.dumps(listing, ensure_ascii=True, default=str)[:1200]
            block = (
                f"--- FACILITY {idx} ---\n"
                "Listing:\n"
                + wrap_untrusted(listing_json, label="LISTING")
                + "\nWeb evidence:\n"
                + wrap_untrusted(trimmed_evidence, label="WEB_EVIDENCE")
            )
            facility_blocks.append(block)
        user_msg = (
            f"Score these {len(llm_batch)} facilities for waste-to-biomethane sourcing.\n\n"
            + "\n\n".join(facility_blocks)
            + f"\n\nReturn a JSON object: {{\"results\": [array of exactly {len(llm_batch)} scoring objects in order]}}"
        )

        # Phase 17.9-A — pre-acquire a token slot so we don't oversubscribe
        # the org-wide OpenAI TPM ceiling. On the happy Claude path this
        # is a no-op (the guard tracks usage but Claude has a separate
        # ceiling); on the degraded OpenAI path it sleeps until enough
        # capacity frees up.
        estimated_tokens = estimate_tokens_for_qualify_batch(
            len(llm_batch), evidence_chars=evidence_char_cap
        )
        guard.acquire(estimated_tokens=estimated_tokens)

        try:
            # Phase 17.1: route batch qualification through the dedicated Haiku
            # instance so it doesn't compete with Sonnet's token budget.
            llm = self._ensure_qualify_llm()
            structured = llm.with_structured_output(BatchQualificationResult)
            # Prompt caching: `_SYSTEM` is identical across every batch of
            # this run (and across re-runs for the same operator), so
            # marking it as cacheable cuts the input-token bill by 50–90%
            # on the batch qualification path — the heaviest hot path in
            # SiteScout discovery.
            batch_result: BatchQualificationResult = structured.invoke([
                cached_system_message(_SYSTEM),
                HumanMessage(content=user_msg),
            ])
            provider_event = read_provider_status() or {}
            provider = str(provider_event.get("provider", "")).strip().lower()
            scoring_mode = "openai_fallback" if provider in {"openai", "ollama"} else "claude_haiku_batch"

            if len(batch_result.results) != len(llm_batch):
                raise ValueError(
                    f"Batch returned {len(batch_result.results)} results for {len(llm_batch)} candidates"
                )

            llm_results = [
                (src, prov, lst, qualified, scoring_mode, None)
                for (src, prov, lst, _ev), qualified in zip(llm_batch, batch_result.results)
            ]
            logger.info("SiteScout batch scored %d candidates (mode=%s)", len(llm_batch), scoring_mode)
            return deterministic_results + llm_results

        except CognitiveProviderError:
            raise
        except Exception as exc:
            if self._is_cognitive_failure(exc):
                raise CognitiveProviderError(
                    f"LLM provider auth/quota failure in batch qualification: {exc}"
                ) from exc
            # Phase 17.9-A — detect the OpenAI 429 + extract Retry-After so
            # subsequent batches sleep through the cooldown. The error
            # string format is the langchain wrapper's "OpenAI API request
            # failed (429): ... Please try again in 6.515s. ...".
            error_text = str(exc)
            if "429" in error_text and "openai" in error_text.lower():
                retry_after = 6.0
                m = re.search(r"try again in ([\d.]+)\s*s", error_text)
                if m:
                    try:
                        retry_after = float(m.group(1))
                    except ValueError:
                        pass
                guard.mark_degraded(retry_after_seconds=retry_after + 0.5)
            logger.warning(
                "SiteScout batch qualification failed (%s) — falling back to individual calls for %d candidates",
                exc, len(llm_batch),
            )
            # Individual fallback for the LLM batch items only —
            # CognitiveProviderError propagates. Phase 17.10-D: when
            # FAIL_OPEN=false (default), `_qualify_candidate` itself
            # raises CognitiveProviderError on any LLM failure instead
            # of silently substituting deterministic. We let those
            # propagate up so the run aborts loudly rather than
            # producing garbage.
            fallback_results = []
            for source_type, provider_name, listing, web_evidence in llm_batch:
                qualified, scoring_mode, scoring_error = self._qualify_candidate(
                    listing,
                    prefer_deterministic=False,
                    web_evidence=web_evidence,
                    source_type=source_type,
                )
                fallback_results.append((source_type, provider_name, listing, qualified, scoring_mode, scoring_error))
            return deterministic_results + fallback_results

    def _qualify_all_candidates_concurrent(
        self,
        candidates_with_context: list[tuple[str, str, dict[str, Any], str]],
        *,
        max_workers: int = 8,
    ) -> list[tuple[str, str, dict[str, Any], "QualifiedDiscoveryCandidate", str, str | None]]:
        """Qualify all candidates via concurrent batch Sonnet calls (10 per batch).

        Splits candidates_with_context into chunks of 10, dispatches each chunk to
        _batch_qualify_candidates() concurrently. This reduces N individual LLM calls
        to ceil(N/10) batch calls, cutting API round-trips and total latency by ~10×.

        inventory_grounded candidates are handled deterministically inside each batch call
        so they never touch the LLM regardless of batching.
        """
        if not candidates_with_context:
            return []

        # Phase 17.9-A + 17.12-B — clear the degraded FLAG (so a previous
        # run's 429 doesn't pre-throttle this new run) BUT keep the
        # cross-run token-usage bucket. Under 4-way parallel load, run-1
        # may have charged 60k tokens that should still count against
        # the org-wide TPM-200k ceiling when run-4 starts. The sliding
        # 60 s window expires those entries naturally.
        from src.agentic_layer.services.openai_budget_guard import OpenAIBudgetGuard
        guard = OpenAIBudgetGuard.instance()
        guard.clear_degraded_flag()

        # Phase 17.9-A — adaptive batch size. When the guard flips to
        # degraded (any 429 seen), we re-chunk the remaining candidates
        # at SMALLER batch size + LOWER concurrency. This keeps per-call
        # token cost ≤ ~16k so the org TPM-200k ceiling never trips again.
        BATCH_SIZE_PRIMARY = 10
        BATCH_SIZE_DEGRADED = 4
        chunks = [
            candidates_with_context[i:i + BATCH_SIZE_PRIMARY]
            for i in range(0, len(candidates_with_context), BATCH_SIZE_PRIMARY)
        ]
        # Phase 17.8-B — adaptive concurrency. The Phase 17.1 heuristic of
        # `claude_available = bool(api_key)` fails when the Anthropic key
        # exists but its credit balance is depleted (run 20260511T152803Z)
        # — every Haiku call returned 400 "credit balance too low", the
        # FallbackChatModel silently used gpt-4o-mini, and 8-worker fan-out
        # stampeded the OpenAI org TPM ceiling with ~17 429s.
        #
        # The fix: PROBE with 1 chunk synchronously. If that chunk routed
        # through the OpenAI fallback (scoring_mode ends in "_fallback"
        # OR a 429/auth-fail surface bubbled up), the remaining chunks run
        # at the lower fallback worker count (default 3). Otherwise full
        # concurrency. This adds one extra ~5s on the happy path but
        # eliminates the stampede on the degraded path.
        results: list[tuple] = []

        # Phase 17.11-F2 — start the qualification timer BEFORE the probe
        # chunk fires so duration_ms reflects the real Haiku + OpenAI cost
        # (was placed AFTER the work and reported 0 ms).
        _q_telem = getattr(self, "_step_telemetry", None)
        _qualif_step = _q_telem.begin("qualification") if _q_telem is not None else None

        def _chunk_degraded(chunk_results: list[tuple]) -> bool:
            """Detect whether the probe chunk fell through to OpenAI."""
            return any(
                str(row[4] or "").lower().endswith("_fallback")
                or str(row[4] or "").lower() == "openai_fallback"
                for row in chunk_results
                if len(row) >= 5
            )

        probe_chunk = chunks[0]
        try:
            probe_results = self._batch_qualify_candidates(probe_chunk)
            results.extend(probe_results)
        except CognitiveProviderError:
            raise
        except Exception as exc:
            logger.warning(
                "SiteScout probe batch hard-failed (%s) — deterministic fallback for %d items",
                exc, len(probe_chunk),
            )
            for src, prov, lst, _ev in probe_chunk:
                fallback = self._deterministic_qualification(lst)
                results.append((src, prov, lst, fallback, "deterministic_fallback", str(exc)))
            probe_results = []  # treat as degraded for downstream

        # Phase 17.9-A — the budget guard wins over the probe-mode signal.
        # Even if the probe rode on Claude (the happy path), if ANY 429
        # happens in `_batch_qualify_candidates`, the guard flips and the
        # remaining chunks pick up the smaller batch size.
        degraded = (
            (not probe_results)
            or _chunk_degraded(probe_results)
            or guard.is_degraded()
        )
        remaining = candidates_with_context[len(probe_chunk):]
        if degraded and remaining:
            remaining_chunks = [
                remaining[i:i + BATCH_SIZE_DEGRADED]
                for i in range(0, len(remaining), BATCH_SIZE_DEGRADED)
            ]
        else:
            remaining_chunks = chunks[1:]
        effective_workers = self.qualify_workers_fallback if degraded else max_workers
        actual_workers = max(1, min(effective_workers, len(remaining_chunks) or 1))
        logger.info(
            "SiteScout batch qualification: %d candidates → %d batches "
            "(probe done; remaining=%d × %d workers, degraded=%s, batch_size=%d)",
            len(candidates_with_context), len(chunks),
            len(remaining_chunks), actual_workers, degraded,
            BATCH_SIZE_DEGRADED if degraded else BATCH_SIZE_PRIMARY,
        )

        # Phase 17.10-D — strict mode rejects per-chunk deterministic
        # poisoning. When FAIL_OPEN=false (default), an unrecoverable
        # chunk error raises CognitiveProviderError instead.
        fail_open = configure_env_bool("WTB_SITESCOUT_FAIL_OPEN", False)

        if remaining_chunks:
            with concurrent.futures.ThreadPoolExecutor(max_workers=actual_workers) as executor:
                futures = {
                    executor.submit(self._batch_qualify_candidates, chunk): chunk
                    for chunk in remaining_chunks
                }
                fail_soft_on_tpm = configure_env_bool(
                    "WTB_SITESCOUT_FAIL_SOFT_ON_TPM", True
                )
                for future in concurrent.futures.as_completed(futures):
                    try:
                        results.extend(future.result())
                    except CognitiveProviderError:
                        # Auth/quota failure — abort immediately, do not fall back to deterministic garbage
                        raise
                    except Exception as exc:
                        chunk = futures[future]
                        # P6 — transient TPM 429 at the chunk level: fall
                        # back to deterministic for this chunk, log a
                        # warning, but DO NOT abort the run. Run
                        # `20260530T161130Z` died here.
                        if fail_soft_on_tpm and self._is_transient_tpm_failure(exc):
                            logger.warning(
                                "SiteScout chunk hit transient TPM 429 (%s) — "
                                "marking %d candidates as no_info_extracted and continuing.",
                                exc, len(chunk),
                            )
                            for src, prov, lst, _ev in chunk:
                                fallback = self._deterministic_qualification(lst)
                                try:
                                    fallback = fallback.model_copy(update={
                                        "tonnage_source": "no_info_extracted",
                                        "reasoning": (
                                            (fallback.reasoning or "")
                                            + " [P6 fail-soft: chunk TPM 429]"
                                        ).strip(),
                                    })
                                except Exception:  # noqa: BLE001
                                    pass
                                results.append((
                                    src, prov, lst, fallback,
                                    "deterministic_fallback_tpm", str(exc),
                                ))
                            continue
                        if not fail_open:
                            logger.error(
                                "SiteScout batch chunk hard-failed (%s) — FAIL_OPEN=false; "
                                "aborting the qualification step (set WTB_SITESCOUT_FAIL_OPEN=true "
                                "to restore legacy deterministic substitution).",
                                exc,
                            )
                            raise CognitiveProviderError(
                                f"Qualification chunk failed and FAIL_OPEN=false: {exc}"
                            ) from exc
                        # Legacy fail-soft path (FAIL_OPEN=true) — kept for
                        # operational emergencies.
                        logger.warning("SiteScout batch chunk hard-failed (%s) — deterministic fallback for %d items", exc, len(chunk))
                        for src, prov, lst, _ev in chunk:
                            fallback = self._deterministic_qualification(lst)
                            results.append((src, prov, lst, fallback, "deterministic_fallback", str(exc)))

        logger.info("SiteScout qualification complete: %d results from %d batches", len(results), len(chunks))
        # Phase 17.10-F + 17.11-F2 — commit qualification step. The
        # `_qualif_step.begin()` ran BEFORE the probe chunk; this
        # commit closes the real duration window.
        if _qualif_step is not None and _q_telem is not None:
            mode_counts: dict[str, int] = {}
            for row in results:
                mode = str(row[4] or "").lower()
                mode_counts[mode] = mode_counts.get(mode, 0) + 1
            _qualif_step.set_metrics({
                "candidates": len(results),
                "batches": len(chunks),
                "mode_counts": mode_counts,
            })
            _qualif_step.set_status(
                "degraded" if mode_counts.get("deterministic_fallback", 0) > 0 else "ok"
            )
            _q_telem.commit(_qualif_step)
        return results

    def _apply_google_place_details_enrichment(
        self, candidates: list[dict[str, Any]]
    ) -> None:
        """P3 — opt-in Google Place Details enrichment for the Top-N.

        For each candidate with a usable Google ``place_id``, fetch reviews and
        attach them as evidence (``google_review_evidence``) plus a derived
        Tier-1 volume signal (``google_review_volume_t_per_month`` +
        ``google_review_volume_citation``). Also backfills phone/website/hours/
        rating/formatted_address when missing — never overwriting an existing
        value, and never touching authoritative tonnage fields.

        Entirely gated by ``availability()``: when the provider is OFF (the
        default) this is a cheap no-op. Failures are swallowed (non-fatal),
        matching the Phase-0 circuit-breaker invariant.
        """
        provider = getattr(self, "google_place_details_provider", None)
        if provider is None or provider.availability().status != "ready":
            return
        from src.agentic_layer.services.place_evidence import (
            review_volume_signal,
            reviews_to_evidence_items,
        )

        enrich_inputs: list[dict[str, Any]] = []
        for cand in candidates:
            pid = str(cand.get("source_id") or "").strip()
            if pid:
                enrich_inputs.append({"place_id": pid, "map_link": str(cand.get("evidence_link") or "")})
        if not enrich_inputs:
            return
        _pd_step = self._step_telemetry.begin("google_place_details")
        try:
            enriched = provider.enrich_places(places=enrich_inputs)
            merged = 0
            for cand in candidates:
                pid = str(cand.get("source_id") or "").strip()
                detail = enriched.get(pid) or enriched.get(str(cand.get("evidence_link") or "").strip())
                if not detail:
                    continue
                place_url = str(cand.get("evidence_link") or detail.get("maps_uri") or "") or None
                reviews = detail.get("reviews") or []
                evidence = reviews_to_evidence_items(reviews, place_url=place_url)
                if evidence:
                    cand["google_review_evidence"] = evidence
                    t_per_month, citation = review_volume_signal(reviews, place_url=place_url)
                    if t_per_month is not None:
                        cand["google_review_volume_t_per_month"] = t_per_month
                        cand["google_review_volume_citation"] = citation
                # Backfill contact metadata only when absent (non-destructive).
                for src_key, dst_key in (
                    ("phone", "phone"),
                    ("website", "website"),
                    ("hours_text", "hours_text"),
                    ("rating", "rating"),
                    ("reviews_count", "reviews_count"),
                    ("formatted_address", "formatted_address"),
                ):
                    if detail.get(src_key) is not None and cand.get(dst_key) in (None, ""):
                        cand[dst_key] = detail.get(src_key)
                cand.setdefault("place_details_source", "google_place_details")
                merged += 1
            _pd_step.set_metrics({"eligible": len(enrich_inputs), "enriched": merged})
            _pd_step.set_status("ok" if merged > 0 else "degraded")
        except Exception as exc:  # noqa: BLE001 — enrichment is never fatal
            _pd_step.set_error(f"{type(exc).__name__}: {exc}")
            _pd_step.set_status("error")
            logger.warning("Google Place Details enrichment failed (non-fatal): %s", exc)
        self._step_telemetry.commit(_pd_step)

    def build_maps_candidate_registry(
        self,
        *,
        run_dir: Path,
        run_ref: str,
        anchor_lat: float,
        anchor_lon: float,
        radius_km: float = 60.0,
        queries: list[str] | None = None,
        discovery_plan: dict[str, Any] | None = None,
        subregions: list[str] | None = None,
        inventory_path: Path | None = None,
        allow_inventory_fallback: bool = True,
        allow_llm_scoring: bool | None = None,
        tier_schedule_km: list[float] | tuple[float, ...] | None = None,
        tier_k_per_category: int | None = None,
        tier_epsilon_marginal: float | None = None,
    ) -> dict[str, Any]:
        """Generate a staged candidate registry for anchored manual-maps replication.

        Phase 4 (G-08): the maps fetch now runs as a *progressive* sweep across
        a tier schedule (default ``25 → 50 → 75`` km, capped at ``radius_km``).
        Stop conditions are saturation (≥ K per feedstock category), marginal
        new-candidate rate (< ε), max tier, or budget/quota exhaustion. The
        per-tier telemetry is persisted under ``sweep_tiers`` in the registry.
        """

        agentic_dir = Path(run_dir) / "04_agentic"
        agentic_dir.mkdir(parents=True, exist_ok=True)
        testing_mode = os.getenv("WTB_TESTING_MODE", "false").lower() == "true" or os.getenv("WTB_TESTING_MODE", "0") == "1"
        registry_path = agentic_dir / "maps_candidate_registry.json"
        resolved_allow_llm_scoring = self.allow_llm_scoring if allow_llm_scoring is None else bool(allow_llm_scoring)
        logger.info(
            "SiteScout sweep started | run_ref=%s | anchor=%.6f,%.6f | radius_km=%.1f | allow_inventory_fallback=%s | allow_llm_scoring=%s",
            run_ref,
            float(anchor_lat),
            float(anchor_lon),
            float(radius_km),
            allow_inventory_fallback,
            resolved_allow_llm_scoring,
        )
        # Clear the BrightData tier-batch cache so this sweep starts fresh.
        self._brightdata_tier_cache.clear()
        # Clear any regional context from a previous run so candidates from a
        # different anchor never receive stale regional benchmarks.
        self._run_regional_context: str | None = None
        # Phase 17.10-F — per-step telemetry collector. Each pipeline
        # stage (sweep, brave, triage, qualify, dedup, enrichment, etc.)
        # marks its status/duration/metrics here. Surfaced at the end
        # under `registry["step_telemetry"]`.
        from src.agentic_layer.services.step_telemetry import StepTelemetry
        self._step_telemetry = StepTelemetry()
        previous_payload: dict[str, Any] = {}
        if registry_path.exists():
            try:
                previous_payload = json.loads(registry_path.read_text(encoding="utf-8"))
            except Exception:
                previous_payload = {}

        previous_states = {
            str(candidate.get("candidate_id", "")): str(candidate.get("approval_state", "pending_review"))
            for candidate in previous_payload.get("candidates", [])
            if isinstance(candidate, dict)
        }
        previous_promotions = {
            str(candidate.get("candidate_id", "")): bool(candidate.get("promote_to_optimizer", False))
            for candidate in previous_payload.get("candidates", [])
            if isinstance(candidate, dict)
        }

        target_bbox = build_anchor_bbox((anchor_lat, anchor_lon), radius_km=radius_km)

        # Step 1 — Dynamic Regional Profiling
        _loc_ctx = infer_location_context(
            anchor_site={"lat": float(anchor_lat), "lon": float(anchor_lon)}
        )
        _region_label = str(_loc_ctx.get("region_label", "")) or f"{anchor_lat:.4f},{anchor_lon:.4f}"
        _country = str(_loc_ctx.get("country", ""))
        regional_profile = self._fetch_regional_industry_profile(
            locality_label=_region_label,
            country=_country,
            testing_mode=testing_mode,
        )
        logger.info(
            "SiteScout regional profiling complete | locality=%s | snippets=%s",
            _region_label, regional_profile.get("result_count", 0),
        )
        # Store as run-scoped instance attribute so _qualify_candidate can inject
        # regional benchmarks into every per-candidate prompt without threading the
        # value through 4 layers of method signatures. Cleared at run start below
        # (see self._run_regional_context = None) to prevent cross-run leakage.
        _regional_evidence = regional_profile.get("combined_evidence", "")
        self._run_regional_context = _regional_evidence[:2000] if _regional_evidence else None

        if queries:
            resolved_plan = normalize_feedstock_plan(
                discovery_plan,
                anchor_site={"lat": float(anchor_lat), "lon": float(anchor_lon)},
                radius_km=float(radius_km),
            )
        else:
            resolved_plan = self._resolve_coordinate_discovery_plan(
                latitude=float(anchor_lat),
                longitude=float(anchor_lon),
                radius_km=float(radius_km),
                discovery_plan=discovery_plan,
                regional_profile=regional_profile,
            )

        # Phase 2 (G-03 / G-04) — fetch rag_status and apply RAG-grounded
        # query expansion BEFORE we lock in the query list. The expander is
        # additive; the deterministic queries are preserved when RAG is
        # unavailable, so this never narrows discovery.
        rag_status, resolved_plan = self._apply_rag_query_expansion(resolved_plan)

        # Phase 7 (G-12) — attach cross-run KG hints to the discovery plan.
        # First-run-in-a-geography → kg_hints == []. Subsequent runs surface
        # known competitors / corridors so the operator + tier controller can
        # bias queries toward already-observed entities.
        plan_country_iso2 = (
            (resolved_plan.get("location_context") or {}).get("country_code") or ""
        ).strip().upper() or None
        try:
            resolved_plan = self.discovery_plan_service.attach_kg_hints(
                plan=resolved_plan,
                country_iso2=plan_country_iso2,
            )
        except Exception as exc:
            logger.warning("Phase-7 KG hint attachment failed: %s; plan unchanged.", exc)

        # Roadmap 4.2 (Step 8) — explicit cross-run discovery seeding. Pulls
        # full entity-level seeds from the persistent KG so the discovery
        # loop can pre-warm candidate consideration before BrightData / Maps
        # spends a single quota call. `seed_yield` surfaces on `kg_telemetry`
        # so operators can measure compound learning across runs.
        try:
            self._kg_seed_dossier = self.discovery_plan_service.seed_from_kg(
                country_iso2=plan_country_iso2,
            )
            resolved_plan = dict(resolved_plan)
            resolved_plan["kg_seeds"] = list(self._kg_seed_dossier.get("seeds", []))
        except Exception as exc:
            logger.warning("Roadmap 4.2 KG seed pull failed: %s; plan unchanged.", exc)
            self._kg_seed_dossier = {"seeds": [], "seed_yield": 0}

        # Phase 8 (G-13) — Thompson-Sampling active-learning weights. Queries
        # within each target are reweighted so historically-verified patterns
        # bubble up. Cold-start (no posteriors) → uniform draws, plan
        # effectively unchanged.
        try:
            resolved_plan = self.discovery_plan_service.attach_active_learning_weights(
                plan=resolved_plan,
                country_iso2=plan_country_iso2,
            )
        except Exception as exc:
            logger.warning("Phase-8 active-learning weights attach failed: %s; plan unchanged.", exc)

        resolved_queries = list(queries or queries_from_feedstock_plan(resolved_plan) or _MAPS_SWEEP_QUERIES)
        resolved_subregions = list(subregions or self._default_subregions(anchor_lat, anchor_lon))

        # Phase 11 (G-19) — country/district auto-enrichment. Look up (or
        # lazily generate) the per-(country, primary-district) synthetic
        # business context so downstream stages have hyper-local pricing,
        # tariffs, and gate fees instead of GLOBAL defaults. The primary
        # district is the first resolved subregion when present. The service
        # is fully defensive: missing generator / disabled / corrupt cache
        # all degrade silently — the plan still gains the documented block.
        plan_primary_district = resolved_subregions[0] if resolved_subregions else None
        try:
            resolved_plan = self.discovery_plan_service.attach_country_district_context(
                plan=resolved_plan,
                country_iso2=plan_country_iso2,
                district=plan_primary_district,
            )
        except Exception as exc:
            logger.warning("Phase-11 country/district context attach failed: %s; plan unchanged.", exc)
        query_plan = [
            {
                "query": query,
                "subregion": subregion,
                "target_id": str(target_for_query(resolved_plan, query).get("target_id", "")),
                "thermo_role": str(target_for_query(resolved_plan, query).get("thermo_role", "")),
                "optimizer_category": str(target_for_query(resolved_plan, query).get("optimizer_category", "")),
            }
            for subregion in resolved_subregions
            for query in resolved_queries
        ]

        self.maps_provider = self._select_maps_provider()
        provider_availability = {
            **self.maps_provider.availability().to_dict(),
            "strategy": self.maps_provider_strategy,
        }
        logger.info(
            "SiteScout maps provider availability | provider=%s | status=%s | configured=%s",
            provider_availability.get("provider"),
            provider_availability.get("status"),
            provider_availability.get("configured"),
        )

        # Phase 4 (G-08) — progressive radius sweep. The tier controller drives
        # repeated provider fetches at increasing radii (default 25 → 50 → 75
        # km, capped by `radius_km`) and stops on the first triggering
        # condition: saturation, marginal-rate < ε, max-tier, budget, or
        # quota. Candidates are deduped by source_id across tiers so the
        # same facility is never qualified twice.
        max_query_workers = min(
            max(1, len(query_plan)),
            int(os.getenv("WTB_SITESCOUT_QUERY_WORKERS", "4")),
        )

        def _make_tier_executor(tier_radius_km: float):
            def _execute_query(item: dict[str, Any]) -> dict[str, Any]:
                logger.info(
                    "SiteScout maps query | query=%s | subregion=%s | radius_km=%.1f",
                    item["query"], item["subregion"] or "(anchor region)", float(tier_radius_km),
                )
                result = self._search_selected_maps_provider(
                    anchor_lat=anchor_lat,
                    anchor_lon=anchor_lon,
                    radius_km=tier_radius_km,
                    query=item["query"],
                    subregion=item["subregion"],
                    discovery_plan=resolved_plan,
                    country_code=plan_country_iso2,
                    testing_mode=testing_mode,
                )
                if result.get("status") not in {"ok", "empty"}:
                    logger.warning(
                        "SiteScout maps provider degraded | query=%s | status=%s | message=%s",
                        item["query"], result.get("status"), result.get("message"),
                    )
                return result
            return _execute_query

        def _per_tier(tier_radius_km: float) -> list[dict[str, Any]]:
            # 🚀 BrightData batch prefetch — one /scrape call covers ALL
            # keywords for this tier. Per-query Dataset calls were taking
            # ~60-90s × 30 queries × 3 tiers = ~90 min/sweep; the batch
            # call brings the same tier to ~60-120s total. Cache results
            # by (radius, keyword) so the per-query cascade reads them
            # without re-triggering BrightData.
            try:
                self._prefetch_brightdata_tier_batch(
                    tier_radius_km=tier_radius_km,
                    queries=[item["query"] for item in query_plan],
                    anchor_lat=anchor_lat,
                    anchor_lon=anchor_lon,
                    plan_country_iso2=plan_country_iso2,
                    discovery_plan=resolved_plan,
                )
            except Exception as exc:
                logger.warning(
                    "BrightData tier-batch prefetch failed (tier %.0fkm): %s — "
                    "falling through to per-query cascade.",
                    tier_radius_km, exc,
                )

            executor = _make_tier_executor(tier_radius_km)
            if max_query_workers > 1 and query_plan:
                with concurrent.futures.ThreadPoolExecutor(max_workers=max_query_workers) as qexec:
                    raw_results = list(qexec.map(executor, query_plan))
            else:
                raw_results = [executor(item) for item in query_plan]
            tier_candidates: list[dict[str, Any]] = []
            for result in raw_results:
                for candidate in result.get("normalized_candidates", []):
                    if isinstance(candidate, dict):
                        tier_candidates.append(candidate)
            return tier_candidates

        resolved_tier_schedule = resolve_tier_schedule(
            explicit_schedule=tier_schedule_km,
            radius_km_cap=float(radius_km),
        )
        # P9.B-fix · F3 — Max-power mode: allow env-var override of the
        # early-stop epsilon and per-category sampling rate. The default
        # epsilon=0.10 stopped the 20260602T080750Z sweep after tier 2 on
        # "marginal_rate_below_epsilon", leaving 5 of the 6 categories
        # under-sampled. Setting `WTB_SITESCOUT_TIER_EPSILON=0.0` runs
        # all tiers regardless of marginal yield.
        _resolved_epsilon = (
            float(tier_epsilon_marginal)
            if tier_epsilon_marginal is not None
            else float(
                configure_env_float(
                    "WTB_SITESCOUT_TIER_EPSILON",
                    DEFAULT_EPSILON_MARGINAL,
                )
            )
        )
        _resolved_k_per_cat = (
            int(tier_k_per_category)
            if tier_k_per_category is not None
            else int(
                configure_env_int(
                    "WTB_SITESCOUT_TIER_K_PER_CATEGORY",
                    DEFAULT_K_PER_CATEGORY,
                )
            )
        )
        tier_controller = SweepTierController(
            schedule=resolved_tier_schedule,
            k_per_category=_resolved_k_per_cat,
            epsilon_marginal=_resolved_epsilon,
        )
        logger.info(
            "SiteScout progressive sweep schedule | run_ref=%s | tiers=%s | k=%s | epsilon=%.2f",
            run_ref,
            resolved_tier_schedule,
            tier_controller._k_per_category,
            tier_controller._epsilon,
        )
        # Phase 17.11-F2 — start the sweep timer BEFORE tier_controller.run()
        # so the duration_ms reflects the real BrightData prefetch + per-
        # query cascade time (previously the begin() was placed AFTER the
        # work and reported 0 ms).
        _sweep_step = self._step_telemetry.begin("brightdata_sweep")
        tier_batch_result = tier_controller.run(
            target_id=str(run_ref),
            per_tier_fn=_per_tier,
        )
        provider_candidates = tier_batch_result.candidates
        sweep_tiers_telemetry = [
            {
                "tier_index": t.tier_index,
                "tier_radius_km": t.tier_radius_km,
                "raw_count": t.raw_count,
                "qualified_count": t.qualified_count,
                "new_count": t.new_count,
                "cumulative_count": t.cumulative_count,
                "by_category": t.by_category,
                "stop_reason": t.stop_reason,
                "elapsed_ms": t.elapsed_ms,
            }
            for t in tier_batch_result.tiers
        ]
        logger.info(
            "SiteScout progressive sweep complete | run_ref=%s | tiers_walked=%d | candidates=%s | stop=%s",
            run_ref,
            len(tier_batch_result.tiers),
            len(provider_candidates),
            tier_batch_result.final_stop_reason,
        )
        # Phase 17.10-F + 17.11-F2 — commit sweep step now that the work
        # has finished; the timer started BEFORE tier_controller.run().
        _sweep_step.set_metric("tiers_walked", len(tier_batch_result.tiers))
        _sweep_step.set_metric("candidates", len(provider_candidates))
        _sweep_step.set_metric("stop_reason", tier_batch_result.final_stop_reason)
        _sweep_step.set_status("ok" if provider_candidates else "degraded")
        self._step_telemetry.commit(_sweep_step)

        inventory_discovery = self.discover_spatial_pois(
            latitude=anchor_lat,
            longitude=anchor_lon,
            radius_km=radius_km,
            queries=resolved_queries,
            discovery_plan=resolved_plan,
            inventory_path=inventory_path,
            allow_inventory_fallback=allow_inventory_fallback,
            testing_mode=testing_mode,
        )
        logger.info(
            "SiteScout anchored discovery completed | status=%s | total_sites=%s | inventory_fallback_used=%s",
            inventory_discovery.get("status"),
            (inventory_discovery.get("counts", {}) if isinstance(inventory_discovery, dict) else {}).get("total_sites"),
            inventory_discovery.get("inventory_fallback_used"),
        )
        inventory_candidates = []
        discovery_sites = list(inventory_discovery.get("sites", []))
        if getattr(self.maps_provider, "provider_name", "") == self.google_places_provider.provider_name and not inventory_discovery.get("inventory_fallback_used"):
            discovery_sites = []
        for site in discovery_sites:
            inventory_candidates.append(
                {
                    **site,
                    "address": str(site.get("district", "")).strip(),
                    "map_link": "",
                }
            )
        logger.info("SiteScout inventory/spatial candidates collected: %s", len(inventory_candidates))

        if not provider_candidates and not inventory_candidates:
            logger.warning(
                "SiteScout produced 0 live candidates for run_ref=%s. "
                "No synthetic substitution. Run is valid but feedstock-empty.",
                run_ref,
            )

        # Step 2 — Speculative Sourcing: Zero-Shot Triage (Fast Filter)
        _all_raw_candidates = list(provider_candidates) + list(inventory_candidates)
        _location_label_for_evidence = str(
            resolved_plan.get("location_context", {}).get("region_label", "")
        ) or f"{anchor_lat:.4f},{anchor_lon:.4f}"

        # Triage phase: filter obvious non-manufacturing entities BEFORE web research.
        # Phase 17.2 — `valid_names` is a set of normalized names; we MUST normalize
        # the candidate side too (run 20260511T133008Z dropped 232 entries on the
        # floor because of case/whitespace mismatches between the LLM output and
        # the raw provider names).
        valid_names = self._triage_candidates(_all_raw_candidates, testing_mode=testing_mode)
        _triaged_candidates = [
            c for c in _all_raw_candidates
            if self._normalize_triage_name(c.get("name", "")) in valid_names
        ]
        # Phase 17.11-F3 — the per-row count and the distinct-name count
        # can diverge significantly (many candidate rows share the same
        # normalized name when BrightData returns the same business at
        # slightly different lat/lon coordinates). Log BOTH so operators
        # can tell the LLM's filter decision from the downstream join.
        _row_pct = (
            100.0 * len(_triaged_candidates) / len(_all_raw_candidates)
            if _all_raw_candidates else 0
        )
        logger.info(
            "SiteScout speculative sourcing | triage_retained_rows=%s/%s (%.1f%%) "
            "| distinct_names_kept=%d | proceeding to web research",
            len(_triaged_candidates), len(_all_raw_candidates), _row_pct,
            len(valid_names),
        )

        # Step 2.5 — Exhaustive Deep Web Qualification with Timeout
        _brave_step = self._step_telemetry.begin("brave_evidence")
        # Lever 4 — only the Top-N priority candidates get a paid Brave fetch;
        # the tail qualifies on the regional baseline. 0/unset = fetch all.
        try:
            _web_evidence_top_n = int(os.getenv("WTB_SITESCOUT_WEB_EVIDENCE_TOP_N", "0"))
        except ValueError:
            _web_evidence_top_n = 0
        evidence_map = self._fetch_all_candidates_web_evidence(
            _triaged_candidates,
            location_label=_location_label_for_evidence,
            testing_mode=testing_mode,
            timeout_seconds=15,
            # Phase-15++ fix: pin polyglot's country to the anchor's
            # ISO-2 (or free-text country label) so candidate-level
            # web queries use the correct native language regardless
            # of inconsistent free-text fields on inventory rows.
            anchor_country=plan_country_iso2 or _country or None,
            top_n=_web_evidence_top_n or None,
        )
        logger.info("SiteScout web evidence fetched for %s triaged candidates", len(evidence_map))
        # Phase 17.10-F — Brave evidence step metrics.
        _candidates_with_real_evidence = sum(
            1 for v in evidence_map.values()
            if v and not str(v).startswith("No web evidence found")
        )
        _brave_step.set_metrics({
            "triaged_input": len(_triaged_candidates),
            "evidence_fetched": len(evidence_map),
            "candidates_with_real_evidence": _candidates_with_real_evidence,
        })
        _brave_step.set_status(
            "ok" if _candidates_with_real_evidence > 0 else "degraded"
        )
        self._step_telemetry.commit(_brave_step)

        # Apply triage filter to source-specific candidate lists for qualification phase.
        # Phase 17.2: same normalization as above.
        _triaged_provider_candidates = [
            c for c in provider_candidates
            if self._normalize_triage_name(c.get("name", "")) in valid_names
        ]
        _triaged_inventory_candidates = [
            c for c in inventory_candidates
            if self._normalize_triage_name(c.get("name", "")) in valid_names
        ]

        inventory_provider_name = "feedstock_inventory" if inventory_discovery.get("inventory_fallback_used") else str(
            (inventory_discovery.get("provider", {}) if isinstance(inventory_discovery, dict) else {}).get("provider", "spatial_discovery")
        )
        inv_source_type = "inventory_grounded" if allow_inventory_fallback else "spatial_discovery"

        # Pass A — collect all candidates into a flat list (no LLM calls yet)
        candidates_with_context: list[tuple[str, str, dict[str, Any], str]] = []
        for source_type, provider_name, source_candidates in (
            ("maps_provider", self.maps_provider.provider_name, _triaged_provider_candidates),
            (inv_source_type, inventory_provider_name, _triaged_inventory_candidates),
        ):
            for listing in source_candidates:
                candidate_name_key = str(listing.get("name", listing.get("company_name", ""))).strip()
                web_evidence = evidence_map.get(candidate_name_key, "No web evidence found, using regional heuristic baseline")
                # When LLM scoring is globally disabled, mark all as maps_provider so
                # _qualify_all_candidates_concurrent will force prefer_deterministic=True via the
                # inventory_grounded check on source_type — but for non-inventory we handle this
                # by keeping the source_type and letting _qualify_candidate respect prefer_deterministic
                # D-016: both branches of the original conditional were identical
                # (a dead toggle). Collapsed to preserve exact behavior; revisit
                # if a distinct non-LLM source_type is ever intended when
                # resolved_allow_llm_scoring is False.
                effective_source_type = source_type
                candidates_with_context.append((effective_source_type, provider_name, listing, web_evidence))

        # P6 — drop strict-zero-quota candidates BEFORE qualify. Saves
        # the LLM token spend that those candidates would have burned
        # only to be rejected at the Approval Gate. Anchor candidates
        # bypass the filter (anchor_poi_id_bypass=True is honoured by
        # the gate downstream — dropping the anchor here would orphan
        # the run).
        anchor_id = (getattr(self, "anchor_poi_id", None) or "").strip()

        def _is_anchor_row(row: tuple[str, str, dict[str, Any], str]) -> bool:
            listing = row[2] or {}
            row_id = str(listing.get("candidate_id") or listing.get("id") or "").strip()
            return bool(anchor_id) and row_id == anchor_id

        anchor_rows = [row for row in candidates_with_context if _is_anchor_row(row)]
        non_anchor_rows = [row for row in candidates_with_context if not _is_anchor_row(row)]
        filtered_non_anchor, dropped_count = self._filter_strict_zero_quota(non_anchor_rows)
        candidates_with_context = anchor_rows + filtered_non_anchor
        if dropped_count:
            logger.info(
                "SiteScout P6 strict-zero-quota filter: dropped %d "
                "candidate(s) before qualify (categories=%s).",
                dropped_count,
                sorted(self._resolve_strict_zero_quota_categories()),
            )

        # When LLM scoring disabled globally, wrap with deterministic override
        if not resolved_allow_llm_scoring:
            qualification_results = [
                (src, prov, lst, self._deterministic_qualification(lst), "deterministic_fallback", None)
                for src, prov, lst, _ev in candidates_with_context
            ]
        else:
            try:
                qualification_results = self._qualify_all_candidates_concurrent(
                    candidates_with_context,
                    max_workers=self.qualify_workers,
                )
            except CognitiveProviderError as cpe:
                failure_payload = {
                    "status": "failed",
                    "cognitive_failure": True,
                    "error": "COGNITIVE_API_UNAVAILABLE",
                    "error_detail": str(cpe),
                    "run_ref": str(run_ref),
                    "generated_at": datetime.now(UTC).isoformat(),
                    "candidates": [],
                }
                registry_path.write_text(json.dumps(failure_payload, indent=2), encoding="utf-8")
                logger.critical(
                    "COGNITIVE CIRCUIT BREAKER TRIGGERED | run_ref=%s | All LLM providers failed — "
                    "registry NOT written, ALNS/Monte Carlo will be blocked. Error: %s",
                    run_ref, cpe,
                )
                raise

        # Phase 9 (G-15) — open the streaming sidecar BEFORE the assembly
        # loop so the Decision Room sees candidates as soon as they're qualified.
        # The canonical registry is still written atomically at the end.
        try:
            self.registry_builder.open_stream(run_dir=Path(run_dir), run_ref=str(run_ref))
        except Exception as exc:
            logger.warning("Phase-9 streaming open failed: %s; continuing without sidecar.", exc)

        # Pass B — assemble final candidate dicts from pre-computed qualification results
        combined_candidates: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        # Phase 1 (G-01) telemetry: count rows rejected by the LocationIdentity
        # completeness gate so the SiteScout health surface (Phase 6) can report
        # the rejection rate. Stays at 0 in Phase 1 for runs whose providers all
        # return native lat/lon.
        gate_rejections = 0
        # Phase 6 (G-10) telemetry — Constitutional Critique-and-Revise stats.
        critique_attempts = 0
        critique_revised = 0
        qualification_warning_count = 0
        # Resolve the run-level country code once — used to populate every
        # LocationIdentity's `country_iso2` field. Falls back to "XX" sentinel
        # if the run has no resolved location_context (defensive; should not
        # happen with the documented Scout/RAG plan).
        location_context = (resolved_plan or {}).get("location_context") or {}
        run_country_iso2 = (location_context.get("country_code") or "").strip().upper() or None
        for source_type, provider_name, listing, qualified, scoring_mode, scoring_error in qualification_results:
            web_evidence = evidence_map.get(
                str(listing.get("name", listing.get("company_name", ""))).strip(),
                "No web evidence found, using regional heuristic baseline",
            )
            # For inventory_grounded candidates, bypass web evidence penalty and use full confidence
            if source_type == "inventory_grounded":
                qualified = qualified.model_copy(update={
                    "confidence_score": 1.0,
                    "reasoning": "Validated deterministic data sourced from official client inventory.",
                })
            # Hard-enforce LOW confidence when no web evidence was found — prevents zero-shot hallucination
            elif web_evidence.startswith("No web evidence found"):
                qualified = qualified.model_copy(update={
                    "confidence_score": min(qualified.confidence_score, 0.39),
                    "reasoning": "0 tonnage - Lack of web evidence. " + qualified.reasoning,
                })
            lat_value = listing.get("lat")
            lon_value = listing.get("lon")
            candidate_id = self._candidate_id(
                qualified.company_name,
                float(lat_value) if lat_value not in (None, "") else None,
                float(lon_value) if lon_value not in (None, "") else None,
                source_type=source_type,
                provider=provider_name,
            )
            if candidate_id in seen_ids:
                continue
            seen_ids.add(candidate_id)
            query_for_target = next(iter(listing.get("matched_queries", []) or [""]), "")
            matched_target = target_for_query(resolved_plan, str(query_for_target))
            thermo_role = str(listing.get("thermo_role") or matched_target.get("thermo_role") or "")
            matched_target_id = str(listing.get("matched_target_id") or matched_target.get("target_id") or "")
            optimizer_category = str(matched_target.get("optimizer_category") or qualified.category)
            approval_state = previous_states.get(candidate_id, "pending_review")

            # Phase 1 (G-01) — build the mandatory LocationIdentity record and
            # run the completeness gate. Rows that fail the gate are skipped
            # before staging so the registry never carries half-resolved
            # coordinates downstream consumers (frontend pins, ALNS) cannot use.
            identity = build_location_identity_from_listing(
                listing=listing,
                qualified_company_name=qualified.company_name,
                feedstock_category=optimizer_category if optimizer_category in {"pome", "poultry"} else qualified.category,
                thermo_role=thermo_role,
                matched_target_id=matched_target_id,
                provider_name=provider_name,
                country_iso2=run_country_iso2,
            )
            if identity is None or not completeness_gate_passes(identity):
                gate_rejections += 1
                logger.info(
                    "Phase-1 completeness gate rejected candidate '%s' (provider=%s, source_type=%s)",
                    qualified.company_name,
                    provider_name,
                    source_type,
                )
                continue

            # Phase 3 (G-07) — assemble the provenance bundle from the
            # qualification path: provider listing + web evidence + RAG +
            # GraphRAG. Snippet truncation per reference §8 G-07.
            evidence_items: list[dict[str, Any]] = []
            web_snippet = (web_evidence or "")[:240] if web_evidence else ""
            if web_snippet and not web_snippet.startswith("No web evidence found"):
                evidence_items.append(
                    {
                        "source": "brave_search",
                        "query": str(query_for_target or ""),
                        "url": str(listing.get("map_link") or "") or None,
                        "snippet": web_snippet,
                        "retrieved_at": datetime.now(UTC).isoformat(),
                        "confidence": float(qualified.confidence_score),
                    }
                )
            # Provider-native row counts as one evidence item.
            evidence_items.append(
                {
                    "source": _provider_to_evidence_source(provider_name),
                    "query": str(query_for_target or ""),
                    "url": str(listing.get("map_link") or "") or None,
                    "snippet": str(listing.get("name") or "")[:240],
                    "retrieved_at": datetime.now(UTC).isoformat(),
                    "confidence": float(qualified.confidence_score),
                }
            )
            provenance_strength = compute_provenance_strength(
                evidence_items=evidence_items,
                rag_passages=[],
                graphrag_triplets=[],
            )
            provenance_bundle = {
                "primary_source": _provider_to_evidence_source(provider_name),
                "retrieval_path": [
                    f"scout_plan:{thermo_role or 'unknown'}",
                    f"{_provider_to_evidence_source(provider_name)}:{query_for_target or ''}",
                ],
                "evidence_items": evidence_items,
                "rag_passages": [],
                "graphrag_triplets": [],
                "provenance_strength": provenance_strength,
            }

            # Phase 6 (G-10) — Constitutional Critique-and-Revise. Runs the
            # four documented hard rules over the qualification + bundle and
            # returns a `CritiqueResult` describing any warnings + revised
            # confidence_score. Pure logic, no LLM round-trip.
            # Phase 17.3 — compute evidence_strength from *external* signals
            # (provenance items + identity richness + brave snippet +
            # polyglot flag) so the critic's envelope formula is not
            # circularly capped at the candidate's own confidence_score.
            from src.agentic_layer.services.candidate_qualifier import compute_evidence_strength
            evidence_strength_for_critic = compute_evidence_strength(
                provenance_bundle=provenance_bundle,
                web_evidence=web_evidence,
                location_identity=identity,
            )
            critique_attempts += 1
            critique_result = self.candidate_qualifier.critique(
                qualified=qualified,
                feedstock_category=str(qualified.category),
                provenance_bundle=provenance_bundle,
                geocode_confidence=float(identity.geocode_confidence),
                evidence_strength=evidence_strength_for_critic,
            )
            qualification_warnings: list[str] = list(critique_result.warnings)
            if critique_result.was_revised:
                critique_revised += 1
                qualified = qualified.model_copy(
                    update={
                        **critique_result.revised_fields,
                        "reasoning": (
                            (qualified.reasoning or "")
                            + (
                                " " + critique_result.reasoning_note
                                if critique_result.reasoning_note
                                else ""
                            )
                        ).strip(),
                    }
                )
            qualification_warning_count += len(qualification_warnings)

            # Phase 3 (G-05) — deterministic priority score.
            try:
                cand_distance_km = (
                    haversine_km(
                        anchor_lat=float(anchor_lat),
                        anchor_lon=float(anchor_lon),
                        lat=float(lat_value),
                        lon=float(lon_value),
                    )
                    if lat_value not in (None, "") and lon_value not in (None, "")
                    else None
                )
            except (TypeError, ValueError):
                cand_distance_km = None

            priority_score, priority_components = compute_priority_score(
                waste_relevance_score=float(qualified.waste_relevance_score),
                confidence_score=float(qualified.confidence_score),
                geocode_confidence=float(identity.geocode_confidence),
                provenance_strength=float(provenance_strength),
                candidate_thermo_role=thermo_role,
                target_thermo_role=str(matched_target.get("thermo_role") or ""),
                distance_km=cand_distance_km,
                estimated_waste_tons_monthly=float(qualified.estimated_waste_tons_monthly) if qualified.estimated_waste_tons_monthly is not None else None,
                is_duplicate=False,  # G-06 dedup runs after the loop
                qualification_warning_count=len(qualification_warnings),  # G-10 (Phase 6)
            )
            # Phase 17.3 — persist the externally-computed evidence_strength
            # alongside the scoring components so operators can see what
            # input the critic actually consumed. Non-summed (weight=0)
            # diagnostic field; the priority_score itself is unchanged.
            priority_components["evidence_strength"] = float(evidence_strength_for_critic)

            combined_candidates.append(
                {
                    "candidate_id": candidate_id,
                    # Provider place identifier (Google Places `id`). Carried
                    # forward from the listing so the Top-N Google Place Details
                    # pass can enrich reviews + phone/website/rating; without it
                    # that pass had no key to query and silently no-opped.
                    "source_id": str(listing.get("source_id") or "").strip() or None,
                    "company_name": qualified.company_name,
                    "category": optimizer_category if optimizer_category in {"pome", "poultry"} else qualified.category,
                    "qualified_category": qualified.category,
                    "location_label": str(listing.get("address") or listing.get("district") or listing.get("province") or "Unknown location"),
                    "lat": float(lat_value) if lat_value not in (None, "") else None,
                    "lon": float(lon_value) if lon_value not in (None, "") else None,
                    # Phase 17.4 — nullable tonnage. None means "AI could not
                    # cite a value"; downstream consumers (frontend, ALNS)
                    # check `tonnage_source` to decide whether to include
                    # the candidate in tonnage-weighted aggregations.
                    "estimated_waste_tons_monthly": (
                        float(qualified.estimated_waste_tons_monthly)
                        if qualified.estimated_waste_tons_monthly is not None
                        else None
                    ),
                    "tonnage_source": str(getattr(qualified, "tonnage_source", "no_info_extracted")),
                    "tonnage_citation": getattr(qualified, "tonnage_citation", None),
                    # Phase 17.10-C — BrightData enrichment fields (populated
                    # by the post-trim enrichment pass). Default to None so
                    # operators can detect a candidate that wasn't enriched.
                    "phone": None,
                    "website": None,
                    "hours_text": None,
                    "rating": None,
                    "reviews_count": None,
                    "main_image_url": None,
                    "is_claimed": None,
                    "enrichment_source": None,
                    "enrichment_at": None,
                    "waste_relevance_score": float(qualified.waste_relevance_score),
                    "treatability": qualified.treatability,
                    "handling_difficulty": qualified.handling_difficulty,
                    "contact_priority": qualified.contact_priority,
                    "confidence_score": float(qualified.confidence_score),
                    "reasoning": qualified.reasoning,
                    "thermo_role": thermo_role,
                    "optimizer_category": optimizer_category,
                    "matched_target_id": matched_target_id,
                    "approval_state": approval_state,
                    "promote_to_optimizer": previous_promotions.get(candidate_id, approval_state == "approved"),
                    "source_type": source_type if scoring_mode == "deterministic_fallback" else "provider+ai_scored" if source_type == "maps_provider" else source_type,
                    "provider": provider_name,
                    "matched_queries": list(listing.get("matched_queries", [])),
                    "evidence_link": str(listing.get("map_link", "")).strip() or None,
                    "district": str(listing.get("district", "")).strip(),
                    "province": str(listing.get("province", "")).strip(),
                    "distance_km": cand_distance_km,
                    "synthetic_fallback": bool(listing.get("synthetic_fallback", False)),
                    "scoring_mode": scoring_mode,
                    "scoring_error": scoring_error,
                    # Phase 1 — mandatory identity record.
                    "location_identity": identity.to_serializable(),
                    # Phase 3 (G-07) — mandatory provenance bundle.
                    "provenance_bundle": provenance_bundle,
                    # Phase 3 (G-05) — deterministic priority score reproducible
                    # from `priority_components`.
                    "priority_score": priority_score,
                    "priority_components": priority_components,
                    # Phase 3 (G-06) — dedup fields, populated by the dedup pass below.
                    "dedup_cluster_id": None,
                    "dedup_confidence": 0.0,
                    "is_duplicate": False,
                    "duplicate_of": None,
                    # Phase 6 (G-10) — Constitutional Critique-and-Revise output.
                    "qualification_warning": qualification_warnings,
                    "critique_was_revised": critique_result.was_revised,
                    # Phase 7 (G-12) — populated by the KG upsert pass below.
                    # Default empty list so the field is always present even
                    # if upsert fails or is skipped.
                    "kg_links": [],
                }
            )

            # Phase 9 (G-15) — emit the just-appended candidate to the live
            # NDJSON sidecar. Decision Room subscribers see the row in
            # seconds; dedup + KG enrichments run later and only land on the
            # canonical artifact (the Phase-0 invariant: ALNS reads the
            # canonical file, never the sidecar).
            try:
                self.registry_builder.stream_candidate(combined_candidates[-1])
            except Exception as exc:
                logger.warning("Phase-9 stream_candidate failed: %s; continuing.", exc)

        # Phase 3 (G-06) — deterministic dedup pass. The kept reps stage; the
        # rest are surfaced via `dedup_clusters` for the Decision Room
        # "Show duplicates of this row" affordance. Evidence from cluster
        # members is merged into the kept rep's provenance bundle.
        dedup_result = cluster_and_keep_winners(combined_candidates)
        combined_candidates = dedup_result.candidates
        dedup_clusters_summary = dedup_result.clusters
        dedup_telemetry = {
            "raw_count": dedup_result.raw_count,
            "kept_count": dedup_result.kept_count,
            "duplicate_count": dedup_result.duplicate_count,
            "cluster_count": len(dedup_clusters_summary),
        }
        if dedup_result.duplicate_count:
            logger.info(
                "Phase-3 dedup pass | raw=%d kept=%d duplicates=%d clusters=%d",
                dedup_result.raw_count,
                dedup_result.kept_count,
                dedup_result.duplicate_count,
                len(dedup_clusters_summary),
            )
        # Phase 17.10-F — dedup step telemetry (begin/commit inline; dedup
        # is microseconds so duration_ms ≈ 0 is fine).
        with self._step_telemetry.timed("dedup") as _dedup_step:
            _dedup_step.set_metrics({
                "raw": dedup_result.raw_count,
                "kept": dedup_result.kept_count,
                "duplicates": dedup_result.duplicate_count,
                "clusters": len(dedup_clusters_summary),
            })
            _dedup_step.set_status("ok")

        # P9.B1 — Per-category candidate cap (max-power sweep).
        # Before the GLOBAL safety ceiling trims to the top-N overall,
        # apply a per-category cap so each category gets a guaranteed
        # share of the budget. Without this, a high-yield category
        # (e.g. agro_industrial) can monopolise the 1 200-candidate
        # budget and leave food_waste / municipal_organic / horeca_basin
        # with one or two candidates each.
        per_category_cap = int(
            configure_env_int("WTB_SITESCOUT_PER_CATEGORY_MAX_CANDIDATES", 0)
        )
        if per_category_cap > 0:
            from collections import defaultdict
            buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for c in combined_candidates:
                cat = (c.get("optimizer_category") or c.get("category") or "unknown").strip().lower()
                buckets[cat].append(c)
            kept: list[dict[str, Any]] = []
            dropped_by_cap = 0
            for cat, rows in buckets.items():
                rows.sort(
                    key=lambda c: float(c.get("priority_score") or 0.0),
                    reverse=True,
                )
                if len(rows) > per_category_cap:
                    dropped_by_cap += (len(rows) - per_category_cap)
                kept.extend(rows[:per_category_cap])
            if dropped_by_cap > 0:
                logger.info(
                    "SiteScout per-category cap (%d/category): kept %d, dropped %d. "
                    "Distribution: %s",
                    per_category_cap, len(kept), dropped_by_cap,
                    {cat: min(len(rows), per_category_cap) for cat, rows in buckets.items()},
                )
            combined_candidates = kept

        # Apply safety ceiling after full qualification — not as an early exit.
        # Phase 17.6 — sort by priority_score DESC before slicing so the Top-N
        # are actually the highest-scoring candidates. Previously the slice
        # was order-of-arrival (no sort), so the long tail of low-priority
        # rows could displace high-priority ones at the cutoff.
        _pre_trim_count = len(combined_candidates)
        if len(combined_candidates) > self.safety_ceiling:
            logger.warning(
                "SiteScout safety ceiling hit (%d candidates). Trimming to top %d "
                "by priority_score.",
                len(combined_candidates),
                self.safety_ceiling,
            )
            combined_candidates.sort(
                key=lambda c: float(c.get("priority_score") or 0.0),
                reverse=True,
            )
            combined_candidates = combined_candidates[:self.safety_ceiling]
        # Phase 17.10-F — trim step telemetry (microseconds; inline OK).
        with self._step_telemetry.timed("top_n_trim") as _trim_step:
            _trim_step.set_metrics({
                "pre_trim": _pre_trim_count,
                "kept": len(combined_candidates),
                "ceiling": self.safety_ceiling,
            })
            _trim_step.set_status("ok")

        # Phase 17.10-C — BrightData Places enrichment on the Top-N.
        # Pulls phone, website, hours, rating, reviews_count for every
        # surviving candidate. The enrichment cost is ~$0.40 per 75
        # candidates so we run it only AFTER dedup+trim. Cache lookups
        # keyed on (place_id, dataset_id) skip already-enriched places
        # across re-runs of the same anchor.
        _enrich_step = self._step_telemetry.begin("brightdata_enrichment")
        try:
            enrich_availability = self.brightdata_enrichment_provider.availability()
            if enrich_availability.status != "ready":
                _enrich_step.set_status("skipped")
                _enrich_step.set_error(enrich_availability.message)
                logger.info(
                    "BrightData enrichment skipped: %s",
                    enrich_availability.message,
                )
            elif not combined_candidates:
                _enrich_step.set_status("skipped")
                _enrich_step.set_error("no candidates to enrich")
            else:
                # Build the enrichment input — only places with a usable identifier.
                enrich_inputs: list[dict[str, Any]] = []
                for cand in combined_candidates:
                    pid = (
                        str(cand.get("source_id") or "").strip()
                        or str(cand.get("candidate_id") or "").strip()
                    )
                    map_link = str(cand.get("evidence_link") or "").strip()
                    if pid or map_link:
                        enrich_inputs.append({
                            "place_id": pid,
                            "map_link": map_link,
                            "name": str(cand.get("company_name") or ""),
                            "lat": cand.get("lat"),
                            "lon": cand.get("lon"),
                        })
                logger.info(
                    "BrightData enrichment | top_n=%d eligible=%d (dataset=%s)",
                    len(combined_candidates), len(enrich_inputs),
                    self.brightdata_enrichment_provider.dataset_id,
                )
                enriched = self.brightdata_enrichment_provider.enrich_places(
                    places=enrich_inputs
                )
                merged = 0
                for cand in combined_candidates:
                    pid = (
                        str(cand.get("source_id") or "").strip()
                        or str(cand.get("candidate_id") or "").strip()
                    )
                    map_link = str(cand.get("evidence_link") or "").strip()
                    enrichment = enriched.get(pid) or enriched.get(map_link)
                    if enrichment:
                        cand["phone"] = enrichment.get("phone")
                        cand["website"] = enrichment.get("website")
                        cand["hours_text"] = enrichment.get("hours_text")
                        cand["rating"] = enrichment.get("rating")
                        cand["reviews_count"] = enrichment.get("reviews_count")
                        cand["main_image_url"] = enrichment.get("main_image_url")
                        cand["is_claimed"] = enrichment.get("is_claimed")
                        cand["enrichment_source"] = "brightdata_places_enrichment"
                        cand["enrichment_at"] = datetime.now(UTC).isoformat()
                        merged += 1
                    else:
                        cand.setdefault("enrichment_source", None)
                        cand.setdefault("enrichment_at", None)
                _enrich_step.set_metrics({
                    "top_n": len(combined_candidates),
                    "eligible": len(enrich_inputs),
                    "enriched_records": len(enriched),
                    "merged_into_candidates": merged,
                })
                _enrich_step.set_status("ok" if merged > 0 else "degraded")
                logger.info(
                    "BrightData enrichment merged %d/%d candidates.",
                    merged, len(combined_candidates),
                )
        except Exception as exc:  # noqa: BLE001
            _enrich_step.set_error(f"{type(exc).__name__}: {exc}")
            _enrich_step.set_status("error")
            logger.warning("BrightData enrichment failed (non-fatal): %s", exc)
        self._step_telemetry.commit(_enrich_step)

        # P3 — Google Place Details review enrichment on the Top-N (opt-in,
        # default OFF). Non-destructive: attaches review evidence + a derived
        # volume signal; never overwrites authoritative tonnage fields.
        self._apply_google_place_details_enrichment(combined_candidates)

        # Phase 14 (G-21) — Satellite / VLM facility verification for the
        # top-N qualified candidates by descending `priority_score`. The
        # verifier is offline-by-default (no Sentinel-2 / VLM credentials
        # required); production runs plug real adapters in behind the
        # `SatelliteImageFetcher` + `VLMDetector` Protocols. Failure is
        # never fatal: a verifier exception yields a `degraded`
        # verification block (Phase-0 Cognitive Circuit Breaker invariant).
        try:
            combined_candidates = self.facility_verifier.verify_top_n(
                combined_candidates,
                top_n=self.verification_top_n,
            )
        except Exception as exc:
            logger.warning(
                "Phase-14 facility verification failed: %s; candidates unchanged.", exc
            )

        # SAR Sentinel-1 verification — runs alongside optical for the
        # same top-N. Cloud-immune, so it picks up the candidates the
        # optical layer can't confirm in tropical / wet-season runs.
        # Defensive on every path; the existing `verification` block is
        # never touched — `sar_verification` is appended additively.
        try:
            combined_candidates = self.sar_verifier.verify_top_n(
                combined_candidates,
                top_n=self.verification_top_n,
            )
        except Exception as exc:
            logger.warning(
                "SAR Sentinel-1 verification failed: %s; candidates unchanged.", exc
            )

        # Phase 16 (G-23) — Feedstock seasonality. Every staged candidate
        # gains a `tonnage_seasonality` block (12-month index with mean
        # 1.0 + confidence + peak/trough month). Estimator is pure logic
        # (no I/O, no LLM round-trip) so this is safe to run inside the
        # registry-assembly hot path. Category-prior path for the three
        # documented G-23 categories (pome, food_waste, poultry); other
        # categories get the uniform default profile so the registry
        # shape is invariant. Failure path: estimator-internal try/except
        # returns a `degraded` block — never raises out to the agent.
        try:
            self.candidate_qualifier.seasonality_estimator.apply_to_all(
                combined_candidates,
                country_iso2=plan_country_iso2,
            )
        except Exception as exc:
            logger.warning(
                "Phase-16 seasonality estimation failed: %s; candidates unchanged.", exc
            )

        # Step 3 — Episodic Memory Injection
        _dossier_md, _market_dynamics_section = self._compile_regional_dossier(
            run_ref=run_ref,
            locality_label=_location_label_for_evidence,
            regional_profile=regional_profile,
            qualified_candidates=combined_candidates,
            evidence_map=evidence_map,
        )

        # Phase 7 (G-12) — upsert competitive triplets into the persistent
        # supply-chain KG, then attach `kg_links` to every candidate that has
        # observed cross-run relationships. KG store accumulates across runs;
        # next run in this geography starts with non-empty `kg_hints`.
        kg_upsert_summary: dict[str, Any] = {
            "upserted_entities": 0,
            "upserted_edges": 0,
            "store_index_hash": None,
            "entity_count_after": 0,
            "edge_count_after": 0,
        }
        kg_links_attached_count = 0
        # Phase 17.13-D — wrap the KG upsert in step telemetry so operators
        # can see at-a-glance how much the KG grew this run (entities added,
        # edges added, candidate-links attached) without trawling the registry.
        _kg_step = self._step_telemetry.begin("kg_inject")
        try:
            # Snapshot the KG size BEFORE this run so we can report deltas.
            _store = getattr(self.graphrag_extractor, "kg_store", None) or getattr(
                self.graphrag_extractor, "_kg_store", None
            )
            entity_count_before = _store.entity_count() if _store else 0
            edge_count_before = _store.edge_count() if _store else 0

            kg_upsert_summary = self.graphrag_extractor.upsert_triplets_into_kg(
                market_dynamics_section=_market_dynamics_section or {},
                run_ref=str(run_ref),
                country_iso2=plan_country_iso2,
                candidates=combined_candidates,
            )
            kg_links_attached_count = self.graphrag_extractor.attach_kg_links_to_candidates(
                candidates=combined_candidates,
                country_iso2=plan_country_iso2,
            )

            entity_count_after = int(kg_upsert_summary.get("entity_count_after", entity_count_before))
            edge_count_after = int(kg_upsert_summary.get("edge_count_after", edge_count_before))
            _kg_step.set_metrics({
                "upserted_entities": int(kg_upsert_summary.get("upserted_entities", 0)),
                "upserted_edges": int(kg_upsert_summary.get("upserted_edges", 0)),
                "kg_links_attached": int(kg_links_attached_count),
                "entity_count_before": int(entity_count_before),
                "entity_count_after": entity_count_after,
                "entity_count_delta": entity_count_after - int(entity_count_before),
                "edge_count_before": int(edge_count_before),
                "edge_count_after": edge_count_after,
                "edge_count_delta": edge_count_after - int(edge_count_before),
            })
            _kg_step.set_status("ok")
        except Exception as exc:
            logger.warning(
                "Phase-7 KG upsert/link attach failed: %s; registry continues without KG fields.",
                exc,
            )
            for candidate in combined_candidates:
                candidate.setdefault("kg_links", [])
            _kg_step.set_error(f"{type(exc).__name__}: {exc}")
            _kg_step.set_status("error")
        self._step_telemetry.commit(_kg_step)

        approval_counts = {
            "approved": sum(1 for item in combined_candidates if item["approval_state"] == "approved"),
            "rejected": sum(1 for item in combined_candidates if item["approval_state"] == "rejected"),
            "needs_review": sum(1 for item in combined_candidates if item["approval_state"] == "needs_review"),
            "pending_review": sum(1 for item in combined_candidates if item["approval_state"] == "pending_review"),
        }
        provider_status = provider_availability["status"]
        final_status = "completed" if combined_candidates and provider_status == "ready" else "degraded" if combined_candidates else "empty"

        # Phase 9 (G-15) — finalize the streaming sidecar. The terminal event
        # carries `status` + total `count` so the SSE consumer knows the run
        # is done and can stop polling.
        streaming_artifact_relpath: str | None = None
        streaming_count = 0
        try:
            streaming_count = self.registry_builder.finalize_stream(status=final_status)
            streaming_writer = self.registry_builder.current_stream
            if streaming_writer is not None:
                streaming_artifact_relpath = str(
                    streaming_writer.path.relative_to(Path(run_dir))
                    if streaming_writer.path.is_relative_to(Path(run_dir))
                    else streaming_writer.path
                )
        except Exception as exc:
            logger.warning("Phase-9 finalize_stream failed: %s; continuing.", exc)

        # Phase 6 (G-14) — assemble the sitescout_health block. Aggregates
        # provider availability, sweep-tier telemetry, dedup counts, RAG
        # status, and the Phase-6 critique stats into one surface that the
        # Decision Room and `GET /api/v1/site_scout` consume.
        qualification_warning_breakdown: dict[str, int] = {}
        for candidate_dict in combined_candidates:
            for warning in candidate_dict.get("qualification_warning", []) or []:
                qualification_warning_breakdown[warning] = (
                    qualification_warning_breakdown.get(warning, 0) + 1
                )
        # Phase 12 (G-20) — inject the cost-router's per-provider spend into
        # the health records so `sitescout_health.per_provider.cost_units`
        # reflects what this run actually charged.
        provider_health_with_cost = self.provider_router.attach_cost_telemetry(
            self._provider_health_snapshot()
        )
        sitescout_health = self.health_emitter.build(
            provider_health_records=provider_health_with_cost,
            sweep_tiers=sweep_tiers_telemetry,
            sweep_final_stop_reason=tier_batch_result.final_stop_reason,
            sweep_schedule_km=list(resolved_tier_schedule),
            target_id=str(run_ref),
            rag_status=rag_status if isinstance(rag_status, dict) else {},
            inventory_fallback_used=bool(
                inventory_discovery.get("inventory_fallback_used", False)
            ),
            candidate_count_total=int(dedup_telemetry.get("raw_count", 0)),
            candidate_count_after_dedup=len(combined_candidates),
            critique_attempts=critique_attempts,
            critique_revised=critique_revised,
            qualification_warning_count=qualification_warning_count,
            qualification_warning_breakdown=qualification_warning_breakdown,
        )

        payload = {
            # Phase 1 (G-24) — schema versioning. Producer-side only in this
            # phase; consumer-side enforcement (MCP / frontend) lands in Phase 13.
            # Phase 2 — schema_version bumped to 2.0.1; adds `rag_status` block
            # and per-query `rag_citations` (under `discovery_plan.targets[*].maps_queries_with_citations`).
            "schema_version": SITESCOUT_REGISTRY_SCHEMA_VERSION,
            "sitescout_version": os.environ.get("SITESCOUT_VERSION", "git-sha:unknown"),
            "status": final_status,
            "run_ref": str(run_ref),
            "generated_at": datetime.now(UTC).isoformat(),
            "anchor_site": {"lat": float(anchor_lat), "lon": float(anchor_lon)},
            "target_bbox": target_bbox,
            "discovery_plan": resolved_plan,
            "location_context": resolved_plan.get("location_context", {}),
            "sector_priorities": resolved_plan.get("sector_priorities", []),
            "query_generation_mode": resolved_plan.get("query_generation_mode", resolved_plan.get("source")),
            # Phase 2 (G-03) — `rag_status` block. Always present on every
            # registry; carries `ingest_status` + `degradation` when RAG is
            # disabled or unavailable so the Decision Room can render the
            # reason in the provenance ribbon.
            "rag_status": rag_status if isinstance(rag_status, dict) else {
                "ingest_status": "degraded",
                "degradation": "rag_status not produced by sweep",
                "doc_count": 0,
                "sources": [],
                "embedding_model": os.getenv(
                    "WTB_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
                ),
                "index_hash": None,
                "ingested_at": None,
                "mode": "unknown",
            },
            "provider": provider_availability,
            "provider_health": self._provider_health_snapshot(),
            "message": (
                "Staged candidate registry generated."
                if provider_availability["status"] == "ready"
                else provider_availability["message"]
            ),
            "llm_scoring_enabled": resolved_allow_llm_scoring,
            "query_plan": query_plan,
            "inventory_fallback": inventory_discovery,
            "inventory_fallback_used": bool(inventory_discovery.get("inventory_fallback_used", False)),
            "synthetic_fallback_used": False,
            "data_availability": "real" if combined_candidates else "no_feedstock_in_region",
            "counts": {
                "total_candidates": len(combined_candidates),
                "provider_candidates": len(_triaged_provider_candidates),
                "inventory_candidates": len(_triaged_inventory_candidates),
                "approved": approval_counts["approved"],
                "rejected": approval_counts["rejected"],
                "needs_review": approval_counts["needs_review"],
                "pending_review": approval_counts["pending_review"],
                "triage_retained": len(_triaged_candidates),
                "triage_discarded": len(_all_raw_candidates) - len(_triaged_candidates),
                # Phase 1 (G-01) — count of rows rejected by the LocationIdentity
                # completeness gate. Surfaces in the Phase-6 health surface.
                "completeness_gate_rejected": gate_rejections,
                # Phase 3 (G-06) — dedup telemetry surfaced for the Decision Room.
                "dedup_raw": dedup_telemetry["raw_count"],
                "dedup_kept": dedup_telemetry["kept_count"],
                "dedup_duplicates": dedup_telemetry["duplicate_count"],
                "dedup_clusters": dedup_telemetry["cluster_count"],
                # Phase 6 (G-10 / G-14) — Constitutional critique telemetry.
                "critique_attempts": critique_attempts,
                "critique_revised": critique_revised,
                "qualification_warnings": qualification_warning_count,
                # Phase 7 (G-12) — persistent KG telemetry counters.
                "kg_upserted_entities": kg_upsert_summary.get("upserted_entities", 0),
                "kg_upserted_edges": kg_upsert_summary.get("upserted_edges", 0),
                "kg_links_attached": kg_links_attached_count,
                "kg_entity_count_after": kg_upsert_summary.get("entity_count_after", 0),
                "kg_edge_count_after": kg_upsert_summary.get("edge_count_after", 0),
                # Phase 9 (G-15) — streaming sidecar counter.
                "streaming_candidates_emitted": streaming_count,
            },
            # Phase 3 (G-06) — full cluster surface so the Decision Room can
            # render the "Show duplicates of this row" drawer per cluster.
            "dedup_clusters": dedup_clusters_summary,
            # Phase 4 (G-08) — per-tier telemetry from the progressive sweep.
            "sweep_tiers": sweep_tiers_telemetry,
            "sweep_final_stop_reason": tier_batch_result.final_stop_reason,
            "sweep_schedule_km": list(resolved_tier_schedule),
            "sweep_total_elapsed_ms": tier_batch_result.total_elapsed_ms,
            # Phase 6 (G-14) — unified health surface block.
            "sitescout_health": sitescout_health,
            # Phase 7 (G-11 / G-12) — persistent KG telemetry. Carries the
            # upsert summary + the cross-run KG state hash so consumers can
            # detect when the KG actually changed under their feet.
            "kg_telemetry": {
                **kg_upsert_summary,
                "kg_links_attached_count": kg_links_attached_count,
                "vector_store_backend": "faiss",  # Phase-7 default
                # Phase 15 (G-22) — per-run resolver counters so operators
                # can see whether cross-run entity resolution actually
                # merged anything vs. fell back to deterministic floor.
                "entity_resolution": (
                    self.graphrag_extractor.entity_resolver.telemetry.to_dict()
                    if getattr(self.graphrag_extractor, "entity_resolver", None) is not None
                    else {"resolutions": 0, "method_counts": {}}
                ),
                # Roadmap 4.2 (Step 8) — cross-run discovery seeding yield.
                # Counts how many entities were lifted from the persistent
                # KG into this run's discovery surface before BrightData /
                # Maps qualifier work began. A non-zero value is direct
                # evidence of compound learning across runs.
                "seed_yield": int(
                    getattr(self, "_kg_seed_dossier", {}).get("seed_yield", 0)
                    if getattr(self, "_kg_seed_dossier", None) is not None
                    else 0
                ),
            },
            # Phase 9 (G-15) — streaming sidecar pointer + count. The
            # canonical artifact still gates ALNS via Cognitive Circuit
            # Breaker; the sidecar is purely additive for the Decision Room.
            "streaming_artifact": streaming_artifact_relpath,
            "streaming": {
                "ndjson_path": streaming_artifact_relpath,
                "candidate_count": streaming_count,
                "is_finalized": True,
            },
            # Phase 14 (G-21) — facility-verifier per-run telemetry. Lets
            # operators see at a glance whether the verification layer
            # actually ran and how many candidates produced a real
            # satellite-confirmed match vs. offline-default vs. degraded.
            "verification_telemetry": self.facility_verifier.telemetry.to_dict(),
            # Phase 16 (G-23) — seasonality estimator per-run telemetry.
            # `coverage_ratio` directly answers the G-23 acceptance:
            # ≥ 80% of pome/food_waste/poultry carry a non-default
            # profile.
            "seasonality_telemetry": self.candidate_qualifier.seasonality_estimator.telemetry.to_dict(),
            # Polyglot Sourcing — per-run language + translation
            # telemetry. Operators see at a glance which language(s)
            # the run sourced evidence in.
            "polyglot_telemetry": (
                self.polyglot_sourcing.telemetry.to_dict()
                if getattr(self, "polyglot_sourcing", None) is not None
                else None
            ),
            # SAR Sentinel-1 — verifier telemetry mirrors the optical
            # surface so operators can compare cloud-blocked vs.
            # radar-confirmed match rates.
            "sar_verification_telemetry": (
                self.sar_verifier.telemetry.to_dict()
                if getattr(self, "sar_verifier", None) is not None
                else None
            ),
            # Phase 17.10-F — per-step pipeline telemetry. Each pipeline
            # stage (sweep, brave, triage, qualify, dedup, enrichment,
            # satellite_verify, sar_verify, graphrag, kg_inject) shows
            # its status/duration_ms/metrics here so operators can see
            # at a glance which step degraded or skipped without trawling
            # the run log.
            "step_telemetry": (
                self._step_telemetry.to_dict()
                if getattr(self, "_step_telemetry", None) is not None
                else {}
            ),
            "candidates": combined_candidates,
            "market_dynamics_section": _market_dynamics_section,
        }
        registry_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        logger.info(
            "SiteScout staged registry written | run_ref=%s | status=%s | total_candidates=%s | approved=%s",
            run_ref,
            final_status,
            len(combined_candidates),
            approval_counts["approved"],
        )
        return payload

    def hunt_market(self, country: str, district: str | None = None, testing_mode: bool = False) -> dict:
        """Deploy the agent to research a country (optionally a specific district) and generate a hyper-local business context."""
        location_label = f"{district}, {country}" if district else country
        logger.info("Deploying SiteScout for: %s | testing_mode=%s", location_label, testing_mode)
        if testing_mode:
            os.environ["WTB_TESTING_MODE"] = "1"
        llm = self._ensure_llm()

        # Base country-level queries (always run)
        search_queries = [
            f"{country} corporate tax rate renewable energy biogas",
            f"{country} electricity tariff EUR MWh industrial grid price",
            f"{country} livestock manure gate fee waste treatment biogas",
            f"{country} food processing wastewater gate fee biogas",
            f"{country} biomethane subsidy feed-in tariff renewable gas",
        ]

        # District-level hyper-local queries (added when district is specified)
        if district:
            search_queries += [
                f"{district} {country} industrial electricity tariff kWh 2025",
                f"{district} {country} feed-in tariff biogas biomethane renewable gas",
                f"{district} {country} industrial land price waste treatment plant",
                f"{district} {country} organic wastewater gate fee waste disposal ton",
                f"{district} {country} carbon credit price tCO2",
                f"{district} {country} livestock manure disposal gate fee ton biogas",
            ]

        search_snippets: list[str] = []
        for query in search_queries:
            result = self._search_web_with_fallback(query, count=5, testing_mode=testing_mode)
            snippet = str(result.get("snippet_preview", "")).strip()
            if not snippet:
                logger.warning(
                    "SiteScout web search returned no snippet for query '%s'. Provider=%s status=%s message=%s",
                    query,
                    result.get("provider"),
                    result.get("status"),
                    result.get("message"),
                )
                continue
            provider_label = str(result.get("provider", self.web_search_provider.provider_name))
            search_snippets.append(f"QUERY: {query}\nPROVIDER: {provider_label}\nRESULTS:\n{snippet}")

        # Build synthesis system prompt from retrieved evidence only.
        system_content = (
            "You are an elite Deal Sourcing Agent for an international Waste-to-Biomethane fund. "
            "Synthesize the market evidence into a concise but rigorous financial market note. "
            "Focus on corporate tax, electricity tariffs, gate fees for local organic residues, "
            "and any biogas or biomethane subsidies. "
            "For hyper-local district analysis, also extract feed-in tariff rates, "
            "industrial land prices, and carbon credit prices in the local currency when available. "
            "Always convert local currency figures to EUR using the stated exchange rate."
        )

        analysis_prompt = ChatPromptTemplate.from_messages([
            ("system", system_content),
            (
                "user",
                "Target location: {location_label}\n\nSearch evidence:\n{search_evidence}\n\n"
                "Write a structured analyst summary with the most defensible figures and caveats. "
                "Include specific local-currency values for electricity tariff, FiT rate, land price, "
                "organic-residue gate fees, and carbon credit price where available."
            ),
        ])
        analysis_text = llm.invoke(
            analysis_prompt.format_messages(
                location_label=location_label,
                search_evidence="\n\n".join(search_snippets) if search_snippets else "No web evidence was retrieved.",
            )
        ).content

        logger.info("Market intelligence gathered for %s. Extracting structured context...", location_label)

        structured_llm = llm.with_structured_output(SyntheticBusinessContext)
        structured_context = structured_llm.invoke(
            f"Based on this market analysis for {location_label}, extract the strict numerical values. "
            f"For local-currency conversions use eur_local_exchange_rate only when the source currency matches the country pack's currency.iso; otherwise leave the local-currency fields at 0. "
            f"Store any local-currency-denominated values in their native units (see country_pack.currency.iso):\n\n{analysis_text}"
        )

        # All numeric fields go into pricing_context so registry_builder.py picks them up via its
        # existing pricing_context.update() logic — no registry_builder changes needed for propagation.
        payload = {
            "metadata": {
                "source": "Autonomous Site Scout Agent - Hyper-Local" if district else "Autonomous Site Scout Agent",
                "country": structured_context.country,
                "district": structured_context.district or district or "",
                "market_insights": structured_context.market_insights,
                "subsidies_available": structured_context.subsidies_available,
            },
            "pricing_context": {
                "electricity_tariff_eur_mwh": structured_context.electricity_tariff_eur_mwh,
                "corporate_tax_rate_pct": structured_context.corporate_tax_rate_pct,
                "poultry_gate_fee_eur_ton": structured_context.poultry_gate_fee_eur_ton,
                "pome_gate_fee_eur_ton": structured_context.pome_gate_fee_eur_ton,
                "fit_rate_local_kwh": structured_context.fit_rate_local_kwh,
                "land_price_local_acre": structured_context.land_price_local_acre,
                "carbon_credit_price_local_tco2": structured_context.carbon_credit_price_local_tco2,
                "eur_local_exchange_rate": structured_context.eur_local_exchange_rate,
            },
        }

        district_part = f"_{district.lower().replace(' ', '_')}" if district else ""
        output_file = self.output_dir / f"{country.lower().replace(' ', '_')}{district_part}_business_context.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4)

        logger.info("Hyper-local context for %s written to %s", location_label, output_file.name)
        return payload


if __name__ == "__main__":
    hunter = SiteScoutAgent()
    hunter.hunt_market("Spain", district="Sevilla")
