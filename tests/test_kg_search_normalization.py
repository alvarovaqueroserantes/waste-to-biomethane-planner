"""kg_search facet normalization — the bug the swarm hit (country='CountryA',
feedstock='POME', verbose query) must now return the right entities.
"""
from __future__ import annotations

from pathlib import Path

from src.agentic_layer.schemas.knowledge_graph import KGEntity, derive_entity_id
from src.agentic_layer.services.kg_store import KGStore
from src.api.kg_service import kg_search


def _store(tmp_path: Path) -> KGStore:
    store = KGStore(store_path=tmp_path / "kg.json")
    rows = [
        ("PeerC Mill", "MY", "pome"),
        ("Peer B Palm Estate", "MY", "pome"),
        ("CITYA Poultry Co", "MY", "poultry"),
        ("CityJ Foods", "TH", "food_waste"),
    ]
    for name, iso2, feed in rows:
        store.upsert_entity(
            KGEntity(
                entity_id=derive_entity_id(country_iso2=iso2, canonical_name=name),
                canonical_name=name, entity_type="company", country_iso2=iso2,
                feedstock_category=feed, first_seen_run_ref="t", waste_relevance_score=0.7,
            ),
            run_ref="t",
        )
    return store


def test_full_country_name_and_uppercase_feedstock_match(tmp_path: Path) -> None:
    # The exact shape the swarm sent: full country name + uppercase feedstock +
    # a verbose query that matches no entity name.
    data = kg_search(
        kg_store=_store(tmp_path),
        query="POME palm oil mill effluent feedstock CountryA",
        country="CountryA",
        feedstock="POME",
    )
    names = {r["name"] for r in data["results"]}
    assert names == {"PeerC Mill", "Peer B Palm Estate"}  # MY + pome, despite the noisy query


def test_iso2_and_canonical_feedstock_still_work(tmp_path: Path) -> None:
    data = kg_search(kg_store=_store(tmp_path), country="MY", feedstock="pome")
    assert {r["name"] for r in data["results"]} == {"PeerC Mill", "Peer B Palm Estate"}


def test_feedstock_synonym_palm_oil_mill_effluent(tmp_path: Path) -> None:
    data = kg_search(kg_store=_store(tmp_path), country="MY", feedstock="palm oil mill effluent")
    assert {r["name"] for r in data["results"]} == {"PeerC Mill", "Peer B Palm Estate"}


def test_name_token_query_still_narrows(tmp_path: Path) -> None:
    data = kg_search(kg_store=_store(tmp_path), query="PeerC", country="MY")
    assert {r["name"] for r in data["results"]} == {"PeerC Mill"}


def test_free_text_query_no_facets_no_name_hit_returns_empty(tmp_path: Path) -> None:
    # No facets + a query that matches no name → empty (not the whole graph).
    data = kg_search(kg_store=_store(tmp_path), query="nonexistent zzz")
    assert data["results"] == []
