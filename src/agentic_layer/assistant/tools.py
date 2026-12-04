"""Platform Assistant — tools.

Every tool is grounded in real platform data (the cross-run KG, the Corporate-KB
RAG index, the swarm telemetry) — the agent never invents facts. Tools return a
uniform ``ToolOutcome`` (observation text the synthesiser reads + an optional
renderable artifact + citations), so the agent loop and the SSE layer stay
agnostic to which tool ran.

Artifacts the frontend renders:
  * ``graph``  — ``{nodes, links}`` (a compact `react-force-graph` mini-view)
  * ``chart``  — bar/line ``{series:[{label,value}]}`` (real KG counts, not
                 LLM-emitted numbers)
  * ``report`` — ``{title, sections:[{heading, body}]}`` (LLM-authored prose)
"""

from __future__ import annotations

import logging
from typing import Any, TypedDict

logger = logging.getLogger(__name__)


class ToolOutcome(TypedDict):
    observation: str
    artifact: dict[str, Any] | None
    citations: list[dict[str, Any]]


def _outcome(
    observation: str,
    *,
    artifact: dict[str, Any] | None = None,
    citations: list[dict[str, Any]] | None = None,
) -> ToolOutcome:
    return {"observation": observation, "artifact": artifact, "citations": citations or []}


