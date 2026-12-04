"""Global feedstock discovery heuristics for coordinate-anchored sourcing.

Reference documents are used as transferable process knowledge: one wet,
carbon-rich residue class and one nitrogen-rich co-substrate class. The
generated targets are search intents, not local spatial facts.
"""
from __future__ import annotations

from datetime import UTC, datetime
import functools
import json
import os
import re
from typing import Any

PLAN_VERSION = "global_oracle_heuristic_v1"

CARBON_TARGET_ID = "carbon_rich_liquid_equivalent"
NITROGEN_TARGET_ID = "nitrogen_rich_manure_equivalent"

_COUNTRY_SECTOR_PRIORITIES: dict[str, list[str]] = {
    # Southeast Asia
    "MY": ["palm oil", "poultry", "rubber", "rice", "livestock", "aquaculture", "food processing", "industrial wastewater"],
    "ID": ["palm oil", "rubber", "rice", "poultry", "aquaculture", "livestock", "food processing", "industrial wastewater"],
    "TH": ["rice", "cassava", "sugar", "rubber", "poultry", "livestock", "food processing", "industrial wastewater"],
    "VN": ["rice", "cassava", "seafood processing", "sugar", "poultry", "livestock", "food processing", "industrial wastewater"],
    "PH": ["rice", "sugar", "coconut", "poultry", "aquaculture", "food processing", "industrial wastewater"],
    "SG": ["food processing", "industrial wastewater", "slaughterhouse", "brewery", "dairy"],
    # South Asia
    "IN": ["rice", "sugar cane", "dairy", "poultry", "livestock", "distillery", "food processing", "industrial wastewater"],
    "BD": ["rice", "poultry", "leather tannery", "food processing", "industrial wastewater"],
    # East Asia
    "CN": ["pig farms", "poultry", "rice", "food processing", "dairy", "slaughterhouse", "industrial wastewater"],
    "JP": ["food processing", "dairy", "slaughterhouse", "brewery", "industrial wastewater"],
    "KR": ["food processing", "pig farms", "poultry", "dairy", "industrial wastewater"],
    # Europe
    "ES": ["olive oil", "wine", "pig farms", "poultry", "dairy", "fruit processing", "vegetable processing", "slaughterhouse"],
    "PT": ["olive oil", "wine", "pig farms", "poultry", "dairy", "cork processing", "slaughterhouse"],
    "IT": ["olive oil", "wine", "dairy", "pig farms", "poultry", "fruit processing", "slaughterhouse"],
    "FR": ["wine", "sugar beet", "dairy", "pig farms", "poultry", "food processing", "slaughterhouse"],
    "DE": ["sugar beet", "pig farms", "poultry", "dairy", "brewery", "food processing", "slaughterhouse"],
    "NL": ["pig farms", "dairy", "poultry", "food processing", "slaughterhouse"],
    "PL": ["pig farms", "dairy", "sugar beet", "poultry", "food processing", "slaughterhouse"],
    "GB": ["dairy", "pig farms", "poultry", "food processing", "brewery", "slaughterhouse"],
    # Latin America
    "BR": ["sugar cane", "cassava", "poultry", "livestock", "pig farms", "dairy", "food processing", "slaughterhouse"],
    "CO": ["sugar cane", "palm oil", "poultry", "livestock", "dairy", "food processing"],
    "MX": ["sugar cane", "agave", "poultry", "livestock", "dairy", "food processing", "slaughterhouse"],
    "AR": ["livestock", "dairy", "pig farms", "poultry", "sugar cane", "food processing", "slaughterhouse"],
    # Middle East & North Africa
    "SA": ["dates", "dairy", "poultry", "slaughterhouse", "food processing"],
    "MA": ["olive oil", "dairy", "poultry", "livestock", "food processing"],
    "EG": ["sugar cane", "rice", "dairy", "poultry", "livestock", "food processing"],
    "TR": ["olive oil", "dairy", "pig farms", "poultry", "fruit processing", "food processing"],
    # Sub-Saharan Africa
    "NG": ["palm oil", "cassava", "poultry", "livestock", "dairy", "food processing"],
    "KE": ["dairy", "poultry", "livestock", "tea processing", "sugar cane", "food processing"],
    "ZA": ["dairy", "poultry", "pig farms", "sugar cane", "wine", "food processing", "slaughterhouse"],
    # North America
    "US": ["corn ethanol", "pig farms", "poultry", "dairy", "food processing", "slaughterhouse", "brewery"],
    "CA": ["dairy", "pig farms", "poultry", "food processing", "brewery", "slaughterhouse"],
    # Oceania
    "AU": ["dairy", "livestock", "pig farms", "poultry", "sugar cane", "wine", "food processing", "slaughterhouse"],
    # Fallback
    "GLOBAL": ["food processing", "poultry", "livestock", "dairy", "slaughterhouse", "brewery", "industrial wastewater", "aquaculture"],
}

