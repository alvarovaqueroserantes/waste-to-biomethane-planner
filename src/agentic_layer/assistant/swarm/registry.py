"""Hierarchical swarm registry — loads `config/agent_registry.yaml` into typed,
frozen dataclasses: the Planner Master, the Workflows (sub-planners) and the Agents
under each. This is the single source of truth the Planner Master + Sub-Planners
route over, and the developer Agent Console reads. Persisted per-agent model
overrides are applied separately (`agent_overrides.py` + `model_policy.py`); the
registry itself stays the static declaration.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from src.config.settings import config

logger = logging.getLogger(__name__)

_REGISTRY_PATH = config.Paths.CONFIG_DIR / "agent_registry.yaml"


@dataclass(frozen=True)
class Agent:
    name: str
    label: str
    description: str
    system_prompt: str
    tools: tuple[str, ...]
    default_model: str
    complexity_default: str  # "normal" | "high"
    workflow: str            # parent workflow name


@dataclass(frozen=True)
class Workflow:
    name: str
    label: str
    description: str
    system_prompt: str
    model: str               # the sub-planner routing model
    agents: tuple[Agent, ...]


@dataclass(frozen=True)
class PlannerMaster:
    label: str
    description: str
    system_prompt: str
    model: str


@dataclass(frozen=True)
class Registry:
    master: PlannerMaster
    workflows: tuple[Workflow, ...]
    _agents: dict[str, Agent] = field(default_factory=dict)
    _workflows: dict[str, Workflow] = field(default_factory=dict)

    def workflow(self, name: str) -> Workflow | None:
        return self._workflows.get(name)

    def agent(self, name: str) -> Agent | None:
        return self._agents.get(name)

    def all_agents(self) -> list[Agent]:
        return list(self._agents.values())


def _str(value: Any) -> str:
    return str(value or "").strip()


def _load_yaml() -> dict[str, Any]:
    import yaml

    if not _REGISTRY_PATH.exists():
        raise FileNotFoundError(f"agent registry not found: {_REGISTRY_PATH}")
    data = yaml.safe_load(_REGISTRY_PATH.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("agent registry must be a mapping")
    return data


@lru_cache(maxsize=1)
def get_registry() -> Registry:
    """Load + cache the registry. `reload_registry()` clears the cache."""
    data = _load_yaml()
    pm = data.get("planner_master") or {}
    master = PlannerMaster(
        label=_str(pm.get("label")) or "Planner Master",
        description=_str(pm.get("description")),
        system_prompt=_str(pm.get("system_prompt")),
        model=_str(pm.get("model")) or "deepseek-v4-pro",
    )

    workflows: list[Workflow] = []
    agents_index: dict[str, Agent] = {}
    workflows_index: dict[str, Workflow] = {}
    for wf in data.get("workflows") or []:
        wf_name = _str(wf.get("name"))
        agents: list[Agent] = []
        for ag in wf.get("agents") or []:
            agent = Agent(
                name=_str(ag.get("name")),
                label=_str(ag.get("label")) or _str(ag.get("name")),
                description=_str(ag.get("description")),
                system_prompt=_str(ag.get("system_prompt")),
                tools=tuple(str(t).strip() for t in (ag.get("tools") or []) if str(t).strip()),
                default_model=_str(ag.get("model")) or "deepseek-v4-pro",
                complexity_default=(_str(ag.get("complexity_default")) or "normal").lower(),
                workflow=wf_name,
            )
            if agent.name:
                agents.append(agent)
                agents_index[agent.name] = agent
        workflow = Workflow(
            name=wf_name,
            label=_str(wf.get("label")) or wf_name,
            description=_str(wf.get("description")),
            system_prompt=_str(wf.get("system_prompt")),
            model=_str(wf.get("model")) or "deepseek-v4-pro",
            agents=tuple(agents),
        )
        if workflow.name:
            workflows.append(workflow)
            workflows_index[workflow.name] = workflow

    if not workflows:
        raise ValueError("agent registry declares no workflows")

    return Registry(
        master=master,
        workflows=tuple(workflows),
        _agents=agents_index,
        _workflows=workflows_index,
    )


def reload_registry() -> Registry:
    get_registry.cache_clear()
    return get_registry()


def workflow_catalog() -> list[dict[str, Any]]:
    """Serialisable summary for the Planner Master prompt / API."""
    reg = get_registry()
    return [
        {"name": w.name, "label": w.label, "description": w.description,
         "agents": [a.name for a in w.agents]}
        for w in reg.workflows
    ]


def agent_catalog() -> list[dict[str, Any]]:
    """Serialisable agent summary (static fields only) for the API / Console."""
    reg = get_registry()
    return [
        {"name": a.name, "label": a.label, "workflow": a.workflow,
         "description": a.description, "system_prompt": a.system_prompt,
         "tools": list(a.tools), "default_model": a.default_model,
         "complexity_default": a.complexity_default}
        for a in reg.all_agents()
    ]


__all__ = [
    "Agent", "Workflow", "PlannerMaster", "Registry",
    "get_registry", "reload_registry", "workflow_catalog", "agent_catalog",
]
