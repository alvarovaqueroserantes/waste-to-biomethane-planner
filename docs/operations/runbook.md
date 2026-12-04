# Runbook

**Last Updated:** 2026-05-25

This is the short operator reference. For architecture and contracts, start with [README.md](../README.md). For the orchestrator semantics, [SpatialIntelligenceWorkflow](../technical/spatial-intelligence-workflow.md). For the four-site Region A study packaging, Deliverable 4.

## Run Backend Pipeline

The unified `SpatialIntelligenceWorkflow` is the canonical entry point. Both the CLI (`python -m src.pipeline_orchestrator`) and the API (`POST /api/v1/workflows`, legacy `POST /api/v1/pipeline`) build a `WorkflowSpec` and execute it.

### Anchored single-site run (Linux / macOS shell)

```bash
.venv/bin/python -m src.pipeline_orchestrator \
    --anchor-site 10.02976,20.85758 \
    --anchor-label "Example Operator Example Site" \
    --city example_operator_example_example_site \
    --anchor-radius-km 100 \
    --approval-mode auto_approve_all
```

### Macro / regional run (Windows PowerShell)

```powershell
pwsh -File .\scripts\run-pipeline.ps1 --city "Region A-Country C Macro Region" --storage-mode versioned --cache-policy reuse
```

### Workflow flags

```text
# Anchor + scope
--anchor-site lat,lon          Required for anchored mode
--anchor-label "..."           Human-readable label
--anchor-radius-km <km>        Phase 0 sweep + Phase 1 search radius (default 50)
--anchor-poi-id <id>           Pre-resolved anchor POI id

# Phase 0 (Discovery)
--skip-discovery               Skip Phase 0 entirely (tests only)
--use-approved-registry <path> Resume mode — reuse a previously-approved registry

# Approval Gate (always runs)
--approval-mode {auto_approve_all,manifest,interactive_cli,api_callback}
--approval-manifest <path>     Required when --approval-mode=manifest
--approval-callback-timeout <s> api_callback mode wait window (default 1800)
--minimum-approved <n>         Minimum approved to proceed (default 1)

# Phase 1 (legacy flags, preserved)
--cache-policy reuse|refresh|off
--distance-backend mssp_sparse|dense_legacy
--topology-mode landmark_witness|dense_legacy
--thread-profile auto|8|10|12|16
--preflight-policy warn|strict|off
--network-type <osmnx network type>
--metric-crs-override <EPSG code>
--run-id <explicit run ref>
--benchmark-output <path to JSON>
--skip-monte-carlo

# Phase 2 (opt-in Tribunal)
--enable-tribunal
--tribunal-specialists r,e,c,co
--tribunal-ensemble-runs <n>

# Lifecycle
--dry-run                      Exit after Approval Gate (cost-estimation)
--storage-mode versioned|overwrite
```

## Run Agentic Workflow

```powershell
pwsh -File .\scripts\run-agentic-workflow.ps1 "Evaluate the current Region A-Country C run." -City "Region A-Country C Macro Region"
```

Attach to an existing run:

```powershell
pwsh -File .\scripts\run-agentic-workflow.ps1 "Summarize this run." -City "Region A-Country C Macro Region" -RunRef "20260420T171514Z"
```

Allow web enrichment when working outside local corpus coverage:

```powershell
pwsh -File .\scripts\run-agentic-workflow.ps1 "Evaluate the Country F scenario." -AllowWebEnrichment
```

## Run Tests

```powershell
pwsh -File .\scripts\run-tests.ps1
```

## Run Frontend

```bash
cd frontend
npm install
npm run dev -- --port 3077
```

Open:

```text
http://localhost:3077
```

The dev port is **3077** (Playwright config + `.env.example`). Override via `--port` or `PORT` env.

## Run FastAPI Service

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.app:app --reload --port 8000
```

## Machine Prep

```powershell
pwsh -File .\ops\windows\audit-machine.ps1
pwsh -File .\ops\windows\prepare-machine.ps1
```

Some machine-prep operations can require elevation or reboot.

## View Run Logs Through The UI API

Examples:

```text
GET /api/logs?type=pipeline&lines=80
GET /api/logs?type=tribunal&lines=80
GET /api/logs?type=sitescout&lines=80
```

## Poppler For RAG

```powershell
pwsh -File .\ops\windows\install-poppler.ps1 -Mode winget
pwsh -File .\ops\windows\install-poppler.ps1 -Mode check
```

Configure:

```text
WTB_POPPLER_PATH=C:\Program Files\poppler\Library\bin
```

## Clean Or Reset

Clean temporary workspace artifacts:

```powershell
pwsh -File .\scripts\clean-workspace.ps1
```

Reset demo scenario outputs:

```powershell
pwsh -File .\scripts\reset-run-state.ps1
```

## Deliverable Runner (Multi-Anchor Batches)

For packaged multi-site studies (e.g. Deliverable 4) the codified envelope lives in two scripts. They load `.env` first and then export the production envelope on top (sweet-spot: 200 candidates, 25/50/75/100 km tiers, polyglot en+ms+zh, OpenAI nano fallback, Monte-Carlo 1000 simulations).

### Run a single anchored job with the deliverable envelope

```bash
./scripts/deliverable4_runner.sh \
    <ANCHOR_LAT> <ANCHOR_LON> \
    <city_slug> \
    "<Anchor Label>" \
    <log_filename.log>

# Example:
./scripts/deliverable4_runner.sh \
    10.02976 20.85758 \
    example_operator_example_example_site \
    "Example Operator Example Site" \
    run1_example_operator_example_example_site.log