# Runtime override table — SiteScout can inject web-discovered priorities per run
_DYNAMIC_SECTOR_OVERRIDES: dict[str, list[str]] = {}


def inject_dynamic_sector_priorities(country_code: str, priorities: list[str]) -> None:
    """Override sector priorities for a specific country for the current process lifetime.

    Called by SiteScout after web research to inject locally-verified feedstock
    intelligence. Does not mutate the static dict — uses a separate override table
    so the static baseline is always recoverable.

    Args:
        country_code: ISO 3166-1 alpha-2 code (e.g. "MY", "FR") or "GLOBAL".
        priorities: Ordered list of sector labels. First entry = highest priority.
    """
    if country_code and isinstance(priorities, list) and priorities:
        _DYNAMIC_SECTOR_OVERRIDES[country_code.upper()] = [str(p) for p in priorities if p]

_SECTOR_QUERY_EXPANSIONS: dict[str, list[str]] = {
    "palm oil": ["palm oil mill", "palm oil refinery", "palm kernel mill", "oil palm processing plant"],
    "olive oil": ["olive mill", "olive oil mill", "olive pomace plant"],
    "rubber": ["rubber processing plant", "latex processing plant"],
    "rice": ["rice mill", "rice husk processing", "rice processing plant"],
    "cassava": ["cassava starch factory", "tapioca starch factory"],
    "sugar": ["sugar mill", "molasses distillery"],
    "wine": ["winery", "grape pomace processing"],
    "brewery": ["brewery", "brewery wastewater"],
    "poultry": ["poultry farm", "chicken farm", "egg farm"],
    "pig farms": ["pig farm", "swine farm", "pork processing plant"],
    "livestock": ["livestock farm", "feedlot", "cattle farm"],
    "dairy": ["dairy farm", "dairy processing plant"],
    "aquaculture": ["fish farm", "aquaculture farm", "fish processing plant"],
    "food processing": ["food processing plant", "fruit processing plant", "vegetable processing plant"],
    "fruit processing": ["fruit processing plant", "juice factory"],
    "vegetable processing": ["vegetable processing plant", "canning factory"],
    "slaughterhouse": ["slaughterhouse", "meat processing plant", "rendering plant"],
    "industrial wastewater": ["industrial wastewater treatment plant", "organic wastewater treatment plant"],
}


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _safe_float(value: Any, default: float | None = None) -> float | None:
    try:
        if value in (None, ""):
            return default
        return float(value)
    except Exception:
        return default


def _coerce_anchor_site(anchor_site: Any) -> dict[str, float] | None:
    if isinstance(anchor_site, dict):
        lat = _safe_float(anchor_site.get("lat"))
        lon = _safe_float(anchor_site.get("lon"))
    elif isinstance(anchor_site, (tuple, list)) and len(anchor_site) >= 2:
        lat = _safe_float(anchor_site[0])
        lon = _safe_float(anchor_site[1])
    else:
        return None
    if lat is None or lon is None:
        return None
    return {"lat": float(lat), "lon": float(lon)}


