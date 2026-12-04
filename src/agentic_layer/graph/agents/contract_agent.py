"""
Contract Agent — Feedstock-Supply & Off-Take Contract Risk (Roadmap 3.3).

Reviews the contract architecture required to make the business case
durable: feedstock supply contracts on the input side, biomethane /
carbon-credit off-take agreements on the output side, and the
minimum-volume floors that protect the project from supply or demand
shock. Sister to the Regulatory Agent (which scopes *permits*) — this
agent scopes *commercial commitments*.

The agent reads:
- master_plan : facilities (= feedstock sources), pipeline routing, total biomass
- business_projection : revenue mix, CI band, biomethane yield
- regional intelligence dossier (optional) : known buyer / supplier references

It outputs:
- contract_risk_score : float [0, 1]                — calibrated risk magnitude
- contract_verdict : LOW | STANDARD | FRICTIONFUL | BLOCKING
- min_volume_requirements : list[dict]               — per-feedstock monthly floor
- contract_terms_recommended : list[str]             — closed-vocabulary contract clauses
- counterparty_concentration_flag : bool             — True when a single supplier
                                                       provides > 60% of biomass
Hard constraints mirror the other specialists:
  1. Every named supplier / buyer claim must be grounded in the master
     plan facilities OR the regional intelligence dossier.
  2. Calibrated score band.
  3. `contract_terms_recommended` use the closed clause vocabulary
     below; unknown tokens are dropped by the parser.
  4. `min_volume_requirements` are denominated in metric tons / month.
"""
from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.agentic_layer.graph.state import AgenticWorkflowState
from src.agentic_layer.graph.tools.backend_tools import (
    read_business_projection,
    read_master_plan,
)
from src.agentic_layer.graph.tools.llm_factory import get_reasoning_llm
from src.config.logger import get_logger

logger = get_logger("ContractAgent")


CONTRACT_SYSTEM_PROMPT = """\
You are the Contract Agent of the WTB Cognitive Board. You scope the
commercial-contract architecture required to make the business case
durable: feedstock SUPPLY contracts on the input side, biomethane /
carbon-credit OFF-TAKE agreements on the output side, and the
minimum-volume floors that protect the project from shocks on either
side.

You are NOT the Regulatory Agent — permits are their domain. Your
remit is commercial: counterparty risk, contract clauses, volume floors,
duration, and indexation.

HARD CONSTRAINTS (Constitutional rules — these are not suggestions):
1. Every claim about a SPECIFIC supplier or off-taker MUST be grounded
   in either the master_plan facilities list OR the regional_intelligence_context.
   If the data is silent, name only the CATEGORY of counterparty (e.g.,
   "palm-oil-mill suppliers", "gas-grid off-taker", "carbon-registry buyer").
2. Output a `contract_risk_score` between 0.0 and 1.0:
       0.00–0.20 : low — standard commercial paperwork, no material risk
       0.21–0.50 : standard — normal contract effort, manageable counterparty risk
       0.51–0.75 : frictionful — concentration risk, market-tested clauses required
       0.76–1.00 : blocking — feedstock or off-take security cannot be obtained
3. `contract_terms_recommended` uses ONLY the closed clause vocabulary:
       TAKE_OR_PAY_BUYER
       MIN_VOLUME_FLOOR_SUPPLIER
       PRICE_INDEXATION
       ESCALATION_CLAUSE
       FORCE_MAJEURE_BIOMASS
       EXCLUSIVITY_RADIUS
       LONG_TERM_DURATION
       LIQUIDATED_DAMAGES
       CHANGE_IN_LAW
4. `min_volume_requirements` are concrete: each entry is
   `{"feedstock_category": "<name>", "monthly_tons_floor": <number>,
   "contract_term_years": <int>}`. The monthly floor must be the level
   below which the financial case breaks; you may justify it with a
   percentage of total biomass.

OUTPUT FORMAT (mandatory — the parser depends on these tags):
  [CON_FINDINGS]
  - ... findings, one per line ...
  [CON_TERMS]
  - <CLAUSE_NAME>
  [CON_VOLUMES]
  - feedstock_category=<name>; monthly_tons_floor=<number>; contract_term_years=<int>
  [CON_RISK]
  contract_risk_score: 0.NN
  counterparty_concentration: <true|false>
  [CON_VERDICT]
  one of: LOW | STANDARD | FRICTIONFUL | BLOCKING
"""


