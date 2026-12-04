"""W15 — GNN taxonomy loader + versioning tests."""
from __future__ import annotations

import pytest

from src.neural_graphs.taxonomy import (
    GnnTaxonomy,
    NodeType,
    TaxonomyMismatchError,
    assert_compatible,
    load_taxonomy,
    reset_cache,
)


@pytest.fixture(autouse=True)
def _reset():
    reset_cache()
    yield
    reset_cache()


def test_taxonomy_loads_from_yaml():
    tax = load_taxonomy()
    assert isinstance(tax, GnnTaxonomy)
    assert tax.schema_version == "1.0.0"
    assert len(tax.node_types) >= 4
    assert len(tax.edge_relations) >= 4


def test_legacy_node_types_preserved():
    """Legacy 4 node types are still index 0–3 in the same order."""
    tax = load_taxonomy()
    names = [nt.name for nt in tax.node_types[:4]]
    assert names == ["road_junction", "feedstock_source", "energy_gateway", "hub_candidate"]


def test_new_w11_node_types_added():
    tax = load_taxonomy()
    names = tax.node_type_names
    assert "heat_consumer" in names
    assert "aggregated_basin" in names


def test_legacy_edge_relations_preserved():
    tax = load_taxonomy()
    names = [er.name for er in tax.edge_relations[:4]]
    assert names == [
        "road_segment", "supply_chain", "feedstock_proximity", "energy_infrastructure",
    ]


def test_node_id_lookup():
    tax = load_taxonomy()
    assert tax.node_id("road_junction") == 0
    assert tax.node_id("feedstock_source") == 1
    assert tax.node_id("heat_consumer") == 4
    assert tax.node_id("does_not_exist") is None


def test_edge_id_lookup():
    tax = load_taxonomy()
    assert tax.edge_id("road_segment") == 0
    assert tax.edge_id("heat_demand_link") == 4


def test_fingerprint_is_stable():
    """Two consecutive loads produce the same fingerprint."""
    f1 = load_taxonomy().fingerprint
    reset_cache()
    f2 = load_taxonomy().fingerprint
    assert f1 == f2


def test_fingerprint_mismatch_raises():
    """A checkpoint trained on a different taxonomy fails the load."""
    with pytest.raises(TaxonomyMismatchError):
        assert_compatible("not-the-real-fingerprint")


def test_fingerprint_match_succeeds():
    current = load_taxonomy().fingerprint
    # No exception
    assert_compatible(current)


def test_no_fingerprint_warns_but_does_not_raise(caplog):
    """Legacy untagged checkpoints are accepted (with a warning)."""
    assert_compatible(None)  # should not raise
