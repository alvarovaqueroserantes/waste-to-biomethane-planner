# Tribunal Ensemble Consensus

**Last Updated:** 2026-05-21
**Roadmap:** Roadmap 3.1, 3.2, 3.3 — signed off across Phase 8 sign-offs and the Narrative Dossier Integration brief.
**Source files:** [src/agentic_layer/graph/agents/debate_orchestrator.py](../../src/agentic_layer/graph/agents/debate_orchestrator.py), [src/agentic_layer/graph/agents/tribunal_consensus.py](../../src/agentic_layer/graph/agents/tribunal_consensus.py), [src/agentic_layer/services/tribunal_critic.py](../../src/agentic_layer/services/tribunal_critic.py), [src/agentic_layer/services/constitutional_critic.py](../../src/agentic_layer/services/constitutional_critic.py).

## Why an ensemble?

A single adversarial debate is sensitive to LLM temperature and seed noise. For multi-million-€ investment decisions, the platform should detect *the variance itself* — if two independent debates land on different verdicts, that disagreement is information.

The ensemble pattern runs the CFO vs. Risk tribunal **N independent times** with varied temperatures, then aggregates the verdicts via weighted majority. Disagreement does not silently average out; it triggers a `CONSENSUS_DISAGREEMENT_HIGH` flag that the operator sees on the verdict.

## The single-run tribunal

Before the ensemble layer, each individual run is itself a non-trivial debate.

### Specialists invoked before debate

The supervisor (`graph/agents/supervisor.py`) always routes through these specialists *before* the tribunal:

- **Logistics agent** — TDA cocycles, void geometry, pipeline routing feasibility.
- **Neuro-Logistics agent** — Constraint-Aware Retrieval Module (CARM).
- **Chemistry agent** — C:N ratio, Haldane toxicity, methane yield bounds.
- **Regulatory agent** — Permits, FIT rates, compliance risk (Roadmap 3.3 / Step 8.5).
- **Environmental agent** — EIA-style review: land use, protected areas, odour/effluent (Roadmap 3.3 / Step 8.5).
- **Community agent** — Social-license-to-operate, stakeholder engagement (Roadmap 3.3 / Step 8.5).
- **Contract agent** — Supply/off-take agreements, volume floors, counterparty concentration (Roadmap 3.3 / Step 8.5).

Their findings populate `state.agent_reports`. The tribunal then reads those reports as its primary evidence base.

### The CFO vs. Risk debate

Inside `debate_orchestrator.py`:

1. **CFO opens.** Argues for / against on financial grounds, citing structured data and uncertainty bounds.
2. **Risk responds.** Argues for HALT / CONDITIONAL grounded in data citations and risk flags.
3. **Rounds repeat** until consensus or `MAX_ROUNDS`.
4. **Verdict resolved** via `_resolve_verdict()` into `PROCEED | CONDITIONAL | HALT`.

### Constitutional Critic (TR1–TR4) (Roadmap 3.1 / Step 8.3)

Before any CFO or Risk message enters the debate transcript, [tribunal_critic.py](../../src/agentic_layer/services/tribunal_critic.py) enforces four hard rules:

- **TR1** — CFO arguments must cite ≥ 1 financial metric **with uncertainty bounds**.
- **TR2** — Risk HALT must ground in ≥ 1 `data_citations` **and** ≥ 1 `risk_flags` token.
- **TR3** — Competitor claims must cite `regional_intelligence_context`.
- **TR4** — Numeric figures must be traceable to structured data (advisory, not critical).

On violation: one-shot LLM revision; if still violated, mark the message and let it through with an audit tag. This prevents hallucinated arguments from polluting consensus voting.

## The ensemble (Roadmap 3.2 / Step 8.4)

When `WTB_TRIBUNAL_ENSEMBLE_RUNS=N` (N ≥ 2), the orchestrator runs the single-tribunal flow **N times** with varied temperatures:

```text
Run 1: temperature 0.10
Run 2: temperature 0.25
Run 3: temperature 0.40
Run 4: temperature 0.55
Run 5: temperature 0.70
…
```

Step is **0.15**, starting at **0.10**, capped at **1.00**. The progression ensures every run sees a meaningfully different "personality" of the same model.

### Weighted majority (`tribunal_consensus.py`)

Each run produces a `ConsensusInput`:

```text
recommendation     PROCEED | CONDITIONAL | HALT
consensus_reached  bool   (did CFO + Risk agree internally?)
rounds_completed   int
risk_flags         tuple of risk-flag tokens
seed_label         e.g. "temp=0.40"
```

Voting:

