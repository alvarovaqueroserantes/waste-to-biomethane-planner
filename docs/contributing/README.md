# Contributing

**Last Updated:** 2026-09-13

This section is for engineers and AI assistants making changes to the Biomethane Planner repository. It is **not** an introduction to the platform — for that, start at [Onboarding](../onboarding/README.md).

## Authoritative documents

| Document | Audience | Purpose |
|---|---|---|
| [AI-Assistant Instructions](ai-assistant-instructions.md) | Codex / Claude Code / Cursor / any LLM | Operating rules, specialist modes, documentation rules, definition of done. Consolidates the former AGENTS.md; the root CLAUDE.md points here. |
| [Documentation Standards](documentation-standards.md) | Anyone editing `docs/` | What may live in `docs/`, the doc-reference gate, Markdown style, when to update which file. |
| [Branching Model](branching-model.md) | Everyone committing | Only `main` and `dev`; `feature/*` / `fix/*` → pull request into `dev`; fast-forward promotion to `main`. |

## Core rules in one screen

1. **`docs/` holds only what the doc-reference gate can verify.** Technical docs whose quoted file paths, `WTB_*` environment variables and relative links the gate checks, plus the repository and package `README.md` / CLAUDE.md files. Plans, reports, audits, sign-offs, deliverables, dossiers and changelogs are company knowledge: write them to `alvarovaqueroserantes/docs-vault` as dated records and link to them (CODE_REPO_DOCS_POLICY). The records that left on 2026-09-13 are in the WTB records index.
2. **Code is the source of truth for behaviour.** Documentation describes what the code does; if they disagree, the docs are wrong. Updating the code without updating the technical doc that describes it is incomplete work.
3. **Local knowledge graph first.** When `graphify-out/GRAPH_REPORT.md` exists (`graphify update .` builds it; it is not tracked), read it before broad code questions.
4. **Tests stay green.** `tests/workflow/` and the run-quality regression suites are non-negotiable.
5. **Branches:** only `main` and `dev`; see [Branching Model](branching-model.md).

Check the docs before committing a doc change:

```bash
python scripts/check_doc_references.py
```

## Where to file a change

| Change in… | Update this doc |
|---|---|
| `src/workflow.py` / `phase0_discovery.py` / `phase2_tribunal.py` | [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md) |
| `src/pipeline_orchestrator.py` (a sub-phase) | [Pipeline Stages](../technical/pipeline-stages.md) |
| `src/api/app.py` (new route) | [API Reference](../api/api-reference.md) |
| `src/agentic_layer/graph/` (LangGraph) | [Agentic Intelligence](../technical/agentic-intelligence.md) + [Agents Overview](../agents/overview.md) |
| `src/agentic_layer/services/` (new service) | [Agents Overview §2026-05-26 update](../agents/overview.md) + the topic-specific deep dive |
| `src/agentic_layer/specialists/` (new specialist) | [Specialists & Enrichers](../technical/specialists-and-enrichers.md) |
| `src/business_case/` overlay | [Business-Case Overlays](../technical/business-case-overlays.md) |
| `frontend/src/` change | [Frontend](../technical/frontend.md) |
| `config/country_packs/<ISO2>.yaml` | [Country Packs](../technical/country-packs.md) |
| `config/discovery_keywords/<cat>.yaml` | [Discovery Keywords](../technical/discovery-keywords.md) |
| `config/deployments/<region>.yaml` | [Deployment Manifests](../technical/deployment-manifests.md) |
| `tests/workflow/*.py` | [Testing](../operations/testing.md) |
| `scripts/` (new operator script) | [Runbook](../operations/runbook.md) |
| `ops/` (cron / SQL / Postgres / Windows) | [GNN Training](../technical/gnn-training.md) (cron) / [Persistence Layer](../technical/persistence-layer.md) + [Postgres Everywhere](../operations/postgres-everywhere.md) / [Windows Machine Prep](../operations/windows-machine-prep.md) |
| New top-level feature | New feature row in [Capabilities](../technical/capabilities.md); status reports and plans go to docs-vault |

## Definition of Done

A change is done only when:

- The repository remains coherent (no half-finished feature flags).
- Relevant tests have been run, or limitations are explained.
- The technical docs are updated and the doc-reference gate passes.
- The `git diff` is reviewable in a single sitting (split otherwise).

## See Also

- [AI-Assistant Instructions](ai-assistant-instructions.md)
- [Documentation Standards](documentation-standards.md)
- [Branching Model](branching-model.md)
- [Onboarding](../onboarding/README.md)
- [Master Documentation Index](../README.md)
