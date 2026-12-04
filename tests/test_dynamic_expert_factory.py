"""A3 — dynamic expert creation (the platform creates its own specialist).

Hermetic: `generated_dir()` is redirected to a per-test tmp dir, and the corpus
+ factory caches are reset around each test, so nothing touches the repo's real
config or leaks between tests. No network / no spend (LLM tier is stubbed).
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.agentic_layer.config import keyword_corpus
from src.agentic_layer.specialists._factory import (
    get_specialist_for,
    is_supported_feedstock,
    reset_factory_cache,
    supported_feedstock_categories,
)
from src.agentic_layer.specialists.dynamic_factory import ExpertFactory
from src.runtime.swarm.conductor import SwarmConductor
from src.runtime.swarm.config import SwarmConfig
from src.runtime.swarm.region_feedstock_detector import RegionFeedstockDetector


@pytest.fixture
def gen_dir(tmp_path, monkeypatch):
    d = tmp_path / "generated"
    monkeypatch.setattr(keyword_corpus, "generated_dir", lambda: d)
    keyword_corpus.reset_cache()
    reset_factory_cache()
    yield d
    keyword_corpus.reset_cache()
    reset_factory_cache()


# ── factory ─────────────────────────────────────────────────────────────────


def test_template_create_persists_and_resolves(gen_dir):
    assert is_supported_feedstock("cattle_manure") is False
    spec = ExpertFactory().create("cattle manure", region_context={"country": "BR"})
    assert spec is not None
    assert spec.category == "cattle_manure"  # snake_cased
    assert (gen_dir / "cattle_manure.yaml").exists()
    # now resolvable everywhere
    assert is_supported_feedstock("cattle_manure") is True
    assert "cattle_manure" in supported_feedstock_categories()
    specialist = get_specialist_for("cattle_manure")
    assert type(specialist).__name__ == "GenericFeedstockSpecialist"


def test_factory_never_shadows_canonical(gen_dir):
    assert ExpertFactory().create("poultry") is None
    assert not (gen_dir / "poultry.yaml").exists()


def test_factory_is_idempotent(gen_dir):
    assert ExpertFactory().create("citrus_pulp") is not None
    assert ExpertFactory().create("citrus_pulp") is None  # already generated


def test_llm_draft_used_and_guardrailed(gen_dir):
    def fake_llm(_prompt):
        return (
            '{"synonyms":["feedlot","dairy farm"],"thermo_role":"nitrogen_rich",'
            '"osm_tags":["landuse=farmyard"],"nace_codes":["01.41"],'
            '"scaled_estimate_t_per_month":900,"min_t_per_month":50,'
            '"max_t_per_month":999999,"rationale":"big herds"}'
        )

    spec = ExpertFactory(use_llm=True, llm_complete=fake_llm).create("cattle_manure")
    assert spec.source == "llm"
    assert "feedlot" in spec.synonyms
    assert spec.thermo_role == "nitrogen_rich"
    # insane max clamped to the global ceiling
    assert spec.bound_max_t_per_month <= 50_000.0
    assert (
        spec.bound_min_t_per_month <= spec.scaled_estimate_t_per_month <= spec.bound_max_t_per_month
    )


def test_generated_specialist_estimates(gen_dir):
    def fake_llm(_prompt):
        return '{"synonyms":["mill"],"scaled_estimate_t_per_month":900,"min_t_per_month":50,"max_t_per_month":8000}'

    ExpertFactory(use_llm=True, llm_complete=fake_llm).create("sugarcane_vinasse")
    sp = get_specialist_for("sugarcane_vinasse")
    # no evidence → scaled estimate (clamped into band)
    v = sp.estimate_tonnage({"company_name": "Usina X"}, evidence_items=[])
    assert v.estimated_t_per_month == 900.0
    assert v.tier.value == "scaled_estimate"
    # explicit evidence → Tier-1 cited (40 t/day = 1200, within band)
    v2 = sp.estimate_tonnage({}, evidence_items=[{"snippet": "about 40 t/day", "url": "http://x"}])
    assert v2.estimated_t_per_month == 1200.0
    assert v2.tier.value == "web_evidence_cited"


# ── conductor self-extension ─────────────────────────────────────────────────


class _KG:
    def get_hints_for_geography(self, *, country_iso2=None, feedstock_category=None):
        return []


def test_conductor_auto_creates_expert_then_runs_it_next_cycle(gen_dir, tmp_path):
    def fake_llm(_prompt):
        return '[{"type":"sugarcane_vinasse","canonical":null},{"type":"poultry","canonical":"poultry"}]'

    detector = RegionFeedstockDetector(top_k=3, use_llm=True, llm_complete=fake_llm)
    cfg = replace(
        SwarmConfig(enabled=True, runtime_dir=tmp_path / "rt", country_iso2="BR"),
        type_detection=True,
        auto_create_experts=True,
    )
    cond = SwarmConductor(cfg, kg_store=_KG(), type_detector=detector)

    c1 = cond.run_cycle()
    assert "sugarcane_vinasse" in c1.unsupported_types
    assert "sugarcane_vinasse" in c1.created_experts
    assert "sugarcane_vinasse" not in {r.feedstock for r in c1.reports}

    # Same (cached) detector — the conductor re-checks support LIVE, so the
    # now-generated expert runs this cycle and is no longer unsupported.
    c2 = cond.run_cycle()
    assert "sugarcane_vinasse" in {r.feedstock for r in c2.reports}
    assert c2.unsupported_types == []
    assert "createdExperts" in c2.to_dict()
