"""Public-registry enrichers for specialists.

Each enricher exposes a `lookup(candidate) -> dict | None` method that
returns size-proxy fields (e.g. {"ffb_t_per_hour": 60}) when the
candidate matches a known operator in the public registry.

The `RegistryFanOut` runs every registered enricher in parallel and
returns a cross-registry consensus verdict.
"""
from __future__ import annotations

from src.agentic_layer.specialists.enrichers._base import PublicRegistryEnricher
from src.agentic_layer.specialists.enrichers.agencys_enricher import AgencySEnricher
from src.agentic_layer.specialists.enrichers.gleif_enricher import GleifEnricher
from src.agentic_layer.specialists.enrichers.bodyc_enricher import BodyCEnricher
from src.agentic_layer.specialists.enrichers.bodyb_enricher import BodyBEnricher
from src.agentic_layer.specialists.enrichers.opencorporates_enricher import (
    OpenCorporatesEnricher,
)
from src.agentic_layer.specialists.enrichers.registry_fanout import (
    FanOutVerdict,
    RegistryFanOut,
    RegistryHit,
    get_registry_fanout,
)
from src.agentic_layer.specialists.enrichers.bodya_enricher import BodyAEnricher
from src.agentic_layer.specialists.enrichers.sentinel2_size_enricher import (
    Sentinel2SizeEnricher,
    get_sentinel2_size_enricher,
)
from src.agentic_layer.specialists.enrichers.bodyd_enricher import BodyDEnricher
from src.agentic_layer.specialists.enrichers.wikidata_enricher import (
    WikidataEnricher,
)

__all__ = [
    "PublicRegistryEnricher",
    "BodyBEnricher",
    "BodyAEnricher",
    "BodyCEnricher",
    "BodyDEnricher",
    "AgencySEnricher",
    "Sentinel2SizeEnricher",
    "get_sentinel2_size_enricher",
    "RegistryFanOut",
    "RegistryHit",
    "FanOutVerdict",
    "get_registry_fanout",
    # S2 — Universal Entity Resolver enrichers.
    "WikidataEnricher",
    "OpenCorporatesEnricher",
    "GleifEnricher",
]