def infer_location_context(anchor_site: Any = None, locality_label: str | None = None) -> dict[str, Any]:
    """Infer a conservative location context without adding a geocoder dependency."""
    anchor = _coerce_anchor_site(anchor_site)
    label = str(locality_label or "").strip()
    country_code = ""
    country = "Unresolved"
    region_label = label or "Coordinate anchor"
    if anchor:
        lat = anchor["lat"]
        lon = anchor["lon"]
        # Southeast Asia
        if 0.8 <= lat <= 7.5 and 99.0 <= lon <= 120.0:
            country_code, country = "MY", "CountryA"
        elif 1.1 <= lat <= 1.5 and 103.5 <= lon <= 104.1:
            country_code, country = "SG", "CountryC"
        elif -11.5 <= lat <= 6.5 and 95.0 <= lon <= 141.5:
            country_code, country = "ID", "CountryD"
        elif 5.0 <= lat <= 21.5 and 97.0 <= lon <= 106.0:
            country_code, country = "TH", "CountryE"
        elif 8.0 <= lat <= 23.5 and 102.0 <= lon <= 110.0:
            country_code, country = "VN", "CountryB"
        elif 4.5 <= lat <= 21.5 and 115.0 <= lon <= 127.0:
            country_code, country = "PH", "CountryF"
        # South Asia
        elif 6.5 <= lat <= 37.5 and 68.0 <= lon <= 97.5:
            country_code, country = "IN", "India"
        elif 20.0 <= lat <= 27.0 and 88.0 <= lon <= 93.0:
            country_code, country = "BD", "Bangladesh"
        # East Asia
        elif 18.0 <= lat <= 53.5 and 73.0 <= lon <= 135.0:
            country_code, country = "CN", "China"
        elif 24.0 <= lat <= 45.5 and 123.0 <= lon <= 146.0:
            country_code, country = "JP", "Japan"
        elif 33.0 <= lat <= 38.5 and 125.0 <= lon <= 130.0:
            country_code, country = "KR", "South Korea"
        # Europe
        elif 35.0 <= lat <= 44.5 and -10.0 <= lon <= 5.0:
            country_code, country = "ES", "Spain"
        elif 36.5 <= lat <= 42.5 and -9.5 <= lon <= -6.0:
            country_code, country = "PT", "Portugal"
        elif 35.5 <= lat <= 47.5 and 6.5 <= lon <= 19.0:
            country_code, country = "IT", "Italy"
        elif 41.0 <= lat <= 51.5 and -5.5 <= lon <= 10.0:
            country_code, country = "FR", "France"
        elif 47.0 <= lat <= 55.5 and 6.0 <= lon <= 15.5:
            country_code, country = "DE", "Germany"
        elif 49.0 <= lat <= 61.0 and -8.5 <= lon <= 2.5:
            country_code, country = "GB", "United Kingdom"
        elif 50.0 <= lat <= 55.0 and 14.0 <= lon <= 24.5:
            country_code, country = "PL", "Poland"
        elif 50.5 <= lat <= 53.6 and 3.4 <= lon <= 7.3:
            country_code, country = "NL", "Netherlands"
        # Latin America
        elif -34.0 <= lat <= 5.5 and -74.0 <= lon <= -34.0:
            country_code, country = "BR", "Brazil"
        elif -56.0 <= lat <= -22.0 and -73.5 <= lon <= -53.5:
            country_code, country = "AR", "Argentina"
        elif 14.0 <= lat <= 33.0 and -120.0 <= lon <= -86.0:
            country_code, country = "MX", "Mexico"
        elif -5.0 <= lat <= 13.0 and -79.0 <= lon <= -66.0:
            country_code, country = "CO", "Colombia"
        # Middle East & North Africa
        elif 16.0 <= lat <= 32.5 and 36.5 <= lon <= 56.0:
            country_code, country = "SA", "Saudi Arabia"
        elif 27.0 <= lat <= 36.0 and -13.5 <= lon <= -1.0:
            country_code, country = "MA", "Morocco"
        elif 22.0 <= lat <= 32.0 and 24.5 <= lon <= 37.5:
            country_code, country = "EG", "Egypt"
        elif 35.5 <= lat <= 42.5 and 25.5 <= lon <= 44.5:
            country_code, country = "TR", "Turkey"
        # Sub-Saharan Africa
        elif 4.0 <= lat <= 14.0 and 2.5 <= lon <= 15.0:
            country_code, country = "NG", "Nigeria"
        elif -5.0 <= lat <= 5.5 and 33.5 <= lon <= 42.5:
            country_code, country = "KE", "Kenya"
        elif -35.0 <= lat <= -22.0 and 16.5 <= lon <= 33.0:
            country_code, country = "ZA", "South Africa"
        # North America
        elif 24.5 <= lat <= 49.5 and -125.0 <= lon <= -66.5:
            country_code, country = "US", "United States"
        elif 42.0 <= lat <= 70.0 and -141.0 <= lon <= -52.5:
            country_code, country = "CA", "Canada"
        # Oceania
        elif -44.0 <= lat <= -10.0 and 113.0 <= lon <= 154.0:
            country_code, country = "AU", "Australia"
    if not country_code:
        country_code = "GLOBAL"
    # Dynamic overrides from SiteScout web research take precedence
    sector_priorities = list(
        _DYNAMIC_SECTOR_OVERRIDES.get(country_code)
        or _COUNTRY_SECTOR_PRIORITIES.get(country_code)
        or _COUNTRY_SECTOR_PRIORITIES["GLOBAL"]
    )
    return {
        "country": country,
        "country_code": None if country_code == "GLOBAL" else country_code,
        "region_label": region_label,
        "sector_priorities": sector_priorities,
        "resolution_source": "coordinate_bbox_heuristic" if anchor else "fallback",
    }


