"""Persisted per-agent model overrides — the developer Agent Console writes these
to pin a specific model on an agent (survives restarts), layered over the
registry's `default_model` by `model_policy.resolve_model`. JSON-backed + fail-soft
(a storage hiccup degrades to "no override", never breaks chat).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from src.config.settings import config

logger = logging.getLogger(__name__)


def overrides_path() -> Path:
    override = os.getenv("WTB_AGENT_OVERRIDES_PATH", "").strip()
    if override:
        return Path(override)
    return config.Paths.BASE_DIR / "data" / "runtime" / "agent_model_overrides.json"


def get_overrides() -> dict[str, str]:
    """agent_name → model_id (only explicitly-set overrides)."""
    path = overrides_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items() if v} if isinstance(data, dict) else {}
    except Exception as exc:  # noqa: BLE001
        logger.warning("agent overrides read failed: %s", exc)
        return {}


def get_override(agent_name: str) -> str | None:
    return get_overrides().get(agent_name)


def _save(data: dict[str, str]) -> bool:
    try:
        path = overrides_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("agent overrides write failed: %s", exc)
        return False


def set_override(agent_name: str, model_id: str) -> bool:
    name = (agent_name or "").strip()
    model = (model_id or "").strip()
    if not name or not model:
        return False
    data = get_overrides()
    data[name] = model
    return _save(data)


def clear_override(agent_name: str) -> bool:
    data = get_overrides()
    if agent_name not in data:
        return False
    data.pop(agent_name, None)
    return _save(data)


__all__ = ["overrides_path", "get_overrides", "get_override", "set_override", "clear_override"]
