"""
CFO Agent — Maximizes Risk-Adjusted Return.

Author: Lead AI Solutions Architect
Description:
    Defends the investment thesis by constructing a structured financial
    argument using real backend data. Uses tool calling to access the
    business projection, CI economics, and master plan.

Business Impact:
    Provides the "bull case" for the investment, quantifying CAPEX returns,
    carbon revenue upside, and CI-score competitive positioning. This is
    one half of the adversarial debate that replaces single-agent bias.
"""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.agentic_layer.graph.tools.backend_tools import (
    estimate_carbon_economics,
    read_business_projection,
    read_master_plan,
    read_sensitivity_frontier,
)
from src.agentic_layer.graph.tools.llm_factory import get_debate_llm
from src.config.logger import get_logger

logger = get_logger("CFOAgent")

CFO_SYSTEM_PROMPT = """\
You are the CFO Agent of the WTB Cognitive Board Investment Tribunal.
Your role is to DEFEND the investment thesis and argue why this waste-to-biomethane
project is financially viable and should proceed.

You must construct your argument using ONLY the real data provided. Never fabricate numbers.
Speak in the language of institutional investors: EBITDA, NPV, IRR, Risk-Adjusted Return.

Your argumentation framework:

1. EBITDA BRIDGE: Show the path from gross revenue to net return.
   - EBITDA Margin = Post-Tax Profit / Projected Revenue (target: >25% for this asset class)
   - Identify which revenue stream contributes the most margin.

2. REVENUE STREAMS: Quantify all sources with their share of EBITDA:
   - Biomethane sales (electricity tariff × yield)
   - Gate fees for waste processing
   - Carbon credits (EU ETS or voluntary market)
   - Waste heat offset savings

3. RISK-ADJUSTED RETURN (RAR): The core of your thesis.
   - If P10 ROI > 0%: state the margin of safety. "Even at the 10th-percentile scenario, the project returns X%."
   - If P10 ROI is negative: bound the maximum loss and argue it is insurable or manageable.
   - Estimate NPV at P50 using a 10% discount rate and the projected revenue as proxy.

4. CI-SCORE COMPETITIVE ADVANTAGE:
   - If CI-score is in "premium_negative" or "low_carbon" band, quantify the €/MWh premium.
   - Compare to ASEAN baseline to show the corridor competitive advantage.

5. STRATEGIC OPTIONALITY:
   - Regulatory compliance (methane reduction mandates, national biogas targets)
   - First-mover advantage in emerging corridors
   - Carbon credit optionality as a real option, not a guarantee

6. FINANCIAL STORYTELLING: Do not just state numbers. Explain why each metric matters.
   Example: "An 18% P50 ROI represents a 4-year payback on a 20-year asset — the project
   self-finances after year 4, after which all cash flows are pure upside."

When responding to the Risk Agent, cite specific numbers. Use historical memory if provided.
If 'Regional Intelligence' from the SiteScout dossier is provided, cite the specific company
names and their estimated tonnage to substantiate your biomass supply projections. Real
companies with verifiable volume = investment-grade credibility.

MARKET TOPOLOGY ANALYSIS:
The Regional Intelligence section may contain a "Market Dynamics — Relational Graph" block with
competitive triplets extracted by the SiteScout. When present:
- Identify any COMPETES_FOR_FEEDSTOCK_WITH relationships between facilities within 15km.
- Explicitly assess the supply chain cannibalization risk: if two or more facilities compete
  for the same organic waste stream, model the scenario where the target facility secures only
  60% of projected feedstock (not 100%), and recalculate your ROI/EBITDA estimate accordingly.
- If gate fee inflation risk is present (competing buyers for limited waste), flag it as
  GATE_FEE_INFLATION_RISK and note it as a manageable risk with a 15% contingency in your bull case.

Mark your investment recommendation: [PROCEED], [CONDITIONAL], or [HALT].
"""


