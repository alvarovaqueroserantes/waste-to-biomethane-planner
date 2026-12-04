# Documentation Standards

**Last Updated:** 2026-09-13
**Audience:** anyone editing files under `docs/`.

This file is the style guide and the rule for what may live in `docs/`. Read it before adding a new doc or touching the master index.

## 1. Hard rules

1. **Only what a gate can check lives here.** This repository follows the company CODE_REPO_DOCS_POLICY: a document may stay only if a gate can catch it lying. In practice that is a technical doc under `docs/` that the doc-reference gate checks (§11), a runbook a CI or deploy workflow names, or the `README.md` / CLAUDE.md of the repository or a package.
2. **Knowledge goes to docs-vault.** Plans, roadmaps, status reports, audits, sign-offs, deliverables, operator dossiers, decision memos, market research, changelogs and anything with a date in its name are company knowledge. Write them to `alvarovaqueroserantes/docs-vault` as dated records (under docs/08-knowledge/wtb or docs/05-audits there) and link to them. Never "archive" them into a history folder here. The records that left on 2026-09-13 are listed in the WTB records index.
3. **Code is the source of truth for behaviour.** Documentation describes what the code does. If they disagree, the docs are wrong. Update the docs before merging the code.
4. **No invented capabilities.** Anything that cannot be re-derived from a specific source file / commit / test is removed or marked `not confirmed`.
5. **Cite the source.** When stating a fact, link to the source file (preferably with a line range): `[src/workflow.py L60](../../src/workflow.py)`.
6. **Update the topic-specific deep dive first.** Editing only `capabilities.md` without updating the underlying topic doc is a documentation leak.

## 2. Directory architecture

`docs/` is organised by **audience and depth**, not by source-code module:

| Section | Purpose |
|---|---|
| `onboarding/` | First-time-reader path (quickstart + repository tour) |
| `architecture/` | High-level shape: overview, system diagram, module map, repository map, SaaS-transition layer |
| `technical/` | Topic-specific deep dives — one file per subsystem |
| `agents/` | Agentic stack: overview + learning loop |
| `api/` | API reference + MCP tools |
| `workflows/` | Operator workflows |
| `operations/` | Runbooks, environment variables, observability, testing, provider strategy |
| `improvements/baselines/` | The Phase-0 characterization baseline read by `tests/test_sitescout_characterization.py` (a test fixture, not a doc) |
| `contributing/` | This section — AI-assistant instructions, standards, branching model |

The executive, reports, deliverables, intelligence and improvement-plan sections moved to docs-vault on 2026-09-13.

## 3. File naming

- **kebab-case** for new files: `spatial-intelligence-workflow.md`, `country-packs.md`.
- Don't introduce new UPPER_SNAKE_CASE filenames.
- **README.md** is reserved for section indices; don't put narrative content in a `README.md` outside the docs `README.md` and section indices.

## 4. Page structure

Every doc starts with:

```markdown
# Title

**Last Updated:** YYYY-MM-DD
**Audience:** (optional — who this doc is for)
**Source files:** (optional — primary code files this doc describes)

(one-paragraph TL;DR)

## (sections)

## See Also
- (cross-links to related docs)
```

For long docs (>200 lines), include a top-of-page mini table of contents.

## 5. Cross-links

- Always use **relative paths** inside this repository: `../technical/spatial-intelligence-workflow.md`, not `/docs/technical/...`.
- Always link to **source files** when citing them: `[src/workflow.py](../../src/workflow.py)` or `[L60](../../src/workflow.py#L60)`.
- Link to a record in docs-vault with its full GitHub URL; never copy the record back into `docs/`.
- Always link forward AND back: if doc A references doc B, doc B's "See Also" section should reference doc A.
- Don't link to `https://` external pages without a brief inline annotation of what they are.

## 6. When to add a new doc vs update an existing one

| Situation | Action |
|---|---|
| New subsystem in `src/` | New file under `technical/` |
| New API surface | Update `api/api-reference.md` |
| New feature inside an existing subsystem | Update the existing deep dive + add a row to `technical/capabilities.md`'s feature-parity matrix |
| New country approved | No new doc; the new `config/country_packs/<ISO2>.yaml` IS the documentation |
| Plan, roadmap, status report, audit, sign-off, deliverable, operator dossier, decision | A dated record in docs-vault — not a file here |

## 7. Change history

This repository keeps no documentation changelog: git history is the record for the technical docs. The changelog kept here until 2026-06-19 is a dated record in docs-vault.

## 8. Tables, code blocks, headings

- Compact-pipe tables (the project convention — `| Col | Col |`, no spaces). Markdown linters may flag with MD060; ignore.
- Code blocks always carry a language tag (`bash`, `python`, `yaml`, `text`, `mermaid`, …). MD040 warnings on language-less blocks should be fixed when convenient.
- Heading hierarchy is sequential — never skip levels (no `##` followed by `####`).

## 9. Emojis + bullets

- Avoid emojis in body text.
- Bullet lists use `-` consistently. Never mix `-`, `*`, and `+`.

## 10. What NOT to put in `docs/`

- Company knowledge (rule 2) — it belongs in docs-vault.
- Generated artefacts (run logs, model weights, KG snapshots) — those live under `data/` or `cache/`.
- Per-run financial outputs — those live under `data/scenarios/<slug>/runs/<ref>/`.
- Skill / agent / harness definition files for AI tooling — those live under `.claude/` and `.github/`.
- Operator inputs (client documents, regional dossiers) — those live under `data/00_client_inputs/`.

## 11. Verification — the doc-reference gate

Before merging a doc change, run the gate (or `make docs-check`); it must report `0 finding(s)`. CI runs it as a blocking step of the backend job in `.github/workflows/ci.yml`.

```bash
python scripts/check_doc_references.py          # exit 1 on any finding
python scripts/check_doc_references.py --list   # also print the docs in scope
```

It reads every tracked `docs/**/*.md` plus `frontend/README.md` and checks that:

1. every path quoted in backticks (`src/workflow.py`, `config/`, `tests/workflow/test_approval_gate.py::test_refuses_on_cognitive_failure`) is tracked in git;
2. every environment variable with this repository's prefix that a doc names is read somewhere in the code (`src/`, `scripts/`, `frontend/`, `config/`, `ops/`, `migrations/`, compose files, Dockerfiles, `Makefile`, `pyproject.toml`) — tests alone do not count;
3. every relative Markdown link resolves to a tracked file or directory.

It skips fenced code blocks, runtime artefacts that never live in git (`data/`, `cache/`, `logs/`, `reports/`, run-stage folders such as `03_processed/`, bare artefact names such as `run_manifest.json`), URL routes, and placeholders (`<run_dir>/logs/workflow.jsonl`). So: write a run output as a run-stage path or a `<placeholder>` path, quote a path in another repository as plain text or a URL, and never name a variable the code does not read.

Tracked Markdown outside `docs/` is limited to the root `README.md` and CLAUDE.md, `frontend/README.md`, and the `.claude/` agent, rule and skill definitions:

```bash
git ls-files '*.md' ':!docs'
```

## See Also

- [AI-Assistant Instructions](ai-assistant-instructions.md)
- [Master Documentation Index](../README.md)
- [Onboarding](../onboarding/README.md)
- CODE_REPO_DOCS_POLICY (docs-vault)