_LEGACY_DEFAULT_TARGETS: list[dict[str, Any]] = [
    {
        "target_id": CARBON_TARGET_ID,
        "thermo_role": "carbon_rich",
        "optimizer_category": "pome",
        "reference_feedstock": "Carbon-rich wet organic residue",
        "search_terms": [
            "vegetable oil mill",
            "olive mill",
            "fruit processing plant",
            "vegetable processing plant",
            "starch factory",
            "sugar mill",
            "brewery",
            "distillery",
            "food processing plant",
            "dairy processing plant",
            "slaughterhouse wastewater",
            "wastewater treatment organic sludge",
        ],
        "maps_queries": [
            "vegetable oil mill",
            "olive mill",
            "fruit processing plant",
            "vegetable processing plant",
            "starch factory",
            "sugar mill",
            "brewery",
            "distillery",
            "food processing plant",
            "dairy processing plant",
            "slaughterhouse wastewater",
            "organic wastewater treatment plant",
        ],
        "rationale": (
            "Search for transferable carbon-rich, wet organic process effluent "
            "and high-COD food-processing residues near the anchor."
        ),
    },
    {
        "target_id": NITROGEN_TARGET_ID,
        "thermo_role": "nitrogen_rich",
        "optimizer_category": "poultry",
        "reference_feedstock": "Poultry manure",
        "search_terms": [
            "poultry farm",
            "chicken farm",
            "egg farm",
            "livestock farm",
            "dairy farm",
            "slaughterhouse",
            "meat processing plant",
            "rendering plant",
            "fish processing plant",
        ],
        "maps_queries": [
            "poultry farm",
            "chicken farm",
            "egg farm",
            "livestock farm",
            "dairy farm",
            "slaughterhouse",
            "meat processing plant",
            "rendering plant",
            "fish processing plant",
        ],
        "rationale": (
            "Poultry manure is treated as transferable nitrogen-rich co-feedstock. "
            "Search for manure, animal-processing, and protein-processing residues "
            "that can rebalance carbon-rich substrates."
        ),
    },
]