class AssistantTools:
    """The grounded toolset. Dependencies are injectable for tests (a fake KG
    store / KB / insights callable); otherwise the live platform sources are
    resolved lazily."""

    def __init__(
        self,
        *,
        kg_store: Any | None = None,
        knowledge_base: Any | None = None,
        insights_fn: Any | None = None,
    ) -> None:
        self._kg_store = kg_store
        self._kb = knowledge_base
        self._kb_resolved = knowledge_base is not None
        self._insights_fn = insights_fn

    # ── KG tools ──────────────────────────────────────────────────────────
    def kg_search(
        self,
        *,
        query: str = "",
        country: str | None = None,
        feedstock: str | None = None,
        limit: int = 20,
    ) -> ToolOutcome:
        from src.api.kg_service import kg_search

        data = kg_search(
            kg_store=self._kg_store,
            query=query,
            country=country,
            feedstock=feedstock,
            limit=min(int(limit or 20), 50),
        )
        results = data["results"]
        if not results:
            return _outcome(
                f"kg_search(query={query!r}, country={country}, feedstock={feedstock}) "
                "matched no entities."
            )
        lines = [
            f"- {r['name']} ({r.get('country') or '?'}, {r.get('feedstock') or '?'}; "
            f"degree={r['degree']}, relevance={r.get('relevance')}, "
            f"capacity={r.get('volumeTpd')} t/d)"
            for r in results
        ]
        obs = (
            f"kg_search matched {data['totalMatched']} entities "
            f"(showing {len(results)}):\n" + "\n".join(lines)
        )
        citations = [
            {"type": "entity", "id": r["id"], "label": r["name"]}
            for r in results
            if r.get("id")
        ]
        return _outcome(obs, citations=citations)

    def kg_stats(self) -> ToolOutcome:
        from src.api.kg_service import kg_stats

        s = kg_stats(kg_store=self._kg_store)
        obs = (
            f"Knowledge graph: {s['entityCount']} entities, {s['edgeCount']} edges.\n"
            f"By feedstock: {s['byFeedstock']}\n"
            f"By country: {s['byCountry']}\n"
            f"By relation: {s['byPredicate']}\n"
            f"By type: {s['byEntityType']}"
        )
        return _outcome(obs)

    def kg_subgraph(
        self,
        *,
        country: str | None = None,
        feedstock: str | None = None,
        predicates: list[str] | None = None,
        min_confidence: float | None = None,
        limit: int | None = None,
    ) -> ToolOutcome:
        from src.api.kg_service import kg_graph

        data = kg_graph(
            kg_store=self._kg_store,
            country=country,
            feedstock=feedstock,
            predicates=",".join(predicates) if predicates else None,
            min_confidence=float(min_confidence or 0.0),
            limit=min(int(limit or 200), 1500),
        )
        title_bits = [b for b in (feedstock, country) if b]
        title = "Knowledge graph" + (f" — {' · '.join(title_bits)}" if title_bits else "")
        artifact = {
            "type": "graph",
            "title": title,
            "nodes": data["nodes"],
            "links": data["links"],
            "truncated": data["truncated"],
        }
        obs = (
            f"kg_subgraph returned {len(data['nodes'])} nodes / {len(data['links'])} edges "
            f"(filters: country={country}, feedstock={feedstock}, predicates={predicates}, "
            f"min_confidence={min_confidence})."
        )
        return _outcome(obs, artifact=artifact)

    def chart_kg_distribution(self, *, dimension: str = "country") -> ToolOutcome:
        from src.api.kg_service import kg_stats

        s = kg_stats(kg_store=self._kg_store)
        key = {
            "country": "byCountry",
            "feedstock": "byFeedstock",
            "predicate": "byPredicate",
            "entityType": "byEntityType",
        }.get(dimension, "byCountry")
        counts: dict[str, int] = s[key]
        series = [{"label": k, "value": v} for k, v in list(counts.items())[:12]]
        artifact = {
            "type": "chart",
            "chartKind": "bar",
            "title": f"KG entities by {dimension}",
            "series": series,
        }
        return _outcome(
            f"chart_kg_distribution({dimension}) → {len(series)} bars: {counts}",
            artifact=artifact,
        )

    def chart_kg_growth(self) -> ToolOutcome:
        from src.api.kg_service import kg_stats

        s = kg_stats(kg_store=self._kg_store)
        growth = s["growth"]
        series = [
            {"label": p["runRef"], "value": p["cumulativeNodes"]} for p in growth
        ]
        artifact = {
            "type": "chart",
            "chartKind": "line",
            "title": "Knowledge-graph growth (cumulative entities)",
            "series": series,
        }
        latest = series[-1]["value"] if series else 0
        return _outcome(
            f"chart_kg_growth → {len(series)} points, latest cumulative={latest}.",
            artifact=artifact,
        )

    # ── RAG ───────────────────────────────────────────────────────────────
    def _kb_instance(self) -> Any | None:
        if not self._kb_resolved:
            try:
                from src.agentic_layer.rag_knowledge_base import CorporateKnowledgeBase

                self._kb = CorporateKnowledgeBase()
            except Exception as exc:  # noqa: BLE001
                logger.debug("Corporate KB unavailable for the assistant: %s", exc)
                self._kb = None
            self._kb_resolved = True
        return self._kb

    def rag_retrieve(self, *, query: str, k: int = 5) -> ToolOutcome:
        kb = self._kb_instance()
        if kb is None:
            return _outcome("rag_retrieve: the Corporate knowledge base is not available.")
        try:
            passages = kb.retrieve_passages(query, k=min(int(k or 5), 10)) or []
        except Exception as exc:  # noqa: BLE001
            logger.debug("rag_retrieve failed: %s", exc)
            return _outcome(f"rag_retrieve failed: {exc}")
        if not passages:
            return _outcome(f"rag_retrieve(query={query!r}) found no passages.")
        lines: list[str] = []
        citations: list[dict[str, Any]] = []
        for p in passages:
            doc_id = str(p.get("doc_id") or p.get("chunk_id") or "doc")
            content = str(p.get("content") or "").strip().replace("\n", " ")
            lines.append(f"- [{doc_id}] {content[:400]}")
            citations.append({"type": "passage", "id": doc_id, "label": doc_id})
        return _outcome(
            f"rag_retrieve(query={query!r}) → {len(passages)} passages:\n" + "\n".join(lines),
            citations=citations,
        )

    # ── swarm status ────────────────────────────────────────────────────────
    def swarm_status(self) -> ToolOutcome:
        insights_fn = self._insights_fn
        if insights_fn is None:
            from src.runtime.swarm.insights import (
                swarm_insights as insights_fn,  # type: ignore[assignment]
            )
        try:
            data = insights_fn(limit=1)
        except Exception as exc:  # noqa: BLE001
            return _outcome(f"swarm_status unavailable: {exc}")
        latest = data.get("latest") or {}
        obs = (
            f"Swarm posture: enabled={data.get('enabled')}, mode={data.get('mode')}, "
            f"feedstocks={data.get('feedstocks')}, cycles={data.get('cycleCount')}.\n"
            f"Latest cycle: desksRun={latest.get('desksRun')}, "
            f"regions={latest.get('cellsTotal')}, spentUsdToday={latest.get('spentUsdToday')}, "
            f"budgetRemainingUnits={latest.get('budgetRemainingUnits')}."
        )
        return _outcome(obs)

    # ── producer ──────────────────────────────────────────────────────────
    def compose_report(
        self, *, title: str, sections: list[dict[str, Any]] | None
    ) -> ToolOutcome:
        clean_sections = [
            {"heading": str(s.get("heading") or ""), "body": str(s.get("body") or "")}
            for s in (sections or [])
            if isinstance(s, dict) and (s.get("heading") or s.get("body"))
        ]
        artifact = {
            "type": "report",
            "title": title or "Report",
            "sections": clean_sections,
        }
        return _outcome(
            f"compose_report({title!r}) → {len(clean_sections)} sections.",
            artifact=artifact,
        )

    # ── map / table / code artifacts (real KG data, never invented) ─────────
    def entities_map(
        self, *, country: str | None = None, feedstock: str | None = None, limit: int | None = None
    ) -> ToolOutcome:
        """Geolocated KG entities → a `map` artifact for the cockpit MapLibre mini-map."""
        from src.api.kg_service import kg_graph

        data = kg_graph(
            kg_store=self._kg_store, country=country, feedstock=feedstock,
            limit=min(int(limit or 500), 2000),
        )
        points = [
            {
                "lat": n["lat"], "lon": n["lon"], "label": n.get("label"),
                "feedstock": n.get("feedstock"), "country": n.get("country"),
            }
            for n in data["nodes"]
            if n.get("lat") is not None and n.get("lon") is not None
        ]
        title_bits = [b for b in (feedstock, country) if b]
        artifact = {
            "type": "map",
            "title": "Sites" + (f" — {' · '.join(title_bits)}" if title_bits else ""),
            "points": points,
        }
        return _outcome(
            f"entities_map(country={country}, feedstock={feedstock}) → {len(points)} geolocated sites.",
            artifact=artifact,
        )

    def compare_entities(
        self, *, country: str | None = None, feedstock: str | None = None, limit: int | None = None
    ) -> ToolOutcome:
        """Top KG entities → a sortable `table` artifact (name/country/feedstock/degree/relevance/capacity)."""
        from src.api.kg_service import kg_search

        data = kg_search(
            kg_store=self._kg_store, country=country, feedstock=feedstock,
            limit=min(int(limit or 15), 50),
        )
        columns = [
            {"key": "name", "label": "Entity"},
            {"key": "country", "label": "Country"},
            {"key": "feedstock", "label": "Feedstock"},
            {"key": "degree", "label": "Links", "align": "right"},
            {"key": "relevance", "label": "Relevance", "align": "right"},
            {"key": "volumeTpd", "label": "t/day", "align": "right"},
        ]
        rows = [
            {c["key"]: r.get(c["key"]) for c in columns} for r in data["results"]
        ]
        artifact = {"type": "table", "title": "Entity comparison", "columns": columns, "rows": rows}
        return _outcome(
            f"compare_entities(country={country}, feedstock={feedstock}) → {len(rows)} rows.",
            artifact=artifact,
        )

    def kg_query_artifact(
        self,
        *,
        country: str | None = None,
        feedstock: str | None = None,
        predicates: list[str] | None = None,
    ) -> ToolOutcome:
        """Render the Cypher the KG query corresponds to → a `code` artifact (transparency)."""
        where: list[str] = []
        if country:
            where.append(f"e.country_iso2 = '{country.upper()}'")
        if feedstock:
            where.append(f"e.feedstock_category = '{feedstock.lower()}'")
        rel = "|".join(p.upper() for p in predicates) if predicates else ""
        rel_clause = f"-[r:{rel}]->(o:Entity)" if rel else "-[r]->(o:Entity)"
        where_clause = ("\nWHERE " + " AND ".join(where)) if where else ""
        source = f"MATCH (e:Entity){rel_clause}{where_clause}\nRETURN e, r, o\nLIMIT 200"
        artifact = {"type": "code", "title": "KG query (Cypher)", "language": "cypher", "source": source}
        return _outcome("kg_query_artifact → generated the Cypher for this slice.", artifact=artifact)

    # ── web research ────────────────────────────────────────────────────────
    def web_search(self, *, query: str, k: int = 5) -> ToolOutcome:
        """External web search (DuckDuckGo, same lib the MCP server uses) for
        market/regulatory intel. Returns a digest + source citations."""
        try:
            from ddgs import DDGS  # type: ignore
        except Exception as exc:  # noqa: BLE001 — optional dep
            return _outcome(f"web_search unavailable: {exc}")
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=min(int(k or 5), 8)))
        except Exception as exc:  # noqa: BLE001
            logger.debug("web_search failed: %s", exc)
            return _outcome(f"web_search failed: {exc}")
        if not results:
            return _outcome(f"web_search(query={query!r}) found nothing.")
        lines: list[str] = []
        citations: list[dict[str, Any]] = []
        for r in results:
            title = str(r.get("title") or "result").strip()
            href = str(r.get("href") or r.get("url") or "").strip()
            body = str(r.get("body") or "").strip().replace("\n", " ")
            lines.append(f"- {title}: {body[:240]} ({href})")
            if href:
                citations.append({"type": "web", "id": href, "label": title[:80]})
        return _outcome(
            f"web_search(query={query!r}) → {len(results)} results:\n" + "\n".join(lines),
            citations=citations,
        )

    # ── MCP-backed domain simulation (via the MCP host) ──────────────────────
    def simulate_blend(
        self, *, pome_tpd: float | None = None, poultry_tpd: float | None = None
    ) -> ToolOutcome:
        """ThermoOracle biomethane-yield projection for a POME + poultry blend,
        called through the **MCP host** (`simulate_feedstock_blend`). Real numbers,
        not LLM-invented; fail-soft when the MCP server is unavailable."""
        from src.agentic_layer.assistant.mcp_host import get_mcp_host

        args = {"pome_tons": float(pome_tpd or 0.0), "poultry_tons": float(poultry_tpd or 0.0)}
        res = get_mcp_host().call_tool("simulate_feedstock_blend", args)
        if not res.get("ok"):
            return _outcome(f"simulate_blend unavailable: {res.get('error')}")
        return _outcome(f"simulate_feedstock_blend({args}) → {res['result']}")

    def project_ci(
        self,
        *,
        total_biomass_tons: float | None = None,
        mean_feedstock_transport_km: float | None = None,
        hub_to_gateway_km: float | None = None,
        heat_offset_pct: float | None = None,
        poultry_mix_ratio: float | None = None,
    ) -> ToolOutcome:
        """Carbon-intensity (CI) projection for a hub, via the MCP host
        (`project_ci_score`). Real engineering numbers; fail-soft."""
        from src.agentic_layer.assistant.mcp_host import get_mcp_host

        args = {
            "total_biomass_tons": float(total_biomass_tons or 0.0),
            "mean_feedstock_transport_km": float(mean_feedstock_transport_km or 0.0),
            "hub_to_gateway_km": float(hub_to_gateway_km or 0.0),
            "heat_offset_pct": float(heat_offset_pct or 0.0),
            "poultry_mix_ratio": float(poultry_mix_ratio or 0.0),
        }
        res = get_mcp_host().call_tool("project_ci_score", args)
        if not res.get("ok"):
            return _outcome(f"project_ci unavailable: {res.get('error')}")
        return _outcome(f"project_ci_score({args}) → {res['result']}")

    def carbon_economics(
        self,
        *,
        total_biomass_tons: float | None = None,
        mean_feedstock_transport_km: float | None = None,
        hub_to_gateway_km: float | None = None,
        heat_offset_pct: float | None = None,
        poultry_mix_ratio: float | None = None,
        co2_price_eur_ton: float | None = None,
    ) -> ToolOutcome:
        """Carbon economics (credits + €) for a hub, via the MCP host
        (`estimate_carbon_economics`). Real numbers; fail-soft."""
        from src.agentic_layer.assistant.mcp_host import get_mcp_host

        args = {
            "total_biomass_tons": float(total_biomass_tons or 0.0),
            "mean_feedstock_transport_km": float(mean_feedstock_transport_km or 0.0),
            "hub_to_gateway_km": float(hub_to_gateway_km or 0.0),
            "heat_offset_pct": float(heat_offset_pct or 0.0),
            "poultry_mix_ratio": float(poultry_mix_ratio or 0.0),
        }
        if co2_price_eur_ton is not None:
            args["co2_price_eur_ton"] = float(co2_price_eur_ton)
        res = get_mcp_host().call_tool("estimate_carbon_economics", args)
        if not res.get("ok"):
            return _outcome(f"carbon_economics unavailable: {res.get('error')}")
        return _outcome(f"estimate_carbon_economics({args}) → {res['result']}")

    def trigger_swarm_run(
        self,
        *,
        countries: list[str] | None = None,
        provider: str = "claude",
        mode: str = "live",
        workers: int = 1,
        hours: float = 12.0,
    ) -> ToolOutcome:
        """Start a country-scoped, model-chosen autonomous swarm run (daemon + worker(s))."""
        from src.api.swarm_service import start_swarm_run

        if not countries:
            return _outcome("trigger_swarm_run failed: countries list is required and cannot be empty.")

        try:
            res = start_swarm_run(
                countries=countries,
                provider=provider,
                mode=mode,
                workers=workers,
                hours=hours,
            )
            obs = f"trigger_swarm_run successfully started: {res.get('message')}"
            return _outcome(obs)
        except Exception as exc:
            return _outcome(f"trigger_swarm_run failed: {exc}")


__all__ = ["AssistantTools", "ToolOutcome"]
