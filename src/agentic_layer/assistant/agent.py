"""Platform Assistant — the agentic loop.

The repo's provider wrappers (`FallbackChatModel` / `OpenAICompatChatModel`)
expose ``invoke`` + ``with_structured_output`` but *not* native tool-calling or
streaming. So the agent is a **structured-output ReAct loop**: a planning model
emits a typed ``AssistantPlan`` (which tool + args, or ``final``); the loop runs
the tool, appends the observation, and repeats; once the planner says ``final``
(or the step budget is hit) a free-form **synthesis** call writes the grounded
prose answer. Tool steps + artifacts + answer tokens are yielded as events for
the SSE layer.

Model choice is by ``provider``: ``claude`` → Opus 4.8 (synthesis quality),
``deepseek`` → DeepSeek (cheap) with a graceful fall-back to Claude when the key
is missing. Everything is injectable for tests (a fake planner returning canned
plans + a fake synthesizer).
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agentic_layer.assistant.tools import AssistantTools, ToolOutcome

logger = logging.getLogger(__name__)

DEFAULT_ASSISTANT_MODEL = "claude-opus-4-8"
MAX_STEPS = 6
_CHUNK = 28

ToolName = Literal[
    "kg_search",
    "kg_stats",
    "kg_subgraph",
    "chart_kg_distribution",
    "chart_kg_growth",
    "entities_map",
    "compare_entities",
    "kg_query_artifact",
    "rag_retrieve",
    "web_search",
    "swarm_status",
    "trigger_swarm_run",
    "simulate_blend",
    "project_ci",
    "carbon_economics",
    "compose_report",
    "final",
]


class ReportSection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    heading: str = ""
    body: str = ""


class AssistantPlan(BaseModel):
    """One ReAct step the planner emits. Explicit optional fields (rather than a
    free-form dict) keep structured output reliable across Claude + DeepSeek."""

    model_config = ConfigDict(extra="ignore")

    thought: str = Field(default="", description="one sentence on what to do next and why")
    tool: ToolName = Field(description="the tool to call, or 'final' to answer the user")
    # shared tool args (only the relevant ones are read per tool)
    query: str | None = None
    country: str | None = None
    countries: list[str] | None = None
    feedstock: str | None = None
    predicates: list[str] | None = None
    min_confidence: float | None = None
    limit: int | None = None
    k: int | None = None
    dimension: Literal["country", "feedstock", "predicate", "entityType"] | None = None
    report_title: str | None = None
    report_sections: list[ReportSection] | None = None
    # simulate_blend args (tonnes of each feedstock to blend)
    pome_tpd: float | None = None
    poultry_tpd: float | None = None
    # project_ci / carbon_economics args (hub-level techno-economic inputs)
    total_biomass_tons: float | None = None
    mean_feedstock_transport_km: float | None = None
    hub_to_gateway_km: float | None = None
    heat_offset_pct: float | None = None
    poultry_mix_ratio: float | None = None
    co2_price_eur_ton: float | None = None
    # trigger_swarm_run args
    provider: str | None = None
    mode: str | None = None
    workers: int | None = None
    hours: float | None = None


_TOOL_CATALOG = """\
Tools (call ONE per step; set tool="final" when you have enough to answer):
- kg_search(query, country?, feedstock?, limit?) — find entities in the knowledge graph by name/facet.
- kg_stats() — headline KG counts (by feedstock/country/relation/type) + growth.
- kg_subgraph(country?, feedstock?, predicates?, min_confidence?, limit?) — render a GRAPH artifact of a slice.
- chart_kg_distribution(dimension) — render a BAR CHART of KG counts by country|feedstock|predicate|entityType.
- chart_kg_growth() — render a LINE CHART of cumulative KG growth over runs.
- entities_map(country?, feedstock?, limit?) — render a MAP artifact of geolocated sites.
- compare_entities(country?, feedstock?, limit?) — render a sortable TABLE artifact comparing top entities.
- kg_query_artifact(country?, feedstock?, predicates?) — render the CYPHER for this slice (transparency).
- rag_retrieve(query, k?) — retrieve passages from the Corporate knowledge base.
- web_search(query, k?) — external web search for market/regulatory intel (cited).
- swarm_status() — current autonomous-swarm posture + latest cycle.
- trigger_swarm_run(countries, provider?, mode?, workers?, hours?) — trigger a country-scoped autonomous discovery swarm run.
- simulate_blend(pome_tpd, poultry_tpd) — ThermoOracle biomethane yield for a POME+poultry blend (real numbers via MCP).
- project_ci(total_biomass_tons, mean_feedstock_transport_km, hub_to_gateway_km, heat_offset_pct?, poultry_mix_ratio?) — carbon-intensity projection (MCP).
- carbon_economics(total_biomass_tons, mean_feedstock_transport_km, hub_to_gateway_km, heat_offset_pct?, poultry_mix_ratio?, co2_price_eur_ton?) — carbon credits + € (MCP).
- compose_report(report_title, report_sections=[{heading, body}]) — render a structured REPORT artifact.
- final — stop calling tools; the next step writes the answer."""

_PLANNER_SYSTEM = (
    "You are the senior planning brain of the Biomethane Planner platform assistant, specializing in anaerobic digestion (AD) feedstock networks, mapping waste-to-biomethane sourcing, and carbon economics.\n"
    "Your objective: decide the SINGLE next tool to call to gather grounded evidence for the user's question, or choose 'final' to synthesize your answer.\n\n"
    "CRITICAL TOOL SEQUENCING & ESCALATION RULES:\n"
    "1. Feedstock & Siting Suitability: When evaluating feedstock blends or project viability, ALWAYS call `simulate_blend` to get thermodynamic yield numbers BEFORE calling `project_ci` or `carbon_economics`.\n"
    "2. Geographic Sourcing: To evaluate available feedstock in a country (e.g. CountryA), first call `kg_stats` to verify counts, then `kg_subgraph` to see connection topology, then `entities_map` to get coordinates, then `final`.\n"
    "3. Fail-Soft Escalation: If `kg_search` or `rag_retrieve` returns 0 matches, escalate immediately. Try broader query terms, or run a `web_search` for regulatory/market info. Do not stop with empty results.\n"
    "4. Swarm Posture: Today's date is 2026-06-21. If the user asks about active run status, posture, or latest cycles, call `swarm_status`. If database data for a country is stale or missing, call `trigger_swarm_run` to launch a discovery sweep.\n"
    "5. Thought Constraint: You MUST keep the 'thought' field STRICTLY under 120 characters and formatted as a single sentence for the Cockpit UI stream. Violations will break rendering.\n\n"
    + _TOOL_CATALOG
)

_SYNTH_SYSTEM = (
    "You are the Biomethane Planner platform assistant — an expert on waste-to-biomethane siting, anaerobic digestion (AD) networks, and spatiotemporal logistics.\n"
    "Address the user professionally and concisely, grounded ONLY in the tool findings below. Never invent facts, numbers, or capabilities.\n\n"
    "AD BIOCHEMISTRY QUICK REFERENCE:\n"
    "Feedstock        | BMP (Nm³CH₄/t VS) | C:N    | Inhibitors\n"
    "-----------------|-------------------|--------|--------------------\n"
    "POME             | 280-320            | 15-20  | Phenolics (pre-treat)\n"
    "Poultry litter   | 200-240            | 6-8    | NH₃ (dilute or co-digest)\n"
    "Food waste       | 300-450            | 14-18  | Salt/fat overload\n"
    "HoReCa (FOG)     | 550-650            | 25-30  | Stable; co-digest ideal\n"
    "Dairy effluent   | 150-200            | 8-12   | Antibiotics (seasonal)\n"
    "Slaughterhouse   | 200-280            | 3-5    | High NH₃; pH control\n"
    "Rubber effluent  | 180-220            | 35-40  | Ammonia-tolerant\n"
    "Rice husk        | 80-120             | 40-80  | Low biodegradability\n"
    "Cassava starch   | 250-350            | 20-25  | CN⁻ from fresh peel\n"
    "---------------------------------------------------------------------\n"
    "OLR limit (CSTR): ≤ 4 kg VS/m³/day | HRT optimum: 20-30 days | pH optimum: 6.8-7.4\n\n"
    "RESPONSE FORMATTING RULES:\n"
    "- Always use clear markdown headers for multi-part answers.\n"
    "- Use standard markdown tables to compare entities or present metrics; avoid plain text lists for tabular data.\n"
    "- Use bullet lists for structured findings.\n"
    "- Cite KG entities as **[Entity Name]** (feedstock: X, country: Y). Cite web/document sources as [URL or Document ID](url_or_id).\n"
    "- Length calibration: keep simple lookup answers extremely concise (≤ 2 paragraphs). For complex siting suitability or multi-component reports, provide a comprehensive analysis (≤ 600 words).\n"
    "- Conversation Context: Resolve ambiguity by looking at the conversation history. Avoid repeating previous answers or duplicate information. Respond to updates or corrections directly.\n"
    "- Note: The LLM Wiki (heuristics, regional profiles, feedstock guidelines) is indexed in the Corporate Knowledge Base. Use RAG retrieval to search it for rules, regional profiles, and heuristics."
)


def _make_model(provider: str, *, temperature: float, model: str | None = None) -> Any:
    """Build a chat model for the assistant. ``deepseek`` degrades to Claude when
    the DeepSeek key is missing (mirrors the discovery provider switch)."""
    provider = (provider or "claude").strip().lower()
    if provider == "deepseek":
        try:
            from src.agentic_layer.claude_provider import build_deepseek_model

            return build_deepseek_model(temperature=temperature, role="assistant")
        except Exception as exc:  # noqa: BLE001 — graceful fallback
            logger.warning("Assistant: DeepSeek unavailable (%s); using Claude.", exc)
    from src.agentic_layer.claude_provider import build_claude_chat_model

    return build_claude_chat_model(model=model or DEFAULT_ASSISTANT_MODEL, temperature=temperature)


def _chunks(text: str, size: int = _CHUNK) -> Iterator[str]:
    for i in range(0, len(text), size):
        yield text[i : i + size]


def stream_text(model: Any, messages: list[Any]) -> Iterator[str]:
    """Stream text deltas from a chat model for the final answer.

    Uses real token streaming when the model exposes a usable ``.stream()``
    (the provider wrappers do, via ChatAnthropic); falls back to
    ``invoke()`` + post-hoc chunking for models without it (test fakes /
    non-streaming providers). If a real stream errors *after* emitting text it
    stops (the partial answer stands) rather than re-running and duplicating."""
    stream_fn = getattr(model, "stream", None)
    if callable(stream_fn):
        produced = False
        try:
            for delta in stream_fn(messages):
                if isinstance(delta, str) and delta:
                    produced = True
                    yield delta
            return
        except Exception as exc:  # noqa: BLE001
            if produced:
                logger.warning("Synthesis stream errored after partial output: %s", exc)
                return
            logger.warning("Synthesis stream failed pre-output (%s); using invoke.", exc)
    result = model.invoke(messages)
    content = getattr(result, "content", result)
    text = content if isinstance(content, str) else str(content)
    yield from _chunks(text)


def _dedupe_citations(citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for c in citations:
        key = (str(c.get("type")), str(c.get("id")))
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def plan_input_summary(plan: AssistantPlan) -> dict[str, Any]:
    """The non-empty plan args, for a readable `tool_call` event."""
    fields = (
        "query", "country", "countries", "feedstock", "predicates", "min_confidence",
        "limit", "k", "dimension", "report_title", "pome_tpd", "poultry_tpd",
        "total_biomass_tons", "mean_feedstock_transport_km", "hub_to_gateway_km",
        "heat_offset_pct", "poultry_mix_ratio", "co2_price_eur_ton",
        "provider", "mode", "workers", "hours",
    )
    return {f: getattr(plan, f) for f in fields if getattr(plan, f) not in (None, "", [])}


# Read-only, artifact-producing tools whose artifacts can be re-run in place from
# the cockpit (interactive / generative UI). Their outcomes are stamped with
# `tool` + `params` provenance so the FE knows what produced an artifact.
_REFRESHABLE_ARTIFACT_TOOLS = frozenset({
    "chart_kg_distribution", "chart_kg_growth", "entities_map",
    "compare_entities", "kg_subgraph", "kg_query_artifact",
})


def _with_provenance(outcome: ToolOutcome, plan: AssistantPlan) -> ToolOutcome:
    """Stamp a refreshable artifact with `{tool, params}` so the cockpit can
    offer "refresh in place" controls. No-op when there's no dict artifact."""
    artifact = outcome.get("artifact")
    if isinstance(artifact, dict):
        artifact["tool"] = plan.tool
        artifact["params"] = plan_input_summary(plan)
    return outcome


