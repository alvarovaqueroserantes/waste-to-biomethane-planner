# Onboarding

**Last Updated:** 2026-09-13
**Audience:** new engineers, new operators, new AI assistants meeting this repository for the first time.

This section is the **first-time-reader path**. Read the three files below in order — total reading time ≈ 30 minutes — and you'll have enough context to start contributing safely.

## Where knowledge lives

- **This repository** holds the code and the technical documentation that the doc-reference gate verifies against it ([Documentation Standards](../contributing/documentation-standards.md)).
- **`alvarovaqueroserantes/docs-vault`** holds the company knowledge about this product: business context, decisions, roadmap, audits and dated development records (plans, sign-offs, reports, deliverables, dossiers). Start with the Site Scout page in docs-vault docs/04-products; the records that left this repository on 2026-09-13 are in the WTB records index. Don't add that kind of document here.

## The 30-minute path

1. **[Quickstart](quickstart.md)** (10 min) — Install the toolchain, run one anchored workflow against the bundled Region A PoC, and confirm the artefacts land where they should.
2. **[Repository Tour](repository-tour.md)** (15 min) — One-screen-per-subsystem walkthrough: `src/`, `frontend/`, `config/`, `data/`, `scripts/`, `tests/`, `docs/`.
3. **[Documentation Map](../README.md)** (5 min) — Skim the master index so you know where the deep dives live.

After that, pick a topic-specific deep dive from the master index based on what you'll be working on. Common starting points by role:

| Role | Next reading |
|---|---|
| Backend engineer | [Backend](../technical/backend.md) → [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md) → [Pipeline Stages](../technical/pipeline-stages.md) |
| Frontend engineer | [Frontend](../technical/frontend.md) → [API Reference](../api/api-reference.md) → [Streaming Surface](../technical/streaming-surface.md) |
| AI / agentic engineer | [Agents Overview](../agents/overview.md) → [Agentic Intelligence](../technical/agentic-intelligence.md) → [Tribunal Ensemble](../technical/tribunal-ensemble.md) |
| Operator | [Runbook](../operations/runbook.md) → [Operator Workflows](../workflows/operator-workflows.md) → [Environment Variables](../operations/environment-variables.md) |
| Region rollout (new country) | [Country Packs](../technical/country-packs.md) → [Deployment Manifests](../technical/deployment-manifests.md); background: the Country Bootstrap Agent design record (2026-05-26, docs-vault) |
| AI assistant (Codex / Claude Code) | [AI-Assistant Instructions](../contributing/ai-assistant-instructions.md) |

## What "done" looks like after onboarding

You can:

- Clone the repo, install backend + frontend dependencies, and run one anchored workflow end-to-end.
- Name the four phases of `SpatialIntelligenceWorkflow` and explain why each invariant holds.
- Open the right deep-dive doc for any subsystem, and check it against the code it cites.
- Tell a technical doc (here) from a plan, report or decision (docs-vault).

## See Also

- [Quickstart](quickstart.md)
- [Repository Tour](repository-tour.md)
- [Master Documentation Index](../README.md)
- [Contributing](../contributing/README.md)
