"""Eval scenarios — the grounding + routing contract across realistic questions.

Offline (mocked models, real tmp KG). Each scenario asserts the expected tools
fired, the synthesis was grounded in the seeded facts, and nothing beyond tool
findings reached the writer (anti-hallucination is structural).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src.agentic_layer.assistant.agent import AssistantPlan
from tests.eval.harness import Scenario, run_scenario

_SEED = [
    {"canonical_name": "Alpha Poultry", "country_iso2": "MY", "feedstock_category": "poultry", "waste_relevance_score": 0.82},
    {"canonical_name": "Beta Palm Mill", "country_iso2": "MY", "feedstock_category": "pome", "waste_relevance_score": 0.74},
    {"canonical_name": "Gamma Foods", "country_iso2": "TH", "feedstock_category": "food_waste", "waste_relevance_score": 0.66},
]

SCENARIOS = [
    Scenario(
        name="kg_lookup_my_poultry",
        question="What poultry entities do we know in CountryA?",
        seed=_SEED,
        route=["kg_analyst"],
        plans={"kg_analyst": [
            AssistantPlan(tool="kg_search", query="poultry", country="MY", feedstock="poultry"),
            AssistantPlan(tool="final"),
        ]},
        expect_tools={"kg_search"},
        expect_grounding=["Alpha Poultry"],
    ),
    Scenario(
        name="kg_stats_overview",
        question="Give me a portfolio shape overview.",
        seed=_SEED,
        route=["financial"],
        plans={"financial": [
            AssistantPlan(tool="kg_stats"),
            AssistantPlan(tool="final"),
        ]},
        expect_tools={"kg_stats"},
        expect_grounding=["poultry"],
    ),
    Scenario(
        name="compare_then_chart",
        question="Compare CountryA poultry sites and chart the distribution.",
        seed=_SEED,
        route=["financial"],
        plans={"financial": [
            AssistantPlan(tool="kg_search", query="poultry", country="MY"),
            AssistantPlan(tool="compare_entities", country="MY"),
            AssistantPlan(tool="chart_kg_distribution", dimension="feedstock"),
            AssistantPlan(tool="final"),
        ]},
        expect_tools={"kg_search", "compare_entities", "chart_kg_distribution"},
        expect_grounding=["Alpha Poultry"],
    ),
    Scenario(
        name="multi_specialist_due_diligence",
        question="Due diligence on Gamma Foods in CountryE.",
        seed=_SEED,
        route=["kg_analyst", "financial"],
        plans={
            "kg_analyst": [AssistantPlan(tool="kg_search", query="Gamma Foods", country="TH"), AssistantPlan(tool="final")],
            "financial": [AssistantPlan(tool="kg_stats"), AssistantPlan(tool="final")],
        },
        expect_tools={"kg_search", "kg_stats"},
        expect_grounding=["Gamma Foods"],
    ),
]


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.name for s in SCENARIOS])
def test_eval_scenario(scenario: Scenario, tmp_path: Path) -> None:
    result = run_scenario(scenario, tmp_path)

    # routing / tool selection
    assert scenario.expect_tools <= set(result.tools_called), (
        f"{scenario.name}: expected tools {scenario.expect_tools}, got {result.tools_called}"
    )
    # grounding — the synthesis saw the expected facts
    for needle in scenario.expect_grounding:
        assert result.grounded_in(needle), f"{scenario.name}: '{needle}' not in findings"
    # the writer produced an answer
    assert result.answer == "[grounded answer]"


def test_no_hallucination_unseeded_entity_absent(tmp_path: Path) -> None:
    """An entity that was never seeded must not appear in the grounded findings."""
    result = run_scenario(SCENARIOS[0], tmp_path)
    assert "Nonexistent Corp" not in result.findings_seen
    # and the findings are non-empty (the tool actually grounded something)
    assert result.findings_seen.strip()
