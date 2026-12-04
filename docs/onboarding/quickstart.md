# Quickstart

**Last Updated:** 2026-05-31
**Target:** end-to-end working environment + one successful anchored workflow run, in ≤ 15 minutes.

This guide assumes a Unix-like shell (macOS / Linux / WSL). Windows-native commands live in [windows-machine-prep.md](../operations/windows-machine-prep.md).

## 1. Prerequisites

| Tool | Minimum | Notes |
|---|---|---|
| Python | 3.13 | The `.venv` baseline. 3.12 works for `Dockerfile`. |
| Node.js | 20 LTS | `frontend/` toolchain. |
| Git | any modern | For history-aware Docs / Workflow scripts. |
| Postgres (optional) | 15 + `pgvector` | Only needed for multi-tenant cross-run KG / pgvector RAG. Default deployment is file-based. |

A reasonably-current Anthropic API key is required for any LLM-touching workflow. The CLI fails-closed on missing `CLAUDE_API_KEY` unless `WTB_LLM_FALLBACK_ENABLED=1` is set and `OPENAI_API_KEY` is present.

## 2. Clone + install

```bash
git clone <repo-url> waste-to-biomethane-planner
cd waste-to-biomethane-planner

# Backend
python -m venv .venv
.venv/bin/python -m pip install --upgrade pip setuptools wheel
.venv/bin/python -m pip install -r requirements.txt

# Frontend
cd frontend
npm install
cd ..

# Environment
cp .env.example .env
# Edit .env: at minimum, set CLAUDE_API_KEY="sk-ant-..."
```

## 3. Run one anchored workflow

The canonical entry point is the unified `SpatialIntelligenceWorkflow` ([deep dive](../technical/spatial-intelligence-workflow.md)). The simplest invocation runs against the bundled Country A (MY) country pack and the Region A anchor:

```bash
.venv/bin/python -m src.pipeline_orchestrator \
    --anchor-site 10.02976,20.85758 \
    --anchor-label "Example Operator Example Site" \
    --city example_operator_example_example_site \
    --anchor-radius-km 100 \
    --approval-mode auto_approve_all \
    --dry-run                           # exits after Phase 0 + Approval Gate
```

Drop `--dry-run` to also run Phase 1 (the spatial pipeline) — that takes ~10 min and consumes API budget.

## 4. Inspect the artefacts

Output lands under:

```
data/scenarios/example_operator_example_example_site/runs/<TIMESTAMP>Z/
├── 01_raw/      02_interim/      03_processed/
├── 04_agentic/                   ← maps + approved candidate registries
├── 05_deliberation/              ← Phase 2 (only if --enable-tribunal)
├── 05_knowledge_graph/
├── logs/        workflow.jsonl   ← structured telemetry
└── manifests/   workflow_summary.json
```

## 5. Run the frontend

```bash
# Start FastAPI (terminal 1)
.venv/bin/python -m uvicorn src.api.app:app --reload --port 8000

# Start Next.js (terminal 2)
cd frontend
npm run dev -- --port 3077

# Browser
open http://localhost:3077
```

The dev port is **3077** (not 3000) — Playwright + `.env.example` standardise on this. Override with `--port` if you must.

## 6. Run the tests

```bash
# Backend (138+ test modules)
.venv/bin/python -m pytest

# Frontend
cd frontend && npm test && npm run test:e2e
```

See [docs/operations/testing.md](../operations/testing.md) for the full coverage map.

## 7. Where to go next

- **Read** [Repository Tour](repository-tour.md) for the one-screen-per-subsystem walkthrough.
- **Read** [Architecture Overview](../architecture/overview.md) for the high-level shape.
- **Read** [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md) for the canonical orchestrator.
- **Try** running with `--enable-tribunal` and `--objective-mode heat_first` to see the full Phase 0 → Phase 2 chain.
- **Browse** Deliverable 4 for the four-site Region A study that shipped 2026-05-22.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `CountryPackUnapprovedError` on a non-MY anchor | No country pack approved for that ISO-2 | Run the Country Bootstrap Agent: `python scripts/approve_country_pack.py <ISO2>` |
| `RuntimeError: claude provider failed` | Missing / wrong `CLAUDE_API_KEY` | Set it in `.env`. Or set `WTB_LLM_FALLBACK_ENABLED=1` + `OPENAI_API_KEY` for OpenAI fallback. |
| Overpass timeouts on first run | Public Overpass throttling | The pipeline falls back through several mirrors automatically; if all fail, retry in 5–10 min. |
| Frontend BFF can't reach FastAPI | FastAPI not running | Start it (`uvicorn src.api.app:app --reload --port 8000`) or set `FASTAPI_BASE_URL=http://127.0.0.1:8000` in `.env` |
| Tests fail with module-import errors | `PYTHONPATH` not set | Use the wrapper: `.venv/bin/python -m pytest` (don't call pytest directly). |

For deeper issues see Known Limitations.

## See Also

- [Repository Tour](repository-tour.md) — what each top-level directory contains.
- [Runbook](../operations/runbook.md) — operator command reference (richer than this quickstart).
- Setup and Installation — exhaustive install + provisioning guide.
- [Environment Variables](../operations/environment-variables.md) — every knob explained.
