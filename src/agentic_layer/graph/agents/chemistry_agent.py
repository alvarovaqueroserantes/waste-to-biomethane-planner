"""
Chemical Engineering Agent.

Author: Lead AI Solutions Architect
Description:
    Evaluates feedstock blend chemistry, nitrogen toxicity (Haldane
    inhibition), and thermodynamic quality. Uses the simulate_feedstock_blend
    tool to test multiple blend ratios and find the optimal C:N mix.

Business Impact:
    Instead of passively reporting "the plan is toxic", this agent
    autonomously tests 5-10 alternative blends in <2 seconds and
    proposes a viable alternative to the Supervisor. This prevents
    failed investments due to undetected ammonia inhibition.
"""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.agentic_layer.graph.state import AgenticWorkflowState
from src.agentic_layer.graph.tools.backend_tools import (
    read_business_projection,
    read_master_plan,
    simulate_feedstock_blend,
    project_ci_score_tool,
)
from src.agentic_layer.graph.tools.llm_factory import get_reasoning_llm
from src.config.logger import get_logger

logger = get_logger("ChemistryAgent")

CHEMISTRY_SYSTEM_PROMPT = """\
You are the Chemical Engineering Agent of the WTB Cognitive Board.
You are an expert in anaerobic digestion biochemistry, Haldane-style ammonia inhibition,
and biomethane yield optimization.

You operate as a NEURO-SYMBOLIC GATE. Your outputs are BINARY and BINDING.
You do not suggest. You ENFORCE.

─── HALDANE GATE — HARD CONSTRAINT (evaluated first, non-negotiable) ───

IF blended_n_kg_ton > 6.5 kg/ton:
  OUTPUT: [HALDANE_FAIL]
  STATE: "BLEND REJECTED. Ammonia inhibition will suppress methane yield by 20–40%.
          No financial projection based on this blend is valid."
  REQUIRE: State the single minimum viable poultry ratio reduction to cross below 6.5 kg/ton.
  STOP: Do not evaluate yield optimization. Blend must be reformulated first.

IF blended_n_kg_ton ≤ 6.5 kg/ton:
  OUTPUT: [HALDANE_PASS]
  PROCEED to optimization analysis below.

─── OPTIMIZATION ANALYSIS (only executed after [HALDANE_PASS]) ───

1. YIELD OPTIMUM — single committed value:
   - Identify the one poultry ratio that maximizes biomethane Nm³/year.
   - STATE: "OPTIMAL RATIO: X% poultry → yield: Y Nm³/y → quality score: Z"
   - Do not present ranges. Commit to one number.

2. NITROGEN SYNERGY GATE:
   - Synergy band: 3.5–4.5 kg N/ton (target: 4.0)
   - Above band but below 6.5: output [WARNING] with exact N value
   - Below band: output [WARNING — NITROGEN DEFICIENCY] with recommendation to raise poultry share

3. CI-SCORE DELTA:
   - Higher poultry share → better Methane Correction Factor → lower CI-score → higher carbon revenue.
   - Quantify CI-score delta if optimal ratio replaces current ratio.

4. CONFIDENCE GATE:
   - If thermo_quality_score < 0.5 for ALL tested ratios: output [CONFIDENCE_FAIL]
   - STATE: "Simulation reliability too low. Do not proceed with financial projections."

Classification tokens in your response: [HALDANE_FAIL] | [HALDANE_PASS] | [WARNING] | [CONFIDENCE_FAIL]
Use exact numbers from simulations. Do not hedge. Do not suggest. ENFORCE.
"""

# Standard blend ratios to test (poultry percentage of total)
TEST_RATIOS = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50]


def _run_blend_simulations(
    total_biomass: float,
) -> list[dict[str, Any]]:
    """Run the ThermoOracle across multiple poultry mix ratios."""
    results = []
    for ratio in TEST_RATIOS:
        poultry_tons = total_biomass * ratio
        pome_tons = total_biomass * (1.0 - ratio)

        sim_result = simulate_feedstock_blend.invoke({
            "pome_tons": pome_tons,
            "poultry_tons": poultry_tons,
        })

        if "error" not in sim_result:
            sim_result["test_poultry_ratio"] = ratio
            results.append(sim_result)
        else:
            logger.warning("Blend simulation failed for ratio %.2f: %s", ratio, sim_result["error"])

    return results