_VALID_CLAUSES: frozenset[str] = frozenset(
    {
        "TAKE_OR_PAY_BUYER",
        "MIN_VOLUME_FLOOR_SUPPLIER",
        "PRICE_INDEXATION",
        "ESCALATION_CLAUSE",
        "FORCE_MAJEURE_BIOMASS",
        "EXCLUSIVITY_RADIUS",
        "LONG_TERM_DURATION",
        "LIQUIDATED_DAMAGES",
        "CHANGE_IN_LAW",
    }
)

_VALID_VERDICTS: frozenset[str] = frozenset({"LOW", "STANDARD", "FRICTIONFUL", "BLOCKING"})


def _facility_biomass_distribution(
    facilities: list[dict[str, Any]],
    total_biomass_tons: float,
) -> tuple[list[dict[str, Any]], bool, float]:
    """Estimate per-facility biomass share and detect concentration.

    Returns (per_facility, concentration_flag, top_share_pct).
    A facility contributing > 60% of total biomass triggers concentration.
    """
    per_facility: list[dict[str, Any]] = []
    if not facilities or total_biomass_tons <= 0:
        return per_facility, False, 0.0

    # Pull explicit biomass per facility when present, otherwise distribute evenly.
    explicit_total = 0.0
    explicit: list[tuple[dict[str, Any], float]] = []
    for f in facilities:
        # Be permissive: accept any of the documented biomass fields the pipeline emits.
        candidate = (
            f.get("annual_biomass_tons")
            or f.get("biomass_tons")
            or f.get("tonnage_annual")
            or 0.0
        )
        try:
            value = float(candidate or 0.0)
        except (TypeError, ValueError):
            value = 0.0
        explicit.append((f, value))
        explicit_total += value

    if explicit_total > 0:
        for f, value in explicit:
            share = value / explicit_total if explicit_total > 0 else 0.0
            per_facility.append({
                "facility_id": str(f.get("node_id") or f.get("id") or f.get("name") or "unknown"),
                "biomass_tons_y": round(value, 1),
                "share_pct": round(share * 100.0, 2),
                "category": str(f.get("category") or f.get("feedstock_category") or "unknown"),
            })
    else:
        # Equal-share fallback
        n = len(facilities)
        per_share = total_biomass_tons / n
        for f in facilities:
            per_facility.append({
                "facility_id": str(f.get("node_id") or f.get("id") or f.get("name") or "unknown"),
                "biomass_tons_y": round(per_share, 1),
                "share_pct": round(100.0 / n, 2),
                "category": str(f.get("category") or f.get("feedstock_category") or "unknown"),
            })

    top_share = max((entry["share_pct"] for entry in per_facility), default=0.0)
    concentration = top_share > 60.0
    return per_facility, concentration, top_share


def _aggregate_by_category(
    per_facility: list[dict[str, Any]],
    total_biomass_tons: float,
) -> dict[str, float]:
    """Sum annual biomass by category."""
    out: dict[str, float] = {}
    for entry in per_facility:
        cat = str(entry.get("category") or "unknown")
        out[cat] = out.get(cat, 0.0) + float(entry.get("biomass_tons_y") or 0.0)
    if not out and total_biomass_tons > 0:
        out["unknown"] = total_biomass_tons
    return out