@functools.lru_cache(maxsize=1)
def _known_categories() -> frozenset[str]:
    """P7 — Authoritative set of optimizer_category strings.

    Source of truth is the keyword corpus (one YAML per category at
    ``config/discovery_keywords/<cat>.yaml``). The specialist factory,
    the approval gate, and the discovery-plan generator all read from
    the same set so a new category is added by dropping in a YAML —
    not by editing five hardcoded allowlists.
    """
    try:
        from src.agentic_layer.config.keyword_corpus import load_corpus
        return frozenset(load_corpus().category_ids)
    except Exception:
        # Conservative fail-safe — preserves legacy behaviour when the
        # corpus hasn't loaded yet (early-bootstrap test contexts).
        return frozenset({"pome", "poultry"})


def reset_categories_cache() -> None:
    """Drop the corpus-derived category cache. Tests call this after
    monkey-patching env vars that change the active corpus."""
    _known_categories.cache_clear()


def _categories_to_emit() -> list[str]:
    """P7 — Manifest-aware active-category selector.

    Precedence (highest → lowest):

      1. **Manifest quotas** (``WTB_PER_CATEGORY_QUOTAS_JSON`` +
         ``WTB_QUOTA_STRATEGY``, set by ``pipeline_orchestrator`` from
         ``manifest.discovery.per_category_quotas``). When
         ``strategy='strict'``, only categories with ``quota > 0`` are
         emitted — POME=0, poultry=0 means the discovery layer scouts
         food_waste, municipal_organic, etc. instead.
      2. **Legacy env override** (``WTB_DISCOVERY_CATEGORIES`` —
         comma-separated). Preserved for replays that don't set the
         manifest env vars.
      3. **Corpus default** — every category the corpus YAML knows
         about. No hardcoded ``{pome, poultry}`` allowlist.

    Returns at least one category — falls back to ``["pome", "poultry"]``
    only when the corpus is unavailable AND no env vars are set (the
    early-bootstrap or unit-test path).
    """
    known = _known_categories()
    quota_raw = os.getenv("WTB_PER_CATEGORY_QUOTAS_JSON", "").strip()
    if quota_raw:
        try:
            parsed = json.loads(quota_raw)
        except Exception:  # noqa: BLE001
            parsed = None
        if isinstance(parsed, dict):
            strategy = os.getenv("WTB_QUOTA_STRATEGY", "fill_down").strip().lower()
            if strategy == "strict":
                active = [str(c).strip().lower()
                          for c, q in parsed.items()
                          if _safe_int(q) > 0]
            else:
                active = [str(c).strip().lower() for c in parsed.keys()]
            cats = [c for c in active if c in known]
            if cats:
                return cats
    raw = os.getenv("WTB_DISCOVERY_CATEGORIES", "").strip()
    if raw:
        env_cats = [c.strip().lower() for c in raw.split(",") if c.strip()]
        # P7 — also honour the strict-zero-quota filter when env-driven.
        # If both env vars are set with strategy=strict, drop quota=0
        # categories even on this fallback path.
        if quota_raw:
            try:
                parsed = json.loads(quota_raw)
            except Exception:
                parsed = None
            if isinstance(parsed, dict) and os.getenv("WTB_QUOTA_STRATEGY", "").strip().lower() == "strict":
                env_cats = [c for c in env_cats if _safe_int(parsed.get(c, 1)) > 0]
        if env_cats:
            return env_cats
    if known:
        return sorted(known)
    return ["pome", "poultry"]


def _safe_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _legacy_target(optimizer_category: str) -> dict[str, Any] | None:
    for entry in _LEGACY_DEFAULT_TARGETS:
        if entry["optimizer_category"] == optimizer_category:
            return dict(entry)
    return None


