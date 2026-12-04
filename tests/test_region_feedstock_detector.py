"""A2 — region feedstock-type detector + conductor wiring.

Hermetic: corpus tier reads the repo's discovery-keyword config; the LLM tier is
exercised with injected stub completions (no model calls, no spend).
"""

from __future__ import annotations

from dataclasses import replace

from src.runtime.swarm.conductor import SwarmConductor
from src.runtime.swarm.config import SwarmConfig
from src.runtime.swarm.region_feedstock_detector import (
    DetectedFeedstock,
    RegionFeedstockDetector,
)

KNOWN = {"pome", "poultry", "food_waste", "municipal_organic", "agro_industrial", "horeca_basin"}


# ── corpus tier (free, deterministic) ────────────────────────────────────────


def test_corpus_tier_ranks_known_categories_with_specialists():
    det = RegionFeedstockDetector(top_k=4)
    out = det.detect(latitude=1.5, longitude=103.7, country_iso2="MY")
    assert len(out) == 4
    assert all(d.has_specialist for d in out)
    assert all(d.category in KNOWN for d in out)
    assert all(d.source == "corpus" for d in out)
    # sorted by descending priority
    assert out == sorted(out, key=lambda d: d.priority, reverse=True)


def test_corpus_tier_honours_country_priority_override():
    det = RegionFeedstockDetector(top_k=6)
    my = {
        d.category: d.priority for d in det.detect(latitude=1.5, longitude=103.7, country_iso2="MY")
    }
    # poultry carries an MY country_override priority (0.9) in the corpus
    assert my["poultry"] == 0.9


# ── LLM tier (injected) ──────────────────────────────────────────────────────


def _fake_llm(payload: str):
    calls = {"n": 0}

    def _complete(_prompt: str) -> str:
        calls["n"] += 1
        return payload

    _complete.calls = calls  # type: ignore[attr-defined]
    return _complete


def test_llm_tier_surfaces_novel_types_and_maps_canonical():
    llm = _fake_llm(
        '[{"type":"cattle manure","canonical":null,"rationale":"herds"},'
        '{"type":"poultry","canonical":"poultry","rationale":"broilers"}]'
    )
    det = RegionFeedstockDetector(top_k=5, use_llm=True, llm_complete=llm)
    out = det.detect(latitude=-15.6, longitude=-47.9, country_iso2="BR", continent="south_america")
    by_cat = {d.category: d for d in out}
    assert by_cat["cattle_manure"].has_specialist is False  # novel → A3
    assert by_cat["cattle_manure"].source == "llm"
    assert by_cat["poultry"].has_specialist is True
    # corpus fills the rest (deduped)
    assert len(out) == 5


def test_llm_results_are_cached_per_country():
    llm = _fake_llm('[{"type":"poultry","canonical":"poultry"}]')
    det = RegionFeedstockDetector(top_k=3, use_llm=True, llm_complete=llm)
    det.detect(latitude=-15.0, longitude=-47.0, country_iso2="BR")
    det.detect(latitude=-10.0, longitude=-50.0, country_iso2="BR")  # same country
    assert llm.calls["n"] == 1  # cached → only one LLM call


def test_llm_garbage_falls_back_to_corpus():
    det = RegionFeedstockDetector(top_k=4, use_llm=True, llm_complete=_fake_llm("not json at all"))
    out = det.detect(latitude=48.8, longitude=2.3, country_iso2="FR")
    assert len(out) == 4
    assert all(d.source == "corpus" for d in out)  # fell back, no crash


def test_detected_to_dict_shape():
    d = DetectedFeedstock(category="poultry", priority=0.9, has_specialist=True, source="corpus")
    payload = d.to_dict()
    assert payload["category"] == "poultry"
    assert payload["hasSpecialist"] is True
    assert payload["source"] == "corpus"


# ── conductor integration ─────────────────────────────────────────────────────


class _StubKG:
    def get_hints_for_geography(self, *, country_iso2=None, feedstock_category=None):
        return []


def test_conductor_detection_off_keeps_fixed_feedstocks(tmp_path):
    cfg = replace(SwarmConfig(enabled=True, feedstocks=("poultry",), runtime_dir=tmp_path))
    cycle = SwarmConductor(cfg, kg_store=_StubKG()).run_cycle()
    assert {r.feedstock for r in cycle.reports} == {"poultry"}
    assert cycle.unsupported_types == []


def test_conductor_detection_on_runs_supported_and_queues_unsupported(tmp_path):
    llm = _fake_llm(
        '[{"type":"cattle_manure","canonical":null},'
        '{"type":"sugarcane_vinasse","canonical":null},'
        '{"type":"poultry","canonical":"poultry"}]'
    )
    detector = RegionFeedstockDetector(top_k=4, use_llm=True, llm_complete=llm)
    cfg = replace(
        SwarmConfig(enabled=True, runtime_dir=tmp_path, country_iso2="BR"),
        type_detection=True,
    )
    cycle = SwarmConductor(cfg, kg_store=_StubKG(), type_detector=detector).run_cycle()
    ran = {r.feedstock for r in cycle.reports}
    assert "poultry" in ran  # supported detected type ran
    assert ran <= KNOWN  # only specialist-backed types ran
    # novel types surfaced for A3
    assert "cattle_manure" in cycle.unsupported_types
    assert "sugarcane_vinasse" in cycle.unsupported_types
    assert "unsupportedTypes" in cycle.to_dict()