def _deterministic_contract_review(
    master_plan: dict[str, Any],
    business_projection: dict[str, Any],
) -> dict[str, Any]:
    """Rules-based fallback. Calibrated to STANDARD for a typical greenfield deal."""
    findings: list[str] = []
    terms: list[str] = [
        "TAKE_OR_PAY_BUYER",        # always required on the off-take side
        "MIN_VOLUME_FLOOR_SUPPLIER",
        "PRICE_INDEXATION",
        "FORCE_MAJEURE_BIOMASS",
        "LONG_TERM_DURATION",
    ]
    min_volumes: list[dict[str, Any]] = []

    facilities = list(master_plan.get("facilities", []))
    facility_count = len(facilities)
    total_biomass = float(
        master_plan.get("financial_projection", {}).get("total_biomass_tons", 0.0) or 0.0
    )
    summary = dict(business_projection.get("summary", {}))
    band = str(summary.get("marketability_band", "unknown")).lower()

    per_facility, concentration, top_share = _facility_biomass_distribution(
        facilities, total_biomass
    )

    findings.append(
        f"Supply architecture: {facility_count} feedstock source(s), total "
        f"≈ {total_biomass:,.0f} t/y. Top-source share: {top_share:.1f}%."
    )

    score = 0.35  # STANDARD baseline

    # ── Supply-side concentration ────────────────────────────────────────
    if concentration:
        score = min(1.0, score + 0.25)
        terms.append("EXCLUSIVITY_RADIUS")
        terms.append("LIQUIDATED_DAMAGES")
        findings.append(
            f"CONCENTRATION_RISK: a single supplier provides {top_share:.1f}% of biomass — "
            "supply security depends on one counterparty. Mitigate with exclusivity, "
            "liquidated damages, and active diversification."
        )
    elif facility_count == 1:
        score = min(1.0, score + 0.20)
        terms.append("LIQUIDATED_DAMAGES")
        findings.append(
            "Single-facility supply: even at 100% share by construction, lender "
            "covenants will require diversification or a buffer-stock strategy."
        )

    # Many tiny suppliers also drives complexity
    if facility_count >= 8:
        score = min(1.0, score + 0.10)
        terms.append("ESCALATION_CLAUSE")
        findings.append(
            f"Coordination complexity: {facility_count} discrete supply contracts → "
            "negotiation and renewal overhead; escalation clauses align contracts."
        )

    # ── Demand-side / off-take ───────────────────────────────────────────
    if band in {"premium_negative", "low_carbon"}:
        terms.append("CHANGE_IN_LAW")
        findings.append(
            f"Marketability band '{band}' relies on the carbon-credit framework — "
            "include a CHANGE_IN_LAW clause to allocate regulatory risk to the off-taker."
        )
    elif band == "high_carbon":
        score = min(1.0, score + 0.05)
        findings.append(
            f"Marketability band 'high_carbon' — off-take pricing is fragile; "
            "indexation and CHANGE_IN_LAW are protective."
        )

    # ── Min-volume floors per category ──────────────────────────────────
    category_totals = _aggregate_by_category(per_facility, total_biomass)
    for cat, annual in category_totals.items():
        # 70% of the projected annual feed as the contractual floor — calibrated
        # to the 30% Monte Carlo volatility band used by the sensitivity engine.
        monthly_floor = (annual * 0.70) / 12.0
        if monthly_floor <= 0:
            continue
        min_volumes.append({
            "feedstock_category": cat,
            "monthly_tons_floor": round(monthly_floor, 1),
            "contract_term_years": 10,
        })

    # Dedupe terms preserving order
    seen: set[str] = set()
    terms_dedup: list[str] = []
    for t in terms:
        if t in seen:
            continue
        seen.add(t)
        terms_dedup.append(t)

    if score >= 0.75:
        verdict = "BLOCKING"
        status = "critical"
    elif score >= 0.50:
        verdict = "FRICTIONFUL"
        status = "warning"
    elif score >= 0.20:
        verdict = "STANDARD"
        status = "ok"
    else:
        verdict = "LOW"
        status = "ok"

    return {
        "status": status,
        "summary": "Deterministic contract / counterparty review completed.",
        "findings": findings,
        "contract_terms_recommended": terms_dedup,
        "min_volume_requirements": min_volumes,
        "contract_risk_score": round(score, 3),
        "contract_verdict": verdict,
        "counterparty_concentration_flag": concentration,
        "top_supplier_share_pct": round(top_share, 2),
        "analysis_mode": "deterministic_v1",
    }