def _default_targets() -> list[dict[str, Any]]:
    """Build the discovery target list from the externalised corpus.

    For each category in :func:`_categories_to_emit`, we try the YAML
    corpus first; if it's missing or empty for that category, we fall
    back to the hardcoded :data:`_LEGACY_DEFAULT_TARGETS`. This keeps
    existing replays byte-identical while enabling new categories
    (food_waste, municipal_organic, agro_industrial, horeca_basin,
    heat_consumer, other_waste) by config flip.
    """
    from src.agentic_layer.config.keyword_corpus import load_corpus

    bundle = load_corpus()
    out: list[dict[str, Any]] = []
    for cat_name in _categories_to_emit():
        cat = bundle.get(cat_name)
        legacy = _legacy_target(cat_name)
        if cat is None:
            if legacy is not None:
                out.append(legacy)
            continue
        # Pull English synonyms; merge with legacy `maps_queries` so the
        # existing four-category runs return byte-identical query plans.
        en_terms = list((cat.languages.get("en", {}) or {}).get("synonyms", []) or [])
        if legacy:
            legacy_terms = list(legacy.get("maps_queries", []))
            for term in legacy_terms:
                if term not in en_terms:
                    en_terms.append(term)
        out.append({
            "target_id": cat.target_id,
            "thermo_role": cat.thermo_role,
            "optimizer_category": cat.optimizer_category,
            "reference_feedstock": (legacy or {}).get(
                "reference_feedstock", cat.raw.get("reference_feedstock", cat.category),
            ),
            "search_terms": en_terms,
            "maps_queries": en_terms,
            "rationale": (legacy or {}).get(
                "rationale",
                f"Search for {cat.category.replace('_', ' ')} feedstock around the anchor.",
            ),
            "corpus_source": "yaml",
        })
    return out


