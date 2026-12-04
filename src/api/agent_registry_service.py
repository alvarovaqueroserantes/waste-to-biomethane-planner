"""Service layer for the developer Agent Console (`/api/v1/assistant/agents`).

Exposes the swarm hierarchy (Planner Master → Workflows → Agents) with each agent's
system prompt, description, tools, default + effective model, and lets the developer
pin a per-agent model (persisted override). Read paths are fail-soft.
"""

from __future__ import annotations

from typing import Any

from src.agentic_layer.assistant.swarm import agent_overrides, registry
from src.agentic_layer.assistant.swarm.model_policy import AVAILABLE_MODELS, effective_model_id


def _agent_view(agent: registry.Agent, override: str | None) -> dict[str, Any]:
    return {
        "name": agent.name,
        "label": agent.label,
        "workflow": agent.workflow,
        "description": agent.description,
        "systemPrompt": agent.system_prompt,
        "tools": list(agent.tools),
        "defaultModel": agent.default_model,
        "complexityDefault": agent.complexity_default,
        "override": override,  # None when not pinned
        # what WOULD run at this agent's default complexity (pin/complexity/default applied)
        "effectiveModel": effective_model_id(agent, agent.complexity_default, override=override),
    }


def agents_overview() -> dict[str, Any]:
    """The full hierarchy + available models for the Agent Console."""
    reg = registry.get_registry()
    overrides = agent_overrides.get_overrides()
    workflows = [
        {
            "name": w.name,
            "label": w.label,
            "description": w.description,
            "systemPrompt": w.system_prompt,
            "model": w.model,
            "agents": [_agent_view(a, overrides.get(a.name)) for a in w.agents],
        }
        for w in reg.workflows
    ]
    return {
        "master": {
            "label": reg.master.label,
            "description": reg.master.description,
            "systemPrompt": reg.master.system_prompt,
            "model": reg.master.model,
        },
        "workflows": workflows,
        "availableModels": list(AVAILABLE_MODELS),
    }


def available_models() -> dict[str, Any]:
    return {"models": list(AVAILABLE_MODELS)}


def set_agent_model(agent_name: str, model: str) -> dict[str, Any]:
    """Pin (or, with `auto`, clear) an agent's model. Validates the agent + model."""
    reg = registry.get_registry()
    agent = reg.agent(agent_name)
    if agent is None:
        return {"ok": False, "error": f"Unknown agent {agent_name!r}."}
    model = (model or "").strip()
    if model in ("", "auto"):
        agent_overrides.clear_override(agent_name)
        return {"ok": True, "agent": _agent_view(agent, None)}
    if model not in AVAILABLE_MODELS:
        return {"ok": False, "error": f"Model {model!r} is not selectable.", "available": list(AVAILABLE_MODELS)}
    agent_overrides.set_override(agent_name, model)
    return {"ok": True, "agent": _agent_view(agent, model)}


def clear_agent_model(agent_name: str) -> dict[str, Any]:
    reg = registry.get_registry()
    agent = reg.agent(agent_name)
    if agent is None:
        return {"ok": False, "error": f"Unknown agent {agent_name!r}."}
    agent_overrides.clear_override(agent_name)
    return {"ok": True, "agent": _agent_view(agent, None)}


def swarm_summary() -> dict[str, Any]:
    """Compact summary for `agent_status.capabilities.swarm`."""
    reg = registry.get_registry()
    return {
        "workflows": [{"name": w.name, "label": w.label, "agents": len(w.agents)} for w in reg.workflows],
        "agentCount": len(reg.all_agents()),
        "overrides": agent_overrides.get_overrides(),
    }


__all__ = [
    "agents_overview", "available_models", "set_agent_model", "clear_agent_model", "swarm_summary",
]