def _parse_volume_entry(line: str) -> dict[str, Any] | None:
    """Parse a `feedstock_category=...; monthly_tons_floor=...; contract_term_years=...` line."""
    clean = line.lstrip("-• ").strip()
    if "=" not in clean:
        return None
    kv: dict[str, str] = {}
    for part in clean.split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        kv[k.strip().lower()] = v.strip()
    if "feedstock_category" not in kv or "monthly_tons_floor" not in kv:
        return None
    try:
        floor = float(kv["monthly_tons_floor"])
    except (ValueError, TypeError):
        return None
    if floor <= 0:
        return None
    try:
        term = int(float(kv.get("contract_term_years", "10")))
    except (ValueError, TypeError):
        term = 10
    return {
        "feedstock_category": kv["feedstock_category"],
        "monthly_tons_floor": round(floor, 2),
        "contract_term_years": term,
    }


def _parse_llm_contract_output(content: str) -> dict[str, Any]:
    """Parse the labelled-section output from the contract LLM."""
    sections: dict[str, list[str]] = {}
    current_key: str | None = None
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.upper().startswith("[CON_"):
            current_key = stripped.strip("[]").upper()
            sections[current_key] = []
            continue
        if current_key is not None:
            sections[current_key].append(stripped)

    findings = [
        f.lstrip("-• ").strip() for f in sections.get("CON_FINDINGS", []) if f.strip()
    ]

    terms: list[str] = []
    for line in sections.get("CON_TERMS", []):
        token = line.lstrip("-• ").strip().upper()
        if token in _VALID_CLAUSES:
            terms.append(token)

    min_volumes: list[dict[str, Any]] = []
    for line in sections.get("CON_VOLUMES", []):
        entry = _parse_volume_entry(line)
        if entry is not None:
            min_volumes.append(entry)

    score = 0.45
    concentration = False
    for line in sections.get("CON_RISK", []):
        lower = line.lower()
        if "contract_risk_score" in lower:
            try:
                score = float(line.split(":", 1)[1].strip())
            except (ValueError, IndexError):
                pass
        elif "counterparty_concentration" in lower:
            value = line.split(":", 1)[1].strip().lower() if ":" in line else ""
            concentration = value in {"true", "yes", "1"}

    verdict = "STANDARD"
    for line in sections.get("CON_VERDICT", []):
        upper = line.upper()
        for candidate in _VALID_VERDICTS:
            if candidate in upper:
                verdict = candidate
                break

    return {
        "findings": findings,
        "contract_terms_recommended": terms,
        "min_volume_requirements": min_volumes,
        "contract_risk_score": max(0.0, min(1.0, float(score))),
        "contract_verdict": verdict,
        "counterparty_concentration_flag": bool(concentration),
    }


