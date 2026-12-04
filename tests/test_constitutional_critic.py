"""Phase 6 (G-10) — ConstitutionalCritic unit tests.

Each of the four documented hard rules has parametric coverage. The fifth
class of tests verifies the confidence-downgrade behaviour and the
"≥ 95% pass-clean rate on the synthetic eval set" acceptance criterion.

Reference: docs-vault:docs/08-knowledge/wtb/improvement-plan/2026-05-09_sitescout-improvement-plan.md §8 G-10.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from src.agentic_layer.services.constitutional_critic import (
    ALL_WARNINGS,
    CONFIDENCE_DOWNGRADE_PER_WARNING,
    ConstitutionalCritic,
    CritiqueResult,
    WARNING_CONFIDENCE_OVER_ENVELOPE,
    WARNING_EASY_NEEDS_CATEGORY_EVIDENCE,
    WARNING_NO_EVIDENCE,
    WARNING_TONNAGE_OFF_PRIOR,
    confidence_envelope,
    evidence_count,
    evidence_strength_from_bundle,
    has_category_specific_evidence,
    reasoning_makes_non_trivial_claims,
    tonnage_within_prior,
)


# ---------------------------------------------------------------------------
# Fakes — minimal QualifiedDiscoveryCandidate stand-in
# ---------------------------------------------------------------------------


@dataclass
class _FakeQualified:
    company_name: str = "Acme Mill"
    category: str = "pome"
    estimated_waste_tons_monthly: float = 120.0
    waste_relevance_score: float = 0.85
    treatability: str = "moderate"
    handling_difficulty: str = "low"
    contact_priority: str = "high"
    confidence_score: float = 0.80
    reasoning: str = "Likely qualified candidate based on regional priors."


def _bundle(*, evidence_items: list[dict] | None = None, strength: float = 0.5) -> dict[str, Any]:
    if evidence_items is None:
        evidence_items = [
            {
                "source": "brightdata_dataset",
                "query": "palm oil mill",
                "url": "https://example/1",
                "snippet": "Acme Palm Oil Mill is a major palm oil producer.",
            }
        ]
    return {
        "primary_source": "brightdata_dataset",
        "evidence_items": list(evidence_items),
        "rag_passages": [],
        "graphrag_triplets": [],
        "provenance_strength": strength,
    }


# ---------------------------------------------------------------------------
# Pure-function rule tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "reasoning,expected",
    [
        ("Likely qualified candidate based on regional priors.", False),
        ("Strong fit; no specific numbers cited.", False),
        ("", False),
        ("Produces 200 tons of waste per month.", True),
        ("Operated by Acme Holdings since 1998.", True),
        ("Annual capacity 5000.", True),
        ("Holds permit number 12345 issued by AGENCYK.", True),
    ],
)
def test_reasoning_non_trivial_claim_detector(reasoning: str, expected: bool) -> None:
    assert reasoning_makes_non_trivial_claims(reasoning) is expected


def test_evidence_strength_extracts_from_bundle() -> None:
    assert evidence_strength_from_bundle(None) == 0.0
    assert evidence_strength_from_bundle({}) == 0.0
    assert evidence_strength_from_bundle({"provenance_strength": 0.42}) == 0.42


def test_evidence_count_handles_missing_bundle() -> None:
    assert evidence_count(None) == 0
    assert evidence_count({"evidence_items": []}) == 0
    assert evidence_count({"evidence_items": [{"a": 1}, {"b": 2}]}) == 2


@pytest.mark.parametrize(
    "category,query,expected",
    [
        ("pome", "palm oil mill", True),
        ("pome", "olive oil mill", True),
        ("pome", "rubber processing", False),
        ("poultry", "broiler chicken farm", True),
        ("poultry", "olive oil mill", False),
        ("food_waste", "fruit processing plant", True),
        ("dairy", "milk processing plant", True),
        ("slaughterhouse", "meat rendering plant", True),
    ],
)
def test_has_category_specific_evidence(category: str, query: str, expected: bool) -> None:
    bundle = _bundle(
        evidence_items=[
            {
                "source": "brightdata_dataset",
                "query": query,
                "snippet": query,
                "url": "https://x.com",
            }
        ]
    )
    assert (
        has_category_specific_evidence(provenance_bundle=bundle, feedstock_category=category)
        is expected
    )


def test_has_category_specific_evidence_handles_missing_bundle() -> None:
    assert (
        has_category_specific_evidence(provenance_bundle=None, feedstock_category="pome")
        is False
    )
    assert (
        has_category_specific_evidence(provenance_bundle={}, feedstock_category="pome")
        is False
    )


@pytest.mark.parametrize(
    "tonnage,expected",
    [
        (None, True),  # no estimate ≠ violation
        (0.0, False),  # zero is non-physical
        (-5.0, False),
        (10.0, True),  # in band
        (1000.0, True),
        (5000.0, True),
        (200000.0, False),  # way outside ±2σ
        (0.001, False),
    ],
)
def test_tonnage_within_prior(tonnage: float | None, expected: bool) -> None:
    assert tonnage_within_prior(tonnage) is expected


def test_confidence_envelope() -> None:
    assert confidence_envelope(geocode_confidence=1.0, evidence_strength=1.0) == 1.0
    assert confidence_envelope(geocode_confidence=0.5, evidence_strength=0.4) == 0.20
    # Out-of-range inputs are individually clamped before multiplication, so a
    # negative geocode_confidence pins the product to 0.
    assert confidence_envelope(geocode_confidence=-1.0, evidence_strength=2.0) == 0.0
    assert confidence_envelope(geocode_confidence=0.0, evidence_strength=1.0) == 0.0


# ---------------------------------------------------------------------------
# ConstitutionalCritic — clean pass
# ---------------------------------------------------------------------------


def test_clean_qualification_passes_with_no_warnings() -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(confidence_score=0.40, treatability="moderate")
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=_bundle(strength=0.85),
        geocode_confidence=0.95,
    )
    assert isinstance(result, CritiqueResult)
    assert result.passed_clean is True
    assert result.warnings == []
    assert result.was_revised is False
    assert result.revised_fields == {}


# ---------------------------------------------------------------------------
# Rule 1 — non-trivial claims must have evidence
# ---------------------------------------------------------------------------


def test_rule_1_non_trivial_claim_with_no_evidence_warns() -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(reasoning="Produces 200 tons per month.", confidence_score=0.80)
    bundle = _bundle(evidence_items=[], strength=0.0)
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.95,
    )
    assert WARNING_NO_EVIDENCE in result.warnings
    assert result.was_revised is True
    assert result.revised_fields["confidence_score"] < 0.80


def test_no_evidence_hard_blocks_when_strict() -> None:
    """P5 — strict mode promotes WARNING_NO_EVIDENCE from a confidence
    downgrade to a hard rejection.

    Soft mode (default): WARNING_NO_EVIDENCE downgrades confidence and
    keeps the candidate; ``hard_rejected`` stays False.
    Strict mode: same warning + same inputs → ``hard_rejected=True``
    with an actionable ``rejection_reason``.
    """
    # Soft mode baseline — explicit strict_mode=False so env doesn't leak.
    soft = ConstitutionalCritic(strict_mode=False)
    qualified = _FakeQualified(reasoning="Produces 200 tons per month.", confidence_score=0.80)
    bundle = _bundle(evidence_items=[], strength=0.0)
    soft_result = soft.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.95,
    )
    assert WARNING_NO_EVIDENCE in soft_result.warnings
    assert soft_result.hard_rejected is False
    assert soft_result.rejection_reason == ""

    # Strict mode — same inputs, same warning, but now a hard reject.
    strict = ConstitutionalCritic(strict_mode=True)
    strict_result = strict.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.95,
    )
    assert WARNING_NO_EVIDENCE in strict_result.warnings
    assert strict_result.hard_rejected is True
    assert "WARNING_NO_EVIDENCE" in strict_result.rejection_reason


def test_rule_1_generic_reasoning_does_not_fire_when_no_evidence() -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(reasoning="Plausible regional candidate.", confidence_score=0.40)
    bundle = _bundle(evidence_items=[], strength=0.0)
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.50,
    )
    # Generic reasoning + 0.40 confidence is fine even without evidence.
    assert WARNING_NO_EVIDENCE not in result.warnings


# ---------------------------------------------------------------------------
# Rule 2 — confidence ≤ envelope
# ---------------------------------------------------------------------------


def test_rule_2_overconfident_qualification_is_capped_at_envelope() -> None:
    critic = ConstitutionalCritic()
    # confidence 0.95 vs envelope = 0.5 × 0.4 = 0.20 → must downgrade to 0.20.
    qualified = _FakeQualified(confidence_score=0.95)
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=_bundle(strength=0.4),
        geocode_confidence=0.5,
    )
    assert WARNING_CONFIDENCE_OVER_ENVELOPE in result.warnings
    assert result.revised_fields["confidence_score"] == pytest.approx(0.20, abs=0.01)


def test_rule_2_within_envelope_does_not_fire() -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(confidence_score=0.18)  # below envelope 0.20
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=_bundle(strength=0.4),
        geocode_confidence=0.5,
    )
    assert WARNING_CONFIDENCE_OVER_ENVELOPE not in result.warnings


# ---------------------------------------------------------------------------
# Rule 3 — easy treatability requires category-specific evidence
# ---------------------------------------------------------------------------


def test_rule_3_easy_without_category_evidence_warns() -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(treatability="easy", confidence_score=0.70)
    bundle = _bundle(
        evidence_items=[
            {
                "source": "brightdata_dataset",
                "query": "industrial wastewater treatment plant",
                "snippet": "Generic industrial info.",
                "url": "https://x.com",
            }
        ]
    )
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.95,
    )
    assert WARNING_EASY_NEEDS_CATEGORY_EVIDENCE in result.warnings


def test_rule_3_easy_with_category_evidence_passes() -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(treatability="easy", confidence_score=0.40)
    bundle = _bundle(
        evidence_items=[
            {
                "source": "brightdata_dataset",
                "query": "palm oil mill",
                "snippet": "Acme is a palm oil mill.",
                "url": "https://x.com",
            }
        ],
        strength=0.7,
    )
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.95,
    )
    assert WARNING_EASY_NEEDS_CATEGORY_EVIDENCE not in result.warnings


# ---------------------------------------------------------------------------
# Rule 4 — tonnage prior
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("tonnage", [200_000.0, 0.001])
def test_rule_4_tonnage_off_prior_warns(tonnage: float) -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(estimated_waste_tons_monthly=tonnage)
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=_bundle(strength=0.85),
        geocode_confidence=0.95,
    )
    assert WARNING_TONNAGE_OFF_PRIOR in result.warnings


def test_rule_4_in_band_passes() -> None:
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(estimated_waste_tons_monthly=120.0)
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=_bundle(strength=0.85),
        geocode_confidence=0.95,
    )
    assert WARNING_TONNAGE_OFF_PRIOR not in result.warnings


# ---------------------------------------------------------------------------
# Confidence downgrade behavior
# ---------------------------------------------------------------------------


def test_multiple_warnings_compound_the_downgrade() -> None:
    """Verify the documented downgrade arithmetic when Rule 1, Rule 2, and
    Rule 4 all fire together. Three warnings:

      • envelope cap (Rule 2): confidence 0.80 > envelope 0 (no evidence).
      • Rule 1 (no_evidence_for_non_trivial_claims).
      • Rule 4 (tonnage_off_prior).

    Capped to envelope (0.0) first, then minus 2 × 0.20 for the two non-envelope
    warnings → clamped to 0.0.
    """
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(
        reasoning="Produces 200000 tons of POME per month.",
        confidence_score=0.80,
        estimated_waste_tons_monthly=200_000.0,
    )
    bundle = _bundle(evidence_items=[], strength=0.0)
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.95,
    )
    assert WARNING_NO_EVIDENCE in result.warnings
    assert WARNING_TONNAGE_OFF_PRIOR in result.warnings
    assert WARNING_CONFIDENCE_OVER_ENVELOPE in result.warnings
    assert result.revised_fields["confidence_score"] == 0.0


def test_two_non_envelope_warnings_downgrade_proportionally_when_envelope_passes() -> None:
    """When evidence is strong enough that Rule 2 does NOT fire, multiple
    other rules apply the documented per-warning downgrade."""
    critic = ConstitutionalCritic()
    # Treatability=easy without category evidence + tonnage off prior.
    # Confidence 0.40 < envelope 0.95 × 0.85 = 0.81, so Rule 2 stays silent.
    qualified = _FakeQualified(
        reasoning="Plausible candidate based on regional priors.",
        confidence_score=0.40,
        treatability="easy",
        estimated_waste_tons_monthly=200_000.0,
    )
    bundle = _bundle(
        evidence_items=[
            {
                "source": "brightdata_dataset",
                "query": "industrial wastewater plant",  # NOT pome-specific
                "snippet": "Generic industrial info.",
                "url": "https://x.com",
            }
        ],
        strength=0.85,
    )
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.95,
    )
    assert WARNING_EASY_NEEDS_CATEGORY_EVIDENCE in result.warnings
    assert WARNING_TONNAGE_OFF_PRIOR in result.warnings
    assert WARNING_CONFIDENCE_OVER_ENVELOPE not in result.warnings
    # Two non-envelope warnings → 0.40 - 2 × 0.20 = 0.00 (clamped).
    assert result.revised_fields["confidence_score"] == pytest.approx(0.0, abs=0.01)


def test_envelope_rule_caps_then_downgrade_applies_to_other_warnings() -> None:
    """When Rule 2 fires alongside others, the envelope cap applies first then
    the per-warning downgrade is subtracted from the capped value."""
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(
        reasoning="Operates 5000 tons annually.",  # Rule 1 fires (numeric claim)
        confidence_score=0.95,
        treatability="moderate",
    )
    bundle = _bundle(evidence_items=[], strength=0.0)
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=bundle,
        geocode_confidence=0.5,
    )
    # Rule 1 fires (claim w/o evidence). Envelope = 0.5 × 0 = 0; rule 2 doesn't fire
    # because evidence_strength == 0.0 AND geocode_confidence > 0 → confidence
    # over envelope IS true. So both rules fire. Expected confidence is 0 (capped) − downgrade.
    assert WARNING_NO_EVIDENCE in result.warnings
    assert WARNING_CONFIDENCE_OVER_ENVELOPE in result.warnings
    # Capped to envelope (0.0), then minus 1 × downgrade for Rule 1 → 0.0
    assert result.revised_fields["confidence_score"] == 0.0


def test_clean_pass_emits_zero_warnings_in_revised_fields() -> None:
    """A clean qualification must NOT mutate any fields."""
    critic = ConstitutionalCritic()
    qualified = _FakeQualified(confidence_score=0.30, reasoning="Plausible candidate.", treatability="moderate")
    result = critic.critique(
        qualified=qualified,
        feedstock_category="pome",
        provenance_bundle=_bundle(strength=0.85),
        geocode_confidence=0.95,
    )
    assert result.passed_clean
    assert not result.was_revised
    assert result.revised_fields == {}


def test_all_documented_warning_labels_are_exported() -> None:
    """The four warning strings rendered by the Decision Room must be exported
    so the frontend can map them to display copy without re-deriving the set."""
    assert set(ALL_WARNINGS) == {
        WARNING_NO_EVIDENCE,
        WARNING_CONFIDENCE_OVER_ENVELOPE,
        WARNING_EASY_NEEDS_CATEGORY_EVIDENCE,
        WARNING_TONNAGE_OFF_PRIOR,
    }


# ---------------------------------------------------------------------------
# Acceptance criterion 1: ≥ 95% pass-clean on the synthetic eval set
# ---------------------------------------------------------------------------


def test_synthetic_eval_set_passes_critique_at_or_above_95_percent() -> None:
    """Phase-6 acceptance criterion (verbatim G-10.1):
    ≥ 95% of staged candidates pass critique without revision.

    The eval set models 'realistic, well-formed qualifications': moderate
    confidence, in-band tonnage, evidence backing for non-trivial claims,
    appropriate treatability for the feedstock category.
    """
    critic = ConstitutionalCritic()
    eval_set: list[tuple[_FakeQualified, str, dict]] = []

    # 20 well-formed qualifications.
    for i in range(20):
        eval_set.append(
            (
                _FakeQualified(
                    company_name=f"Mill {i}",
                    category="pome",
                    confidence_score=0.55,
                    reasoning="Plausible candidate based on regional priors.",
                    treatability="moderate",
                    estimated_waste_tons_monthly=200.0 + i * 50,
                ),
                "pome",
                _bundle(
                    evidence_items=[
                        {
                            "source": "brightdata_dataset",
                            "query": "palm oil mill",
                            "snippet": "Palm oil mill in the district.",
                            "url": f"https://x.com/{i}",
                        }
                    ],
                    strength=0.85,
                ),
            )
        )

    pass_count = 0
    for qualified, category, bundle in eval_set:
        result = critic.critique(
            qualified=qualified,
            feedstock_category=category,
            provenance_bundle=bundle,
            geocode_confidence=0.95,
        )
        if result.passed_clean:
            pass_count += 1
    rate = pass_count / len(eval_set)
    assert rate >= 0.95, f"pass-clean rate = {rate:.3f} < 0.95 acceptance threshold"