```

Output:

- Pipeline logs tee'd to `logs/deliverable4/<log_filename.log>`.
- Run artefacts at `data/scenarios/<slug>/runs/<run_ref>/`.

### Resume Phase 1 from an existing approved registry

When Phase 1 dies mid-flight (Overpass overload, OOM, etc.), don't re-pay Phase 0:

```bash
./scripts/deliverable4_resume.sh \
    <ANCHOR_LAT> <ANCHOR_LON> \
    <city_slug> \
    "<Anchor Label>" \
    <log_filename_resume.log> \
    <path_to_approved_candidate_registry.json>

# Example:
./scripts/deliverable4_resume.sh \
    10.02976 20.85758 \
    example_operator_example_example_site \
    "Example Operator Example Site" \
    run1_example_operator_example_example_site_resume.log \
    data/scenarios/example_operator_example_example_site/runs/<old_ref>/04_agentic/approved_candidate_registry.json
```

### Assemble deliverable reports + CSVs

After all four runs complete:

```bash
.venv/bin/python scripts/build_deliverable4_reports.py
.venv/bin/python scripts/build_deliverable4_candidate_csvs.py
```

Both scripts are pure-Python, no LLM, no external API. They auto-detect the most recent completed run per scenario and emit:

- `reports/deliverable/R1-R5.md` — five technical sub-reports.
- `reports/deliverable/csv/<slug>_candidates.csv` — one row per approved candidate (~125 columns each).
- `reports/deliverable/csv/_column_legend.md` — column dictionary.

The final stakeholder narrative (`reports/deliverable/FINAL_REPORT.md` + `.docx`) is hand-authored on top of those artefacts.

## Country-Pack Approval (S1 / S4)

When a workflow against a new-country anchor raises `CountryPackUnapprovedError`, the bootstrap agent has already drafted `config/country_packs/_drafts/<ISO2>.yaml`. To approve it:

```bash
# Bootstrap (re-draft) + approve in one go
python scripts/approve_country_pack.py BR

# List pending drafts
python scripts/approve_country_pack.py --list

# Approve without re-drafting (operator already reviewed the existing draft)
python scripts/approve_country_pack.py BR --no-bootstrap

# Show the YAML diff without prompting
python scripts/approve_country_pack.py BR --dry-run
```

CI guard against re-introducing hardcoded country values into source:

```bash
python scripts/ci_check_no_my_hardcodes.py
```

See [Country Packs](../technical/country-packs.md) and Country Bootstrap Agent.

## Active-Learning Queue (S4)

```bash
# List pending review items
python -m src.agentic_layer.services.active_learning_queue list

# Review one item (interactive prompt)
python -m src.agentic_layer.services.active_learning_queue review <id>
```

Reviews propagate through [Reflexion Writeback](../technical/reflexion-writeback.md) to `_overrides/<ISO2>.yaml` + `entity_capacity_kg` + `lessons_learned.jsonl`.

## Verdict-Driven GATv2 Fine-Tuning

Weekly cron entry point — see [GNN Training Pipeline](../technical/gnn-training.md):

```bash
.venv/bin/python -m scripts.finetune_gatv2 --min-label-count 50
```

Manual training control:

```bash
python scripts/train_gatv2.py synthetic        # contrastive pretraining
python scripts/train_gatv2.py field_feedback   # supervised on field labels
python scripts/train_gatv2.py list             # show versions; LATEST marked
python scripts/train_gatv2.py prune --keep 5   # drop old versions
```

## Replay & Knowledge Graph

```bash
# Replay harness — pinned characterization
python scripts/replay-sitescout.py
python scripts/replay-sitescout.py --capture-baseline

# KG visualisation (interactive HTML + SVG)
python scripts/kg_visualize.py \
    --country MY --feedstock pome --min-degree 2

# Repair existing KG rows from on-disk run registries (rich fields + reverse-geocode)
python scripts/backfill_kg_enrichment.py            # dry-run, report only
python scripts/backfill_kg_enrichment.py --apply

# Complete + clean a cockpit run's candidates (country fix + Place Details + geo-enrich,
# then prune low-relevance noise). Dry-run by default; --apply writes.
python scripts/complete_and_clean_kg.py --run-prefix 20260614T16        # dry-run
python scripts/complete_and_clean_kg.py --run-prefix 20260614T16 --apply

# Re-qualify "thin" KG candidates WITHOUT re-discovery — reruns only the qualification
# stage (Brave evidence + Place Details + specialist tonnage + geo-enrich + country fix),
# routing the LLM through DeepSeek (WTB_SITESCOUT_LLM_PROVIDER=deepseek). Idempotent
# (targets rows missing waste_relevance_score); dry-run by default.
python scripts/requalify_kg_candidates.py --limit 5     # dry-run sample
python scripts/requalify_kg_candidates.py --apply       # full background run
```

## Output Location

```text
data/scenarios/<city_slug>/runs/<run_ref>/
  ├── 01_raw/
  ├── 02_interim/
  ├── 03_processed/
  ├── 04_agentic/           ← maps_candidate_registry + approved_candidate_registry
  ├── 05_deliberation/      ← Phase 2 tribunal output (when --enable-tribunal)
  ├── 05_knowledge_graph/   ← run-scoped KG snapshots
  ├── logs/                 ← pipeline.log + workflow.jsonl (structured)
  └── manifests/            ← run_manifest, run_status, artifact_manifest, workflow_summary
```

Deliverable-level execution logs:

```text
logs/<deliverable_slug>/<run_name>.log
```

Deliverable reports + CSVs:

```text
reports/deliverable/
  ├── FINAL_REPORT.md (+ .docx)
  ├── R1_*.md … R5_*.md
  └── csv/<slug>_candidates.csv + _column_legend.md
```
