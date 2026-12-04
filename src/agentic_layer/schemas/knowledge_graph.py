"""KG schemas — Phase 7 (G-12) supply-chain Knowledge Graph contract.

Pydantic-typed records for the persistent supply-chain KG. The schemas mirror
the documented Postgres schema in reference plan §8 G-12 so the in-process
JSON adapter and a future pgvector-backed adapter share the same contract.

Reference: docs-vault:docs/08-knowledge/wtb/improvement-plan/2026-05-09_sitescout-improvement-plan.md §8 G-12.
"""
from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.agentic_layer.schemas.provenance import GRAPHRAG_PREDICATES

# ---------------------------------------------------------------------------
# Allowed enums
# ---------------------------------------------------------------------------

KG_ENTITY_TYPES: set[str] = {
    "company",
    "facility",
    "region",
    "feedstock_type",
    "technology",
}


# ---------------------------------------------------------------------------
# Identity helpers
# ---------------------------------------------------------------------------

_LEGAL_SUFFIXES = {
    "sdn",
    "bhd",
    "berhad",
    "pte",
    "ltd",
    "llp",
    "llc",
    "inc",
    "corp",
    "co",
    "company",
    "gmbh",
    "ag",
    "sa",
    "spa",
    "srl",
    "bv",
    "nv",
    "plc",
    "limited",
}
_WORD_RE = re.compile(r"[A-Za-z0-9]+", re.UNICODE)


def normalize_canonical_name(value: str) -> str:
    """Strip legal suffixes and lower-case. Mirrors the Phase-3 dedup
    normalizer so a single company has one stable `entity_id` across runs."""
    if not value:
        return ""
    tokens = [tok.lower() for tok in _WORD_RE.findall(value)]
    tokens = [tok for tok in tokens if tok not in _LEGAL_SUFFIXES]
    return " ".join(tokens)


# Free-text country name → ISO-3166 alpha-2. Naively slicing ``name[:2]`` mis-keys
# every entity (``"CountryA"`` → ``"MA"`` = Morocco), forking the KG into duplicate
# nodes for the same facility. Coerce names properly before deriving an entity id.
_COUNTRY_NAME_TO_ISO2: dict[str, str] = {
    "COUNTRYA": "MY", "COUNTRYD": "ID", "COUNTRYE": "TH", "COUNTRYB": "VN",
    "COUNTRYF": "PH", "COUNTRYC": "SG", "COUNTRYG": "KH", "COUNTRYH": "LA",
    "COUNTRYI": "MM", "COUNTRYJ": "BN", "TIMOR-LESTE": "TL", "BRAZIL": "BR",
    "INDIA": "IN", "CHINA": "CN", "JAPAN": "JP", "SOUTH KOREA": "KR",
}


def coerce_country_iso2(country: str | None, *, default: str = "MY") -> str:
    """Coerce a free-text country to ISO-3166 alpha-2.

    A full name maps via the table; a bare 2-letter code passes through; an empty
    value yields ``default``. Never the buggy ``name[:2]`` (which mapped
    "CountryA" → "MA"). Used by every path that derives an entity id so the same
    facility keys to one node across the seed + discovery write-back."""
    s = (country or "").strip().upper()
    if not s:
        return default
    if s in _COUNTRY_NAME_TO_ISO2:
        return _COUNTRY_NAME_TO_ISO2[s]
    if len(s) == 2:
        return s
    return default


def derive_entity_id(*, country_iso2: str | None, canonical_name: str) -> str:
    """Deterministic UUID5 from `(country_iso2, normalized_canonical_name)`.

    Identical inputs → identical entity_id across runs. Reference plan §8
    G-22 will upgrade entity-resolution with embedding match + LLM
    disambiguation; Phase-7 ships the deterministic floor so the KG
    accumulates correctly across runs without false splits.
    """
    country = (country_iso2 or "XX").strip().upper()[:2]
    normalized = normalize_canonical_name(canonical_name or "")
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{country}::{normalized}"))


