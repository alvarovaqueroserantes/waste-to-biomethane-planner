# Branching Model

**Last Updated:** 2026-09-13
**Audience:** every engineer and AI assistant committing to this repository.
**Source files:** `.github/workflows/ci.yml`, CLAUDE.md.
**Decision:** ADR-0009 in `alvarovaqueroserantes/docs-vault` (docs/09-decisions) — the same rule applies to every Platform repository.

> **TL;DR** — Exactly two long-lived branches: `main` (production, the default branch) and `dev` (integration). Work on a short-lived `feature/*` or `fix/*` branch, open a pull request **into `dev`**, merge with a merge commit. Promote by **fast-forwarding `main` to `dev`** — never open a pull request *from* `dev`.

---

## The tree

```text
main                  ← production; the default branch. Moves only by fast-forward to dev.
 └─ dev               ← integration. Every pull request targets dev.
      ├─ feature/<slug>   ← one unit of new work; deleted when merged
      └─ fix/<slug>       ← one fix, production fixes included; deleted when merged
```

`main` and `dev` are **long-lived**. Everything else is **short-lived** (ADR-0009 also allows `docs/*` and `chore/*`) and is deleted on merge — "Automatically delete head branches" is on.

## Branch roles

| Branch | Branches from | Reaches its target by | Lifetime |
|---|---|---|---|
| `main` | — | fast-forward to `dev` (promotion) | permanent |
| `dev` | `main` | — (never the head of a pull request) | permanent |
| `feature/<slug>` / `fix/<slug>` | `dev` | pull request into `dev`, merge commit | hours–days; deleted on merge |

## How to work

**Start a change:**

```bash
git switch dev && git pull
git switch -c feature/<slug>          # or fix/<slug>
# ...work, commit...
git push -u origin feature/<slug>
gh pr create --base dev
```

**Merge it** once the blocking CI steps are green:

```bash
gh pr merge --merge                   # merge commit — no squash or rebase merges
```

**Promote `dev` to `main`** — only when `main` is an ancestor of `dev`:

```bash
git fetch origin && git merge-base --is-ancestor origin/main origin/dev && git push origin origin/dev:refs/heads/main
```

- **Never open a pull request from `dev`:** auto-delete would remove `dev` when it merges.
- **A production fix goes through `dev` like everything else:** `fix/<slug>` → `dev` → promotion.
- `git log origin/main..origin/dev` is the promotion queue.
- Promotion to `main` is a human checkpoint: propose it, a person runs it.

## Rules

- `main` and `dev` are never force-pushed, and history is never rewritten.
- Merge commits only, so commit ids — and the secret-scan fingerprints that name them — stay stable.
- There is no branch protection (GitHub Free on private repositories): a red blocking CI step stops a merge by convention.
- The older `archive/*` tags stay as frozen snapshots; the branches deleted on 2026-09-13 were bundled before deletion (ADR-0009).

## What belongs where (production cut line)

- **`main`** — stable code with all experimental feature flags **OFF by default** (`config/feature_flags.yaml`). Cleanly flag-gated code (GNN hetero/temporal, visual verifier, NLLB, pgvector/Postgres) is allowed because it is inert by default; it ships dark. No secrets, no run artifacts, no `_archive/`.
- **`dev`** — equal to `main` right after a promotion, then ahead of it as pull requests merge. Experimental flags may be toggled here for testing.
- **Never in any branch:** real `.env` / `.env.*` files, `logs/`, `cache/`, `data/` (run outputs included), `_archive/`, `node_modules/`, `graphify-out/`. These are `.gitignore`d.

## Commit conventions

Conventional Commits: `feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`, `perf:`, `ci:`, optionally scoped (`fix(sitescout): ...`). Keep each commit reviewable in a single sitting.

## Pull-request checks

`.github/workflows/ci.yml` runs on every pull request and on pushes to `main` and `dev`. Blocking: the gitleaks secret scan; Ruff syntax / undefined-name errors; the doc-reference gate (`scripts/check_doc_references.py`); the verified test suites (the `make test-core` set); the SiteScout characterization suite three times. The full test suite, full Ruff, mypy, bandit, pip-audit and the frontend checks are advisory.

## See Also

- CLAUDE.md — top-level working rules.
- [docs/contributing/ai-assistant-instructions.md](ai-assistant-instructions.md) — authoritative contributor codex.
- [Contributing index](README.md)