def contract_agent(state: AgenticWorkflowState) -> dict[str, Any]:
    """Contract Agent node (roadmap 3.3)."""
    master_plan = read_master_plan.invoke({})
    business_projection = read_business_projection.invoke({})

    if "error" in master_plan or "error" in business_projection:
        error_msg = master_plan.get("error") or business_projection.get("error")
        return {
            "agent_reports": {
                "contract_agent": {
                    "agent_name": "Contract Agent",
                    "status": "skipped",
                    "summary": f"Cannot analyze: {error_msg}",
                    "findings": [str(error_msg)],
                    "recommendations": [],
                    "tool_calls_made": 2,
                    "data": {},
                }
            },
            "warnings": [f"Contract agent skipped: {error_msg}"],
        }

    llm = get_reasoning_llm()
    analysis_mode = "llm"
    review: dict[str, Any]

    if llm is None:
        review = _deterministic_contract_review(master_plan, business_projection)
        analysis_mode = review.get("analysis_mode", "deterministic_v1")
    else:
        try:
            facilities = list(master_plan.get("facilities", []))
            total_biomass = float(
                master_plan.get("financial_projection", {}).get("total_biomass_tons", 0.0) or 0.0
            )
            per_facility, concentration, top_share = _facility_biomass_distribution(
                facilities, total_biomass
            )
            summary = dict(business_projection.get("summary", {}))

            context = {
                "scenario_city": str(state.get("scenario_city") or "unknown"),
                "scenario_country": str(state.get("scenario_country") or "unknown"),
                "facility_count": len(facilities),
                "total_biomass_tons": total_biomass,
                "top_supplier_share_pct": top_share,
                "concentration_risk_present": concentration,
                "per_facility_distribution": per_facility[:10],  # cap for prompt size
                "marketability_band": summary.get("marketability_band", "unknown"),
                "projected_revenue_eur": float(
                    master_plan.get("financial_projection", {}).get("projected_revenue_eur", 0.0) or 0.0
                ),
                "predicted_biomethane_nm3_y": float(
                    summary.get("predicted_biomethane_nm3_y", 0.0) or 0.0
                ),
            }
            user_msg = (
                f"Contract / counterparty review for the following scenario:\n"
                f"```json\n{json.dumps(context, indent=2, default=str)}\n```\n\n"
                "Apply the four hard constraints and emit the five labelled sections."
            )
            response = llm.invoke([
                SystemMessage(content=[{
                    "type": "text",
                    "text": CONTRACT_SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }]),
                HumanMessage(content=user_msg),
            ])
            parsed = _parse_llm_contract_output(str(response.content))
            verdict = parsed["contract_verdict"]
            status = (
                "critical" if verdict == "BLOCKING"
                else "warning" if verdict == "FRICTIONFUL"
                else "ok"
            )
            review = {
                "status": status,
                "summary": str(response.content),
                "findings": parsed["findings"],
                "contract_terms_recommended": parsed["contract_terms_recommended"],
                "min_volume_requirements": parsed["min_volume_requirements"],
                "contract_risk_score": parsed["contract_risk_score"],
                "contract_verdict": verdict,
                "counterparty_concentration_flag": parsed["counterparty_concentration_flag"],
                "top_supplier_share_pct": top_share,
                "analysis_mode": "llm",
            }
        except Exception as exc:
            logger.warning("Contract Agent LLM failed: %s. Using deterministic.", exc)
            review = _deterministic_contract_review(master_plan, business_projection)
            analysis_mode = "deterministic_v1"

    return {
        "agent_reports": {
            "contract_agent": {
                "agent_name": "Contract Agent",
                "status": review["status"],
                "summary": review["summary"],
                "findings": review["findings"],
                "recommendations": [
                    f"Include clause: {clause}"
                    for clause in review.get("contract_terms_recommended", [])
                ],
                "tool_calls_made": 2,
                "analysis_mode": analysis_mode,
                "data": {
                    "contract_terms_recommended": review.get("contract_terms_recommended", []),
                    "min_volume_requirements": review.get("min_volume_requirements", []),
                    "contract_risk_score": review.get("contract_risk_score", 0.5),
                    "contract_verdict": review.get("contract_verdict", "STANDARD"),
                    "counterparty_concentration_flag": review.get("counterparty_concentration_flag", False),
                    "top_supplier_share_pct": review.get("top_supplier_share_pct", 0.0),
                },
            }
        },
        "audits": {
            "contract": {
                "status": review["status"],
                "summary": "Contract / counterparty risk review completed.",
                "findings": review["findings"],
                "metrics": {
                    "contract_risk_score": review.get("contract_risk_score", 0.5),
                    "clause_count": len(review.get("contract_terms_recommended", [])),
                    "min_volume_entry_count": len(review.get("min_volume_requirements", [])),
                    "contract_verdict": review.get("contract_verdict", "STANDARD"),
                    "counterparty_concentration_flag": bool(
                        review.get("counterparty_concentration_flag", False)
                    ),
                    "top_supplier_share_pct": float(
                        review.get("top_supplier_share_pct", 0.0)
                    ),
                },
                "artifact_paths": [],
            }
        },
    }