def execute_plan(tools: AssistantTools, plan: AssistantPlan) -> ToolOutcome:
    """Dispatch one plan step to its tool. Shared by the single-agent loop and
    the multi-agent specialists so the tool wiring lives in exactly one place."""
    t = plan.tool
    if t == "kg_search":
        return tools.kg_search(
            query=plan.query or "", country=plan.country, feedstock=plan.feedstock,
            limit=plan.limit or 20,
        )
    if t == "kg_stats":
        return tools.kg_stats()
    if t == "kg_subgraph":
        return _with_provenance(tools.kg_subgraph(
            country=plan.country, feedstock=plan.feedstock, predicates=plan.predicates,
            min_confidence=plan.min_confidence, limit=plan.limit,
        ), plan)
    if t == "chart_kg_distribution":
        return _with_provenance(tools.chart_kg_distribution(dimension=plan.dimension or "country"), plan)
    if t == "chart_kg_growth":
        return _with_provenance(tools.chart_kg_growth(), plan)
    if t == "entities_map":
        return _with_provenance(
            tools.entities_map(country=plan.country, feedstock=plan.feedstock, limit=plan.limit), plan
        )
    if t == "compare_entities":
        return _with_provenance(
            tools.compare_entities(country=plan.country, feedstock=plan.feedstock, limit=plan.limit), plan
        )
    if t == "kg_query_artifact":
        return _with_provenance(tools.kg_query_artifact(
            country=plan.country, feedstock=plan.feedstock, predicates=plan.predicates
        ), plan)
    if t == "rag_retrieve":
        return tools.rag_retrieve(query=plan.query or "", k=plan.k or 5)
    if t == "web_search":
        return tools.web_search(query=plan.query or "", k=plan.k or 5)
    if t == "swarm_status":
        return tools.swarm_status()
    if t == "trigger_swarm_run":
        return tools.trigger_swarm_run(
            countries=plan.countries,
            provider=plan.provider or "claude",
            mode=plan.mode or "live",
            workers=plan.workers or 1,
            hours=plan.hours or 12.0,
        )
    if t == "simulate_blend":
        return tools.simulate_blend(pome_tpd=plan.pome_tpd, poultry_tpd=plan.poultry_tpd)
    if t == "project_ci":
        return tools.project_ci(
            total_biomass_tons=plan.total_biomass_tons,
            mean_feedstock_transport_km=plan.mean_feedstock_transport_km,
            hub_to_gateway_km=plan.hub_to_gateway_km,
            heat_offset_pct=plan.heat_offset_pct, poultry_mix_ratio=plan.poultry_mix_ratio,
        )
    if t == "carbon_economics":
        return tools.carbon_economics(
            total_biomass_tons=plan.total_biomass_tons,
            mean_feedstock_transport_km=plan.mean_feedstock_transport_km,
            hub_to_gateway_km=plan.hub_to_gateway_km,
            heat_offset_pct=plan.heat_offset_pct, poultry_mix_ratio=plan.poultry_mix_ratio,
            co2_price_eur_ton=plan.co2_price_eur_ton,
        )
    if t == "compose_report":
        return tools.compose_report(
            title=plan.report_title or "Report",
            sections=[s.model_dump() for s in (plan.report_sections or [])],
        )
    return {"observation": f"Unknown tool {t!r}.", "artifact": None, "citations": []}