- **Base weight = 1.0** per run.
- **+0.25** if the run reached internal consensus (CFO and Risk both landed on the same recommendation).
- **Sticky-HALT tie-break:** when the vote has a tie *and* any run carries `P10_ROI_NEGATIVE` or `P10_LOSS_POSSIBLE`, the tie resolves toward HALT. This is deliberate conservatism — the platform prefers a false negative over a false positive on capital deployment.
- **`CONSENSUS_DISAGREEMENT_HIGH`** flag is set when there is ≥ 1 distinct recommendation across ≥ 3 runs.

Output:

```json
{
  "recommendation": "CONDITIONAL",
  "ensemble_size": 5,
  "ensemble_votes": {"PROCEED": 2.25, "CONDITIONAL": 1.75, "HALT": 1.0},
  "ensemble_disagreement": "HIGH",
  "consensus_reached": false,
  "field_operations_tasks": [...]
}
```

### Performance trade-off

`N=5` ensemble triples → quintuples the tribunal wall-clock (each run is independent). Prompt caching reduces the marginal cost significantly — the system prompt and the agent-report block hit cache across the N runs.

Recommended:

- Single-run for fast iteration and dev cycles (default).
- N=3 for default production gates.
- N=5 for high-stakes investment decisions or when prior runs show high variance.

## Narrative dossier integration (Step 8.6)

After the ensemble verdict resolves, the **Narrative Agent** reads:

- All N tribunal transcripts.
- The aggregated verdict.
- The full agent reports (logistics, chemistry, regulatory, environmental, community, contract).
- Field operations tasks emitted by Risk.
- Memo templates / dossiers from RAG.

It synthesises a single Investment Memo using a higher narrative LLM (`WTB_CLAUDE_NARRATIVE_MODEL`). The memo includes:

- Executive summary
- Business case snapshot
- Due-diligence findings (per specialist)
- Risk register (with disagreement annotation if applicable)
- Field operations action plan
- Appendices: tribunal transcript(s), audit trails, full agent reports

## Configuration

| Variable | Default | Effect |
|---|---|---|
| `WTB_TRIBUNAL_ENSEMBLE_RUNS` | `1` | Number of independent tribunal runs |
| `WTB_TRIBUNAL_CRITIC_ENABLED` | `1` | TR1–TR4 hard-rule enforcement on tribunal messages; a critical violation triggers one revision round-trip |
| `WTB_CLAUDE_DEBATE_MODEL` | inherits `WTB_CLAUDE_MODEL` | Model used for CFO + Risk turns |
| `WTB_CLAUDE_NARRATIVE_MODEL` | inherits `WTB_CLAUDE_MODEL` | Model used for memo synthesis |

## Risk flags

The recognised risk-flag tokens are:

- `P10_ROI_NEGATIVE` — bottom-decile ROI is below zero
- `P10_LOSS_POSSIBLE` — non-trivial probability of capital loss
- `MARKET_RISK` — uncertain off-take / pricing
- `COMPETITOR_DENSITY_HIGH` — saturated local supply
- `CAPEX_UNCERTAINTY_HIGH` — wide CAPEX confidence interval
- `ROI_SPREAD_EXCESSIVE` — high IRR variance
- `REGULATORY_FRICTION` — emerging permit / compliance issues
- `ENVIRONMENTAL_CONCERN` — protected-area proximity / community impact
- `COUNTERPARTY_CONCENTRATION` — single-source supply contracts

The sticky-HALT tie-break is keyed on the first two; the rest contribute to the risk register without forcing a tie-break decision.

## Tests

- [tests/test_tribunal_consensus.py](../../tests/test_tribunal_consensus.py) — weighted majority, sticky-HALT, disagreement flag.
- [tests/test_tribunal_critic.py](../../tests/test_tribunal_critic.py) — TR1–TR4 enforcement + revision.
- [tests/test_tribunal_label_generator.py](../../tests/test_tribunal_label_generator.py) — RLAIF label emission from verdicts.
- [tests/test_constitutional_critic.py](../../tests/test_constitutional_critic.py) — Constitutional critic for SiteScout candidates.
- [tests/test_debate_agents.py](../../tests/test_debate_agents.py) — single-run debate end-to-end.

## See Also

- [Agentic Intelligence](agentic-intelligence.md) — full LangGraph topology
- [Agents Overview](../agents/overview.md) — specialist responsibilities
- [Learning Loop (RLAIF)](../agents/learning-loop.md) — how tribunal verdicts feed GATv2 fine-tuning
- Research Roadmap — Items 3.1, 3.2, 3.3