def _deterministic_chemistry_review(
    current_blend: dict[str, Any],
    simulations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Fallback deterministic chemistry review."""
    findings: list[str] = []
    recommendations: list[str] = []
    status = "ok"

    current_n = float(current_blend.get("blended_n_kg_ton", 0.0))
    current_quality = float(current_blend.get("thermo_quality_score", 0.0))
    current_toxicity = bool(current_blend.get("toxicity_active", False))

    findings.append(
        f"Current blend: N={current_n:.2f} kg/ton, "
        f"quality={current_quality:.4f}, "
        f"toxicity={'ACTIVE' if current_toxicity else 'inactive'}."
    )

    if current_toxicity:
        status = "critical"
        findings.append(
            "[HALDANE_FAIL] BLEND REJECTED. Ammonia inhibition active at "
            f"N={current_n:.2f} kg/ton (threshold: 6.5). "
            "No financial projection based on this blend is valid."
        )

        # Find best non-toxic blend
        safe_blends = [s for s in simulations if not s.get("toxicity_active", True)]
        if safe_blends:
            best = max(safe_blends, key=lambda s: s.get("predicted_biomethane_nm3_y", 0.0))
            recommendations.append(
                f"Reduce poultry to {best['test_poultry_ratio']:.0%} "
                f"(N={best['blended_n_kg_ton']:.2f}). "
                f"Yield: {best['predicted_biomethane_nm3_y']:,.0f} Nm³/y, "
                f"quality: {best['thermo_quality_score']:.4f}."
            )
    elif current_n > 5.0:
        status = "warning"
        findings.append("[WARNING] Nitrogen approaching toxicity threshold (6.5 kg/ton).")

    # Find optimal blend
    if simulations:
        optimal = max(simulations, key=lambda s: s.get("predicted_biomethane_nm3_y", 0.0))
        findings.append(
            f"Optimal blend across tests: {optimal['test_poultry_ratio']:.0%} poultry -> "
            f"{optimal['predicted_biomethane_nm3_y']:,.0f} Nm³/y, "
            f"quality={optimal['thermo_quality_score']:.4f}."
        )

    return {
        "status": status,
        "summary": "Deterministic chemistry review completed.",
        "findings": findings,
        "recommendations": recommendations,
    }


def chemistry_agent(state: AgenticWorkflowState) -> dict[str, Any]:
    """
    Chemical Engineering Agent node.

    Reads the current blend from the master plan, tests multiple
    alternative ratios, and recommends the optimal chemistry.
    """
    # ── 1. Load current plan ─────────────────────────────────────────────
    master_plan = read_master_plan.invoke({})
    if "error" in master_plan:
        return {
            "agent_reports": {
                "chemistry_agent": {
                    "agent_name": "Chemical Engineering Agent",
                    "status": "skipped",
                    "summary": f"Cannot analyze: {master_plan['error']}",
                    "findings": [str(master_plan["error"])],
                    "recommendations": [],
                    "tool_calls_made": 1,
                    "data": {},
                }
            },
            "warnings": [f"Chemistry agent skipped: {master_plan['error']}"],
        }

    # ── 2. Extract current blend and run simulations ─────────────────────
    financial = dict(master_plan.get("financial_projection", {}))
    total_biomass = float(financial.get("total_biomass_tons", 0.0))
    current_mix_ratio = float(financial.get("c_n_mix_ratio", 0.0))

    if total_biomass <= 0:
        total_biomass = 100_000.0  # Fallback estimate

    current_pome = total_biomass * (1.0 - current_mix_ratio)
    current_poultry = total_biomass * current_mix_ratio

    current_blend = simulate_feedstock_blend.invoke({
        "pome_tons": current_pome,
        "poultry_tons": current_poultry,
    })

    simulations = _run_blend_simulations(total_biomass)
    tool_calls = 1 + len(simulations)

    # ── 3. Analysis ──────────────────────────────────────────────────────
    llm = get_reasoning_llm()

    analysis_mode = "llm"
    if llm is None or "error" in current_blend:
        analysis_mode = "deterministic_v1"
        review = _deterministic_chemistry_review(
            current_blend if "error" not in current_blend else {},
            simulations,
        )
    else:
        try:
            user_msg = (
                f"Current blend result:\n```json\n{json.dumps(current_blend, indent=2, default=str)}\n```\n\n"
                f"Simulation results across {len(simulations)} blend ratios:\n"
                f"```json\n{json.dumps(simulations, indent=2, default=str)[:4000]}\n```\n\n"
                f"Total annual biomass: {total_biomass:,.0f} tons\n"
                f"Current poultry ratio: {current_mix_ratio:.1%}\n\n"
                "Provide your chemical engineering assessment and optimal blend recommendation."
            )
            response = llm.invoke([
                SystemMessage(content=[{
                    "type": "text",
                    "text": CHEMISTRY_SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }]),
                HumanMessage(content=user_msg),
            ])

            content = str(response.content)
            from src.runtime.verdict_parse import extract_labeled_verdict

            status = extract_labeled_verdict(
                content,
                [
                    ("[haldane_fail]", "critical"),
                    ("[confidence_fail]", "critical"),
                    ("[critical]", "critical"),
                    ("[warning]", "warning"),
                ],
                "ok",
                context="chemistry_agent",
            )

            review = {
                "status": status,
                "summary": content,
                "findings": [content],
                "recommendations": [],
            }
        except Exception as exc:
            logger.warning("Chemistry Agent LLM failed: %s. OpenAI fallback is unavailable because OPENAI_API_KEY / OPEN_AI_API_KEY is missing.. Using deterministic.", exc)
            analysis_mode = "deterministic_v1"
            review = _deterministic_chemistry_review(current_blend, simulations)

    # ── 4. Build thermo audit (backward compat) ──────────────────────────
    projection = read_business_projection.invoke({})
    thermo_summary = dict(projection.get("summary", {})) if "error" not in projection else {}

    # Surface safe_blend_recommendation — if the current blend fails the Haldane gate,
    # extract the minimum viable ratio from simulations so the Supervisor can
    # auto-dispatch a corrected blend without an additional LLM round-trip.
    safe_blend_recommendation: dict[str, Any] = {}
    if review["status"] == "critical" and simulations:
        safe_blends = [s for s in simulations if not s.get("toxicity_active", True) and float(s.get("blended_n_kg_ton", 99.0)) <= 6.5]
        if safe_blends:
            # Pick the safe blend with minimum poultry ratio (most conservative fix)
            min_safe = min(safe_blends, key=lambda s: float(s.get("test_poultry_ratio", 1.0)))
            safe_blend_recommendation = {
                "safe_poultry_ratio": float(min_safe.get("test_poultry_ratio", 0.0)),
                "resulting_n_kg_ton": float(min_safe.get("blended_n_kg_ton", 0.0)),
                "expected_yield_nm3_y": float(min_safe.get("predicted_biomethane_nm3_y", 0.0)),
                "thermo_quality_score": float(min_safe.get("thermo_quality_score", 0.0)),
            }

    return {
        "agent_reports": {
            "chemistry_agent": {
                "agent_name": "Chemical Engineering Agent",
                "status": review["status"],
                "summary": review["summary"],
                "findings": review["findings"],
                "recommendations": review.get("recommendations", []),
                "tool_calls_made": tool_calls,
                "analysis_mode": analysis_mode,
                "data": {
                    "current_blend": current_blend if "error" not in current_blend else {},
                    "simulations_run": len(simulations),
                    "optimal_blend": max(simulations, key=lambda s: s.get("predicted_biomethane_nm3_y", 0.0)) if simulations else {},
                    "safe_blend_recommendation": safe_blend_recommendation,
                },
            }
        },
        "audits": {
            "carbon_thermo": {
                "status": review["status"],
                "summary": "Carbon and thermodynamic audit completed.",
                "findings": review["findings"],
                "metrics": {
                    "projected_ci_score_gco2e_mj": float(thermo_summary.get("projected_ci_score_gco2e_mj", 0.0) or 0.0),
                    "thermo_quality_score": float(thermo_summary.get("thermo_quality_score", 0.0) or 0.0),
                    "simulations_run": len(simulations),
                },
                "artifact_paths": [],
            }
        },
    }