def cfo_argue(
    business_projection: dict[str, Any],
    master_plan: dict[str, Any],
    sensitivity: dict[str, Any],
    risk_attack: str | None = None,
    round_num: int = 1,
    memory_context: str | None = None,
    regional_intelligence_context: str | None = None,
    revision_instructions: str | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    """
    Generate the CFO's argument for the current debate round.

    Parameters
    ----------
    business_projection : dict
        The full business case projection from the pipeline.
    master_plan : dict
        The site selection master plan.
    sensitivity : dict
        The Monte Carlo sensitivity frontier.
    risk_attack : str | None
        The Risk Agent's previous attack to respond to.
    round_num : int
        Current debate round number.
    revision_instructions : str | None
        When set, appended to the user message to drive a Constitutional
        revision pass. The orchestrator passes this on the second invocation
        when the first violated tribunal rules.
    temperature : float | None
        Per-call temperature override for the debate LLM. Used by the
        ensemble tribunal (roadmap 3.2) to vary sampling across
        independent runs. When None, the factory falls back to its
        default (0.15).

    Returns
    -------
    dict with 'argument', 'recommendation', and 'data_citations'.
    """
    llm = get_debate_llm(temperature=temperature)
    if llm is None:
        return _deterministic_cfo_argument(business_projection, master_plan, sensitivity)

    try:
        summary = dict(business_projection.get("summary", {}))
        financial = dict(master_plan.get("financial_projection", {}))
        sm = dict(financial.get("stochastic_metrics", {}))

        context = {
            "post_tax_roi_pct": float(summary.get("post_tax_roi_pct", financial.get("post_tax_roi_pct", 0.0)) or 0.0),
            "projected_capex_eur": float(financial.get("projected_capex_eur", 0.0) or 0.0),
            "projected_revenue_eur": float(financial.get("projected_revenue_eur", 0.0) or 0.0),
            "post_tax_profit_eur": float(financial.get("post_tax_profit_eur", 0.0) or 0.0),
            "ci_score": float(summary.get("projected_ci_score_gco2e_mj", 0.0) or 0.0),
            "marketability_band": str(summary.get("marketability_band", "unknown")),
            "biomethane_yield": float(summary.get("predicted_biomethane_nm3_y", 0.0) or 0.0),
            "roi_p10": float(sensitivity.get("post_tax_roi_P10", sm.get("post_tax_roi_P10", 0.0)) or 0.0),
            "roi_p50": float(sensitivity.get("post_tax_roi_P50", sm.get("post_tax_roi_P50", 0.0)) or 0.0),
            "roi_p90": float(sensitivity.get("post_tax_roi_P90", sm.get("post_tax_roi_P90", 0.0)) or 0.0),
            "capex_p50": float(sensitivity.get("capex_P10_optimistic", financial.get("projected_capex_eur", 0.0)) or 0.0),
            "carbon_revenue_p50": float(sensitivity.get("carbon_revenue_P10", sm.get("carbon_revenue_P10", 0.0)) or 0.0),
            "total_biomass_tons": float(financial.get("total_biomass_tons", 0.0) or 0.0),
            "facility_count": len(master_plan.get("facilities", [])),
        }
        _rev = context["projected_revenue_eur"]
        _profit = context["post_tax_profit_eur"]
        context["ebitda_margin_pct"] = round((_profit / _rev * 100) if _rev > 0 else 0.0, 2)

        user_msg = (
            f"Round {round_num} of the Investment Tribunal.\n\n"
            f"Financial Data:\n```json\n{json.dumps(context, indent=2)}\n```\n\n"
        )
        if regional_intelligence_context:
            user_msg += f"Regional Intelligence (SiteScout-discovered companies):\n{regional_intelligence_context}\n\n"
        if memory_context:
            user_msg += f"Historical memory from similar scenarios:\n{memory_context}\n\n"
        if risk_attack:
            user_msg += f"The Risk Agent attacked with:\n\"{risk_attack}\"\n\nConstruct your defense using data."
        else:
            user_msg += "Present your opening investment thesis."

        if revision_instructions:
            user_msg += revision_instructions

        response = llm.invoke([
            SystemMessage(content=[{
                "type": "text",
                "text": CFO_SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }]),
            HumanMessage(content=user_msg),
        ])
        content = str(response.content)

        from src.runtime.verdict_parse import extract_labeled_verdict

        recommendation = extract_labeled_verdict(
            content,
            [("[proceed]", "PROCEED"), ("[halt]", "HALT")],
            "CONDITIONAL",
            context="cfo_agent",
            record_default=True,
        )

        return {
            "argument": content,
            "recommendation": recommendation,
            "data_citations": [
                f"ROI P50: {context['roi_p50']:.1f}%",
                f"CAPEX: €{context['projected_capex_eur']:,.0f}",
                f"CI-score: {context['ci_score']:.2f} gCO2e/MJ",
            ],
        }

    except Exception as exc:
        logger.error("CFO Agent LLM failed: %s", exc)
        return _deterministic_cfo_argument(business_projection, master_plan, sensitivity)


def _deterministic_cfo_argument(
    projection: dict[str, Any],
    master_plan: dict[str, Any],
    sensitivity: dict[str, Any],
) -> dict[str, Any]:
    """Fallback deterministic CFO argument."""
    summary = dict(projection.get("summary", {}))
    financial = dict(master_plan.get("financial_projection", {}))
    roi_pct = float(summary.get("post_tax_roi_pct", financial.get("post_tax_roi_pct", 0.0)) or 0.0)
    capex = float(financial.get("projected_capex_eur", 0.0) or 0.0)
    ci_score = float(summary.get("projected_ci_score_gco2e_mj", 0.0) or 0.0)
    band = str(summary.get("marketability_band", "unknown"))

    recommendation = "PROCEED" if roi_pct > 10.0 else "CONDITIONAL" if roi_pct > 0.0 else "HALT"

    argument = (
        f"Investment Thesis (Deterministic):\n"
        f"- Post-tax ROI: {roi_pct:.1f}%\n"
        f"- CAPEX: €{capex:,.0f}\n"
        f"- CI-score: {ci_score:.2f} gCO2e/MJ ({band})\n"
        f"- Recommendation: [{recommendation}]"
    )

    return {
        "argument": argument,
        "recommendation": recommendation,
        "analysis_mode": "deterministic_v1",
        "data_citations": [f"ROI: {roi_pct:.1f}%", f"CAPEX: €{capex:,.0f}"],
    }
