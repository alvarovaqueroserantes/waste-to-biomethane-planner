"""MCP host — the Agent Platform as an MCP client.

Makes the conversational agent a standards-based **MCP host**: it connects to
MCP servers via FastMCP's `Client` and exposes their tools to the agent —
our own server **in-memory** (MCP-protocol-correct, no network) plus any
external servers declared in `config/mcp_servers.yaml`. This unlocks the
domain tools (thermo blend, CI score, carbon economics, pipeline routing, run
readers) and an open extension point for third-party MCP servers.

`list_tools()` / `call_tool()` are **sync** wrappers over the async client
(`asyncio.run`; the agent runs in a worker thread with no live loop) and
**fail-soft** — a server hiccup yields an error outcome, never breaks chat.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
from typing import Any

from src.config.settings import config

logger = logging.getLogger(__name__)

_EXTERNAL_CONFIG = config.Paths.BASE_DIR / "config" / "mcp_servers.yaml"


def _run(coro: Any) -> Any:
    """Run an async coroutine to completion from either a sync or an async
    context. `asyncio.run` can't be called while a loop is already running (e.g.
    inside a FastAPI async route), so in that case we run it on a worker thread
    with its own loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)  # no loop running — normal sync path
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(coro)).result()


def _extract_result(res: Any) -> Any:
    """Pull a JSON-ish value out of a FastMCP CallToolResult (structured `data`
    when present, else concatenated text content)."""
    data = getattr(res, "data", None)
    if data is not None:
        return data
    structured = getattr(res, "structured_content", None)
    if structured:
        return structured
    content = getattr(res, "content", None) or []
    texts = [getattr(b, "text", "") for b in content if getattr(b, "text", "")]
    return "\n".join(texts) if texts else str(res)


def _load_external() -> dict[str, str]:
    """name → url/command from config/mcp_servers.yaml (optional)."""
    if not _EXTERNAL_CONFIG.exists():
        return {}
    try:
        import yaml

        data = yaml.safe_load(_EXTERNAL_CONFIG.read_text(encoding="utf-8")) or {}
        servers = data.get("servers") or {}
        return {str(k): str(v.get("url") or v.get("command") or v) for k, v in servers.items() if v}
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not read %s: %s", _EXTERNAL_CONFIG, exc)
        return {}


class McpHost:
    """Connects to our in-memory FastMCP server + external servers; lists/calls
    their tools for the agent. Defensive: any failure is reported, never raised."""

    def __init__(self, *, server: Any | None = None, external: dict[str, str] | None = None) -> None:
        self._server = server  # our FastMCP server object (in-memory transport)
        self._external = external if external is not None else _load_external()
        self._server_resolved = server is not None

    def _own_server(self) -> Any | None:
        if not self._server_resolved:
            try:
                from src.agentic_layer.mcp.server import mcp

                self._server = mcp
            except Exception as exc:  # noqa: BLE001
                logger.warning("Own MCP server unavailable: %s", exc)
                self._server = None
            self._server_resolved = True
        return self._server

    def _targets(self) -> list[tuple[str, Any]]:
        targets: list[tuple[str, Any]] = []
        own = self._own_server()
        if own is not None:
            targets.append(("wtb", own))
        for name, url in self._external.items():
            targets.append((name, url))
        return targets

    @staticmethod
    def _client(target: Any) -> Any:
        from fastmcp import Client

        return Client(target)

    def list_tools(self) -> list[dict[str, Any]]:
        """Every tool across all connected MCP servers: `{server, name, description}`."""
        out: list[dict[str, Any]] = []
        for label, target in self._targets():
            try:

                async def _ls(t: Any = target) -> Any:
                    async with self._client(t) as client:
                        return await client.list_tools()

                for tool in _run(_ls()):
                    out.append({
                        "server": label,
                        "name": tool.name,
                        "description": (getattr(tool, "description", "") or "")[:200],
                    })
            except Exception as exc:  # noqa: BLE001
                logger.warning("MCP list_tools failed for %s: %s", label, exc)
        return out

    def call_tool(self, name: str, args: dict[str, Any] | None = None, *, server: str | None = None) -> dict[str, Any]:
        """Call an MCP tool by name (default: our own server). Returns
        `{ok, result}` or `{ok: False, error}` — never raises."""
        target: Any = None
        if server is None or server == "wtb":
            target = self._own_server()
        else:
            target = self._external.get(server)
        if target is None:
            return {"ok": False, "error": f"MCP server {server or 'wtb'} unavailable."}
        try:

            async def _call() -> Any:
                async with self._client(target) as client:
                    return await client.call_tool(name, args or {})

            return {"ok": True, "result": _extract_result(_run(_call()))}
        except Exception as exc:  # noqa: BLE001
            logger.warning("MCP call_tool %s failed: %s", name, exc)
            return {"ok": False, "error": str(exc)}


_DEFAULT_HOST: McpHost | None = None


def get_mcp_host() -> McpHost:
    global _DEFAULT_HOST
    if _DEFAULT_HOST is None:
        _DEFAULT_HOST = McpHost()
    return _DEFAULT_HOST


def reset_mcp_host() -> None:
    """Test-only."""
    global _DEFAULT_HOST
    _DEFAULT_HOST = None


__all__ = ["McpHost", "get_mcp_host", "reset_mcp_host"]