def derive_edge_id(*, subject_id: str, predicate: str, object_id: str) -> str:
    """Deterministic UUID5 from the triplet — same triplet from a different
    run merges onto the same edge with `evidence_run_refs` extended."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{subject_id}::{predicate}::{object_id}"))


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class KGEntity(BaseModel):
    """One node in the persistent supply-chain KG.

    `entity_id` is deterministic via `derive_entity_id`. The KGStore upsert
    merges by entity_id; `first_seen_run_ref` is set on creation and
    `last_seen_run_ref` is updated on every observation.

    Phase 17.13-B — `industry_code`, `lat`, `lon`, `address_line`,
    `volume_tpd_known`, `source_ids` are additive metadata fields. Every
    field already lives on the candidate row that triggers the upsert;
    Phase-15 EntityResolver just wasn't carrying them across the
    upsert boundary. Now an entity's row in the KG is operator-grade
    on its own (industry classification + coordinates + known tonnage
    when an inventory row contributed it).
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    entity_id: str = Field(min_length=1)
    canonical_name: str = Field(min_length=1)
    entity_type: str
    country_iso2: str | None = None
    feedstock_category: str | None = None
    first_seen_run_ref: str | None = None
    last_seen_run_ref: str | None = None
    aliases: list[str] = Field(default_factory=list)
    # Phase 17.13-B — operator-grade metadata.
    industry_code: str | None = None
    industry_label: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    address_line: str | None = None
    locality: str | None = None
    region: str | None = None
    # P3 — geocoding canonicalization for cross-run dedup. `place_id` is a
    # stable Google identifier; `formatted_address` is the canonical address
    # string. Both are optional dedup signals (blocking-key use is a later
    # phase); they default None so existing KG rows load unchanged.
    formatted_address: str | None = None
    place_id: str | None = None
    volume_tpd_known: float | None = None  # set when an inventory row contributed
    # Provenance: which discovery / inventory source(s) created this entity.
    source_ids: list[str] = Field(default_factory=list)
    # Google geo-context (M6 GoogleGeoEnricher; all optional, populated only when
    # the relevant WTB_GOOGLE_*_ENABLED flag + key are present). Persisted by the
    # JSON + Neo4j backends; Postgres carries them once its columns are migrated.
    elevation_m: float | None = None  # Elevation API — DEM metres (gradient costing)
    air_quality_aqi: int | None = None  # Air Quality API — ambient AQI (ESG / Environmental rule)
    solar_yearly_kwh: float | None = None  # Solar API — rooftop yearly DC kWh (ESG optionality)
    validated_address: str | None = None  # Address Validation API — canonical formatted address
    # Curated cockpit/report assessment fields (the entity's *latest* discovery
    # signal; last-seen wins). Populated by the cross-run write-back from the
    # per-run candidate registry so the /swarm cards + Report tab are operator-grade
    # without a per-run join. All optional → existing KG rows load unchanged.
    estimated_t_per_month: float | None = None  # latest capacity estimate (tonnes/month)
    tonnage_citation: str | None = None  # evidence sentence backing the capacity estimate
    website: str | None = None
    phone: str | None = None
    evidence_url: str | None = None  # primary evidence link (e.g. Google Maps / source)
    waste_relevance_score: float | None = None  # specialist relevance score (0–1)
    confidence_score: float | None = None  # qualification confidence (0–1)
    assessment_summary: str | None = None  # short reasoning summary (capped ~280 chars)
    rating: float | None = None  # provider rating (Google), when available
    reviews_count: int | None = None  # provider review count, when available

    @field_validator("entity_type")
    @classmethod
    def _validate_entity_type(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in KG_ENTITY_TYPES:
            raise ValueError(
                f"entity_type must be one of {sorted(KG_ENTITY_TYPES)}; got {value!r}"
            )
        return cleaned

    @field_validator("country_iso2")
    @classmethod
    def _validate_country(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().upper()
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError(f"country_iso2 must be a 2-letter ISO code; got {value!r}")
        return cleaned

    def to_serializable(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class KGEdge(BaseModel):
    """One directed edge in the persistent supply-chain KG.

    Predicate set is fixed at the four documented predicates. Confidence is
    averaged across observations; `evidence_run_refs` accumulates which runs
    observed this triplet.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    edge_id: str = Field(min_length=1)
    subject_id: str = Field(min_length=1)
    predicate: str
    object_id: str = Field(min_length=1)
    evidence_run_refs: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    last_observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("predicate")
    @classmethod
    def _validate_predicate(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned not in GRAPHRAG_PREDICATES:
            raise ValueError(
                f"predicate must be one of {sorted(GRAPHRAG_PREDICATES)}; got {value!r}"
            )
        return cleaned

    @field_validator("confidence")
    @classmethod
    def _validate_confidence(cls, value: float) -> float:
        if not (0.0 <= value <= 1.0):
            raise ValueError(f"confidence must be in [0.0, 1.0]; got {value}")
        return float(value)

    def to_serializable(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class KGEdgeRef(BaseModel):
    """Lightweight reference attached to staged candidates under `kg_links`.

    Carries only what the Decision Room needs to render the cross-run
    competitor / corridor view. Full edge details remain in the KG store.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    edge_id: str
    subject_id: str
    predicate: str
    object_id: str
    object_canonical_name: str
    confidence: float
    evidence_run_refs: list[str] = Field(default_factory=list)
    role: str = Field(description="'subject' or 'object' — this candidate's side of the edge")

    @field_validator("predicate")
    @classmethod
    def _validate_predicate(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned not in GRAPHRAG_PREDICATES:
            raise ValueError(
                f"predicate must be one of {sorted(GRAPHRAG_PREDICATES)}; got {value!r}"
            )
        return cleaned

    @field_validator("role")
    @classmethod
    def _validate_role(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in {"subject", "object"}:
            raise ValueError(f"role must be 'subject' or 'object'; got {value!r}")
        return cleaned

    def to_serializable(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class KGHint(BaseModel):
    """Cross-run hint surfaced in `discovery_plan.kg_hints`.

    The hint is a short, structured view the discovery plan can use to
    pre-seed queries (e.g. "Acme Mill is a known POME competitor in MY —
    consider expanding queries that find it again or its corridor").
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    entity_id: str
    canonical_name: str
    entity_type: str
    country_iso2: str | None = None
    feedstock_category: str | None = None
    related_predicates: list[str] = Field(default_factory=list)
    related_run_count: int = 0

    def to_serializable(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
