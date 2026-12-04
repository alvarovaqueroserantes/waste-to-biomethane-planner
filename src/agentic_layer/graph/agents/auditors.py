"""Post-flight audit agents for topology, carbon/thermo and optimization quality."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import osmnx as ox

from src.agentic_layer.graph.state import AgenticWorkflowState
from src.config.logger import get_logger
from src.config.settings import read_json_file

logger = get_logger("AgenticAuditors")


def _artifact(state: AgenticWorkflowState, key: str) -> Path:
    value = str(state.get("artifact_paths", {}).get(key, "")).strip()
    return Path(value) if value else Path()


def topology_quality_review(state: AgenticWorkflowState) -> dict[str, Any]:
    topo_path = _artifact(state, "topological_insights_json")
    graph_path = _artifact(state, "metric_topology_graphml")
    if not topo_path.exists() or not graph_path.exists():
        return {
            "audits": {
                "topology": {
                    "status": "skipped",
                    "summary": "Topology audit skipped because required artefacts are missing.",
                    "findings": ["Missing topological insights or metric graph artefact."],
                    "metrics": {},
                    "artifact_paths": [str(topo_path), str(graph_path)],
                }
            }
        }

    topo_payload = read_json_file(topo_path, default={})
    graph = ox.load_graphml(graph_path)
    selection_mode = str(topo_payload.get("accelerator", {}).get("topology_selection_mode", "unknown"))
    distance_semantics = str(graph.graph.get("distance_semantics", "unknown"))
    anchor_node = str(topo_payload.get("recommended_anchor_node_id", ""))
    findings = [
        f"Topological selection mode: {selection_mode}.",
        f"Metric graph distance semantics: {distance_semantics}.",
    ]
    if selection_mode == "persistent_h1":
        findings.append("Anchor was selected from a valid persistent H1 cocycle.")
    else:
        findings.append("Anchor was not selected from persistent H1; review fallback behavior.")

    return {
        "audits": {
            "topology": {
                "status": "ok" if selection_mode == "persistent_h1" else "review",
                "summary": "Topology quality audit completed.",
                "findings": findings,
                "metrics": {
                    "selection_mode": selection_mode,
                    "distance_semantics": distance_semantics,
                    "anchor_node_id": anchor_node,
                    "topological_void_radius_m": float(topo_payload.get("topological_void_radius_m", 0.0) or 0.0),
                },
                "artifact_paths": [str(topo_path), str(graph_path)],
            }
        }
    }


def carbon_and_thermo_audit(state: AgenticWorkflowState) -> dict[str, Any]:
    projection_path = _artifact(state, "business_case_projection_json")
    thermo_path = _artifact(state, "thermo_feedstock_registry_json")
    if not projection_path.exists() or not thermo_path.exists():
        return {
            "audits": {
                "carbon_thermo": {
                    "status": "skipped",
                    "summary": "Carbon/Thermo audit skipped because required artefacts are missing.",
                    "findings": ["Missing business projection or thermo registry artefact."],
                    "metrics": {},
                    "artifact_paths": [str(projection_path), str(thermo_path)],
                }
            }
        }

    projection = read_json_file(projection_path, default={})
    thermo_registry = read_json_file(thermo_path, default={})
    summary = dict(projection.get("summary", {}))
    thermo_projection = dict(projection.get("thermo_projection", {}))
    facility_predictions = list(thermo_projection.get("facility_predictions", []))
    toxicity_hits = [
        item
        for item in facility_predictions
        if float(item.get("blended_n_kg_ton", 0.0) or 0.0) > 6.5
    ]
    findings = [
        f"Projected CI-score: {float(summary.get('projected_ci_score_gco2e_mj', 0.0) or 0.0):.2f} gCO2e/MJ.",
        f"Marketability band: {summary.get('marketability_band', 'unknown')}.",
        f"Thermo quality score: {float(summary.get('thermo_quality_score', 0.0) or 0.0):.3f}.",
    ]
    if toxicity_hits:
        findings.append("One or more facilities exceeded the nitrogen toxicity threshold used by the thermo oracle.")
    else:
        findings.append("No facility exceeded the nitrogen toxicity threshold used by the thermo oracle.")

    return {
        "audits": {
            "carbon_thermo": {
                "status": "review" if toxicity_hits else "ok",
                "summary": "Carbon and thermodynamic audit completed.",
                "findings": findings,
                "metrics": {
                    "projected_ci_score_gco2e_mj": float(summary.get("projected_ci_score_gco2e_mj", 0.0) or 0.0),
                    "marketability_band": str(summary.get("marketability_band", "unknown")),
                    "thermo_quality_score": float(summary.get("thermo_quality_score", 0.0) or 0.0),
                    "predicted_biomethane_nm3_y": float(summary.get("predicted_biomethane_nm3_y", 0.0) or 0.0),
                    "toxicity_flag_count": len(toxicity_hits),
                    "canonical_catalog_size": len(list(thermo_registry.get("canonical_catalog", []))),
                },
                "artifact_paths": [str(projection_path), str(thermo_path)],
            }
        }
    }


def optimization_quality_review(state: AgenticWorkflowState) -> dict[str, Any]:
    master_plan_path = _artifact(state, "site_selection_master_plan_json")
    sensitivity_path = _artifact(state, "sensitivity_pareto_json")
    if not master_plan_path.exists() or not sensitivity_path.exists():
        return {
            "audits": {
                "optimization": {
                    "status": "skipped",
                    "summary": "Optimization audit skipped because required artefacts are missing.",
                    "findings": ["Missing master plan or sensitivity artefact."],
                    "metrics": {},
                    "artifact_paths": [str(master_plan_path), str(sensitivity_path)],
                }
            }
        }

    master_plan = read_json_file(master_plan_path, default={})
    sensitivity = read_json_file(sensitivity_path, default={})
    financial = dict(master_plan.get("financial_projection", {}))
    p10 = float(sensitivity.get("post_tax_roi_P10", 0.0) or 0.0)
    p90 = float(sensitivity.get("post_tax_roi_P90", 0.0) or 0.0)
    roi_spread = p90 - p10
    pipeline_routing = dict(master_plan.get("business_case_context", {}).get("pipeline_routing", {}))
    findings = [
        f"Baseline RAR: {float(master_plan.get('baseline_fitness', 0.0) or 0.0):.2f}.",
        f"Optimal RAR: {float(master_plan.get('optimal_fitness', 0.0) or 0.0):.2f}.",
        f"P10/P90 post-tax ROI spread: {roi_spread:.2f} percentage points.",
    ]
    if pipeline_routing.get("has_pipeline"):
        findings.append(
            f"3D pipeline routing active with CAPEX €{float(pipeline_routing.get('pipeline_capex_eur', 0.0) or 0.0):,.0f}."
        )
    else:
        findings.append("No routable energy gateway pipeline was materialized in this scenario.")

    return {
        "audits": {
            "optimization": {
                "status": "ok" if roi_spread < 30.0 else "review",
                "summary": "Optimization quality audit completed.",
                "findings": findings,
                "metrics": {
                    "baseline_rar": float(master_plan.get("baseline_fitness", 0.0) or 0.0),
                    "optimal_rar": float(master_plan.get("optimal_fitness", 0.0) or 0.0),
                    "roi_p10": p10,
                    "roi_p90": p90,
                    "roi_spread": roi_spread,
                    "projected_capex_eur": float(financial.get("projected_capex_eur", 0.0) or 0.0),
                    "projected_pipeline_capex_eur": float(financial.get("projected_pipeline_capex_eur", 0.0) or 0.0),
                },
                "artifact_paths": [str(master_plan_path), str(sensitivity_path)],
            }
        }
    }