class PlatformAssistant:
    """Grounded, tool-calling conversational agent. Yields event dicts:
    ``thought`` · ``tool_call`` · ``tool_result`` · ``artifact`` · ``token`` ·
    ``citations`` · ``done`` · ``error``."""

    def __init__(
        self,
        *,
        provider: str = "claude",
        model: str | None = None,
        tools: AssistantTools | None = None,
        planner: Any | None = None,
        synthesizer: Any | None = None,
        max_steps: int = MAX_STEPS,
    ) -> None:
        self.provider = provider
        self._model = model
        self.tools = tools or AssistantTools()
        self._planner = planner
        self._synth = synthesizer
        self.max_steps = max_steps

    # ── model accessors (lazy) ───────────────────────────────────────────
    def _planner_model(self) -> Any:
        if self._planner is None:
            self._planner = _make_model(self.provider, temperature=0.0, model=self._model)
        return self._planner

    def _synth_model(self) -> Any:
        if self._synth is None:
            self._synth = _make_model(self.provider, temperature=0.3, model=self._model)
        return self._synth

    # ── helpers ───────────────────────────────────────────────────────────
    @staticmethod
    def _conversation_text(messages: list[dict[str, Any]]) -> str:
        lines = []
        for m in messages:
            role = str(m.get("role") or "user").upper()
            content = str(m.get("content") or "").strip()
            if content:
                lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def _execute(self, plan: AssistantPlan) -> ToolOutcome:
        return execute_plan(self.tools, plan)

    @staticmethod
    def _input_summary(plan: AssistantPlan) -> dict[str, Any]:
        return plan_input_summary(plan)

    def _plan(self, messages: list[dict[str, Any]], scratchpad: list[str]) -> AssistantPlan:
        from langchain_core.messages import HumanMessage, SystemMessage

        findings = "\n\n".join(scratchpad) if scratchpad else "(no findings yet)"
        human = (
            f"Conversation so far:\n{self._conversation_text(messages)}\n\n"
            f"Findings gathered so far:\n{findings}\n\n"
            "Choose the next tool, or 'final' if you can now answer."
        )
        planner = self._planner_model().with_structured_output(AssistantPlan)
        return planner.invoke([SystemMessage(content=_PLANNER_SYSTEM), HumanMessage(content=human)])

    def _synth_messages(self, messages: list[dict[str, Any]], scratchpad: list[str]) -> list[Any]:
        from langchain_core.messages import HumanMessage, SystemMessage

        findings = "\n\n".join(scratchpad) if scratchpad else "(no tool findings — answer from the conversation)"
        human = (
            f"Findings from tools:\n{findings}\n\n"
            f"Conversation:\n{self._conversation_text(messages)}\n\n"
            "Write the answer now."
        )
        return [SystemMessage(content=_SYNTH_SYSTEM), HumanMessage(content=human)]

    def _synthesize(self, messages: list[dict[str, Any]], scratchpad: list[str]) -> str:
        """Non-streaming synthesis (joins the streamed deltas) — kept for callers
        that want the whole answer string."""
        return "".join(stream_text(self._synth_model(), self._synth_messages(messages, scratchpad)))

    # ── main loop ─────────────────────────────────────────────────────────
    def stream(self, messages: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
        if not messages or not any(str(m.get("content") or "").strip() for m in messages):
            yield {"type": "error", "message": "Empty message."}
            yield {"type": "done"}
            return

        scratchpad: list[str] = []
        citations: list[dict[str, Any]] = []
        try:
            for _ in range(self.max_steps):
                try:
                    plan = self._plan(messages, scratchpad)
                except Exception as exc:  # noqa: BLE001 — degrade to direct synthesis
                    logger.warning("Assistant planner failed (%s); answering directly.", exc)
                    break
                if plan.thought:
                    yield {"type": "thought", "text": plan.thought}
                if plan.tool == "final":
                    break
                yield {"type": "tool_call", "tool": plan.tool, "input": self._input_summary(plan)}
                outcome = self._execute(plan)
                first_line = outcome["observation"].split("\n", 1)[0]
                yield {"type": "tool_result", "tool": plan.tool, "summary": first_line}
                if outcome["artifact"]:
                    yield {"type": "artifact", "artifact": outcome["artifact"]}
                citations.extend(outcome["citations"])
                scratchpad.append(f"[{plan.tool}] {outcome['observation']}")

            for delta in stream_text(self._synth_model(), self._synth_messages(messages, scratchpad)):
                yield {"type": "token", "text": delta}
            if citations:
                yield {"type": "citations", "citations": _dedupe_citations(citations)}
            yield {"type": "done"}
        except Exception as exc:  # noqa: BLE001 — never leak a 500 mid-stream
            logger.exception("Assistant stream failed")
            yield {"type": "error", "message": str(exc)}
            yield {"type": "done"}


__all__ = ["PlatformAssistant", "AssistantPlan", "ReportSection"]