def build_default_feedstock_plan(
    *,
    anchor_site: Any = None,
    radius_km: float | None = None,
    locality_label: str | None = None,
    source: str = "deterministic_fallback",
    status: str = "fallback",
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    anchor = _coerce_anchor_site(anchor_site)
    location_context = infer_location_context(anchor_site=anchor, locality_label=locality_label)
    payload = {
        "version": PLAN_VERSION,
        "status": status,
        "source": source,
        "knowledge_mode": "transferred_knowledge",
        "generated_at": _now_iso(),
        "locality_label": str(locality_label or "").strip(),
        "anchor_site": anchor,
        "radius_km": _safe_float(radius_km, 50.0),
        "location_context": location_context,
        "sector_priorities": location_context["sector_priorities"],
        "query_generation_mode": source,
        "strategy_summary": (
            "Use the reference carbon/nitrogen co-digestion pattern as a heuristic: "
            "hunt for local carbon-rich wet organic residues and nitrogen-rich manure "
            "or protein-processing residues around the user-provided coordinate."
        ),
        "targets": _default_targets(),
        "warnings": list(warnings or []),
    }
    _apply_sector_priority_queries(payload)
    return payload


def _normalize_role(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in {"nitrogen", "nitrogen-rich", "nitrogen_rich", "n_rich"}:
        return "nitrogen_rich"
    return "carbon_rich" if normalized not in {"nitrogen_rich"} else normalized


def _optimizer_category_for_role(role: str, explicit: Any = None) -> str:
    """P7 — Honour any LLM-emitted category that the corpus knows about.

    Previous behaviour silently coerced every non-{pome, poultry}
    string back to "pome" or "poultry" via the thermo_role, which made
    HARD ZERO multi-category runs impossible (every food/dairy/slaughter
    candidate ended up tagged ``optimizer_category='pome'`` and was
    dropped by the strict-quota gate). The new rule: if the LLM emits a
    string that matches a corpus category, keep it; otherwise fall
    through to the role-based legacy heuristic so existing replays stay
    deterministic.
    """
    explicit_normalized = str(explicit or "").strip().lower()
    if explicit_normalized and explicit_normalized in _known_categories():
        return explicit_normalized
    # Legacy role-based fallback (preserves replay determinism for
    # plans that never set optimizer_category).
    return "poultry" if role == "nitrogen_rich" else "pome"


def _list_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = value
    else:
        values = []
    result: list[str] = []
    for item in values:
        safe = str(item).strip()
        if safe and safe not in result:
            result.append(safe)
    return result


def normalize_feedstock_plan(
    plan: dict[str, Any] | None,
    *,
    anchor_site: Any = None,
    radius_km: float | None = None,
    locality_label: str | None = None,
) -> dict[str, Any]:
    """Return a complete, safe discovery plan for SiteScout and preview use."""
    base = build_default_feedstock_plan(
        anchor_site=anchor_site,
        radius_km=radius_km,
        locality_label=locality_label,
    )
    if not isinstance(plan, dict) or not plan:
        return base

    merged = {**base, **plan}
    merged["version"] = str(merged.get("version") or PLAN_VERSION)
    merged["status"] = str(merged.get("status") or base["status"])
    merged["source"] = str(merged.get("source") or base["source"])
    merged["knowledge_mode"] = str(merged.get("knowledge_mode") or "transferred_knowledge")
    merged["generated_at"] = str(merged.get("generated_at") or _now_iso())
    merged["locality_label"] = str(merged.get("locality_label") or locality_label or "")
    merged["anchor_site"] = _coerce_anchor_site(merged.get("anchor_site")) or _coerce_anchor_site(anchor_site)
    merged["radius_km"] = _safe_float(merged.get("radius_km"), _safe_float(radius_km, 50.0))
    merged["warnings"] = _list_strings(merged.get("warnings"))
    location_context = merged.get("location_context")
    if not isinstance(location_context, dict):
        location_context = infer_location_context(anchor_site=merged["anchor_site"], locality_label=merged["locality_label"])
    merged["location_context"] = location_context
    merged["sector_priorities"] = _list_strings(merged.get("sector_priorities") or location_context.get("sector_priorities")) or _COUNTRY_SECTOR_PRIORITIES["GLOBAL"]
    merged["query_generation_mode"] = str(merged.get("query_generation_mode") or merged.get("source") or "deterministic_fallback")

    raw_targets = plan.get("targets")
    if not isinstance(raw_targets, list) or not raw_targets:
        merged["targets"] = base["targets"]
        _apply_sector_priority_queries(merged)
        return merged

    normalized_targets: list[dict[str, Any]] = []
    for index, raw_target in enumerate(raw_targets, start=1):
        if not isinstance(raw_target, dict):
            continue
        role = _normalize_role(raw_target.get("thermo_role"))
        target_id = str(raw_target.get("target_id") or raw_target.get("id") or f"{role}_target_{index}").strip()
        maps_queries = _list_strings(raw_target.get("maps_queries"))
        search_terms = _list_strings(raw_target.get("search_terms") or raw_target.get("local_equivalents"))
        if not maps_queries:
            maps_queries = search_terms
        if not search_terms:
            search_terms = maps_queries
        if not maps_queries and not search_terms:
            continue
        normalized_targets.append(
            {
                "target_id": target_id,
                "thermo_role": role,
                "optimizer_category": _optimizer_category_for_role(role, raw_target.get("optimizer_category")),
                "reference_feedstock": str(
                    raw_target.get("reference_feedstock")
                    or ("Poultry manure" if role == "nitrogen_rich" else "Carbon-rich wet organic residue")
                ),
                "search_terms": search_terms,
                "maps_queries": maps_queries,
                "rationale": str(raw_target.get("rationale") or raw_target.get("reasoning") or "").strip(),
            }
        )

    merged["targets"] = normalized_targets or base["targets"]
    _apply_sector_priority_queries(merged)
    return merged


def _apply_sector_priority_queries(plan: dict[str, Any]) -> None:
    # P9.B-fix · H1 — Skip sector-priority expansion when the plan was
    # generated by a category-aware source (LLM Scout or corpus
    # fallback). The expansion is legacy 2-target-era logic that bins
    # every "carbon_rich" priority (palm, rubber, rice, food processing,
    # etc.) onto every carbon_rich target — which silently re-pollutes
    # the POME target with non-palm queries AFTER the P9.B-fix F2
    # validator has just removed them. The 6-category world emits
    # per-target queries directly; the legacy expansion is no longer
    # needed and actively harmful.
    source = str(plan.get("source") or "").strip().lower()
    if source in {
        "llm_coordinate_scout",
        "corpus_fallback_after_llm_failure",
    }:
        return
    priorities = _list_strings(plan.get("sector_priorities"))
    if not priorities:
        return
    for target in plan.get("targets", []):
        if not isinstance(target, dict):
            continue
        role = str(target.get("thermo_role", "")).lower()
        current_queries = _list_strings(target.get("maps_queries"))
        priority_queries: list[str] = []
        for sector in priorities:
            lowered_sector = sector.lower()
            expansions = _SECTOR_QUERY_EXPANSIONS.get(lowered_sector, [])
            is_nitrogen = any(token in lowered_sector for token in ("poultry", "livestock", "dairy", "aquaculture", "pig", "slaughter"))
            if role == "nitrogen_rich" and not is_nitrogen:
                continue
            if role != "nitrogen_rich" and is_nitrogen and lowered_sector not in {"slaughterhouse"}:
                continue
            for query in expansions:
                if query not in priority_queries:
                    priority_queries.append(query)
        merged_queries = priority_queries + [query for query in current_queries if query not in priority_queries]
        if merged_queries:
            target["maps_queries"] = merged_queries
            target["search_terms"] = _list_strings(target.get("search_terms")) + [
                query for query in priority_queries if query not in _list_strings(target.get("search_terms"))
            ]


def queries_from_feedstock_plan(plan: dict[str, Any] | None) -> list[str]:
    normalized = normalize_feedstock_plan(plan)
    queries: list[str] = []
    for target in normalized.get("targets", []):
        for query in _list_strings(target.get("maps_queries")):
            if query not in queries:
                queries.append(query)
    return queries


def target_for_query(plan: dict[str, Any] | None, query: str) -> dict[str, Any]:
    normalized = normalize_feedstock_plan(plan)
    safe_query = str(query or "").strip().lower()
    for target in normalized.get("targets", []):
        queries = [item.lower() for item in _list_strings(target.get("maps_queries")) + _list_strings(target.get("search_terms"))]
        if safe_query in queries:
            return dict(target)
    for target in normalized.get("targets", []):
        for token in re.findall(r"[a-z0-9]+", safe_query):
            if token and any(token in candidate.lower() for candidate in _list_strings(target.get("maps_queries"))):
                return dict(target)
    targets = list(normalized.get("targets", []))
    return dict(targets[0]) if targets else dict(_default_targets()[0])


def infer_feedstock_plan(
    *,
    anchor_site: Any = None,
    radius_km: float | None = None,
    locality_label: str | None = None,
    enable_rag: bool = True,
) -> dict[str, Any]:
    """Infer a discovery plan, using RAG only when explicitly enabled/configured."""
    fallback = build_default_feedstock_plan(
        anchor_site=anchor_site,
        radius_km=radius_km,
        locality_label=locality_label,
    )
    if not enable_rag or os.getenv("WTB_ENABLE_RAG", "0").strip() in {"0", "false", "False"}:
        return fallback
    try:
        from src.agentic_layer.rag_knowledge_base import CorporateKnowledgeBase

        return CorporateKnowledgeBase().infer_feedstock_hunt_plan(
            anchor_site=anchor_site,
            radius_km=radius_km,
            locality_label=locality_label,
        )
    except Exception as exc:
        fallback["warnings"].append(f"RAG heuristic inference unavailable: {exc}")
        return fallback
