# Testing

**Last Updated:** 2026-05-25

## Statistics (2026-05-26)

- **~160 test modules** under `tests/` (up from 138 on 2026-05-25; up from 98 on 2026-05-21).
- **`tests/workflow/` subpackage** with `conftest.py`, `test_approval_gate.py`, `test_circuit_breaker.py`, `test_phase0_discovery.py`, `test_poi_registry_strict_mode.py`, `test_workflow_composition.py` — the workflow-umbrella coverage that landed alongside `src/workflow.py`.
- **`tests/fixtures/`** — recorded cassettes for OSRM, Sentinel-2, VLM, used by the deterministic CI path.
- **Phase-0 CI gate** — the backend job of `.github/workflows/ci.yml` runs `test_sitescout_characterization.py` three times under `PYTHONHASHSEED=0`.

### S1-S4 / H2.A / H3.A test coverage (2026-05-26 additions)

| Module being tested | Test file |
|---|---|
| `country_pack.load_country_pack()` (S1) | `tests/test_country_pack_loader.py` |
| MY pack byte-for-byte parity (S1) | `tests/test_country_pack_parity_my.py` |
| Country bootstrap ReAct agent (S4) | `tests/test_country_pack_discovery_agent.py` |
| `scripts/approve_country_pack.py` (S4) | `tests/test_approve_country_pack_cli.py` |
| `isic_resolver` (S1) | `tests/test_isic_resolver.py` |
| `universal_entity_resolver` (S2) | `tests/test_universal_entity_resolver.py` |
| Universal-ID enrichers (S2) | `tests/test_universal_id_enrichers.py` |
| `entity_capacity_kg` × universal IDs (S2) | `tests/test_entity_capacity_kg_universal_ids.py` |
| `schema_migrations` (S2) | `tests/test_kg_schema_migrations.py` |
| `nllb_translator` (S3) | `tests/test_nllb_translator.py` |
| `xlm_roberta_ner` (S3) | `tests/test_xlm_roberta_ner.py` |
| `text_normalizer` (S3) | `tests/test_text_normalizer.py` |
| `multilingual_unit_extractor` (S3) | `tests/test_multilingual_unit_extractor.py` |
| `bayesian_capacity_model` (S4) | `tests/test_bayesian_capacity_model.py` |
| `active_learning_queue` (S4) | `tests/test_active_learning_queue.py` |
| `reflexion_writeback` (S4) | `tests/test_reflexion_writeback.py` |
| `registry_fanout` (H2.A) | `tests/test_registry_fanout.py` + `_pack_driven` + `_qnumber_agreement` |
| Discovery tools (S4) | `tests/test_discovery_tools.py` |
| `sentinel2_size_enricher` (H3.A) | `tests/test_sentinel2_size_enricher.py` |
| Per-category specialists (four of the six have a test) | `tests/test_{pome,poultry,food_waste,agro_industrial}_specialist.py` |

## Coverage Map (selected)

| Area | Tests |
|---|---|
| **Unified workflow** | `tests/workflow/test_workflow_composition.py`, `test_phase0_discovery.py`, `test_approval_gate.py`, `test_approval_gate_quotas.py`, `test_circuit_breaker.py`, `test_poi_registry_strict_mode.py` |
| **Deployment manifest** | `tests/test_deployment_manifest.py` |
| **Business-case overlays** | `tests/test_financing.py`, `test_capex_resolver.py`, `test_assumptions_parity.py`, `test_excel_ground_truth_stub.py` |
| **SiteScout phases (16)** | `tests/test_sitescout_phase{1..16}_wiring.py` + `test_sitescout_characterization.py` |
| **Tribunal stack** | `test_tribunal_consensus.py`, `test_tribunal_critic.py`, `test_tribunal_label_generator.py`, `test_constitutional_critic.py`, `test_debate_agents.py`, `test_agro_industrial_specialist.py` |
| **Knowledge Graph** | `test_kg_store.py`, `test_kg_cross_run.py`, `test_entity_resolver.py`, `test_entity_capacity_kg.py`, `test_phase_17_13_kg_enrichment.py`, `test_rlaif_to_kg.py` |
| **Spatial / GNN** | `test_h3_indexer.py`, `test_elevation_costing.py`, `test_seasonality_estimator.py`, `test_heterogeneous_gnn.py`, `test_spatiotemporal_gnn.py`, `test_gatv2_training.py`, `test_gatv2_model_registry.py` |
| **API surface** | `test_api_app.py`, `test_portfolio_api.py`, `test_auth_rbac.py`, `test_anchor_pinning_robust.py` |
| **Facility verifier** | `test_facility_verifier.py`, `test_facility_verifier_step9.py`, `test_sar_verifier.py`, `test_sentinel_fetcher.py`, `test_vlm_detector.py` |
| **Persistence + prompt caching** | `test_pgvector_adapter.py`, `test_memory_postgres.py`, `test_prompt_caching_coverage.py` |
| **Run-quality regression suites** | `test_run_*_regressions.py` series (multiple); also `test_phase_17_{10,11,12,13}_*.py` |

## Current Test Runner

The repository currently uses `pytest` for source-controlled tests.

Primary commands:

```powershell
pwsh -File .\scripts\run-tests.ps1
```

or:

```powershell
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe -m pytest
```

`scripts/run-tests.ps1` creates temp and state directories under `cache/` and passes a unique `--basetemp`.

Frontend validation is script-based from `frontend/package.json`:

```powershell
cd frontend
npm run lint
npm run build
```

Last verified frontend refactor state:

- `npm run lint`: passing
- `npm run build`: passing

## Current Test Files

A selection of the source-controlled test files under `tests/`:

- `test_acceleration_runtime.py`
- `test_agentic_workflow.py`
- `test_sitescout_characterization.py` *(Phase 0)*
- `test_debate_agents.py`
- `test_graph_extractor_runtime.py`
- `test_machine_prep.py`
- `test_persistence_analyzer.py`
- `test_pipeline_orchestrator_cli.py`
- `test_runtime_optimization.py`
- `test_scenario_runtime.py`
- `test_sparse_distance_backend.py`
- `test_spatial_metrics.py`

`conftest.py` is also present.

## Coverage Shape

Current tests verify mostly Python-side behavior:

- runtime and scenario context handling
- pipeline CLI parsing
- anchored CLI parsing and anchor-site snapping behavior
- graph extraction and runtime behavior
- sparse distance backend behavior
- spatial metrics
- machine-prep helpers
- acceleration and runtime optimization helpers
- debate agent behavior
- LangGraph workflow attach path and agentic artifact writing
- runtime transition contracts for `ArtifactStore`, `RunRepository`, Academy local job bus, worker execution, Halo DAG, Topaz router, Bounded-Agentic policy, Graphectory audit, and job API routes

The agentic workflow tests also verify that attachable completed runs can produce:

- `final_memo_path`
- `04_agentic/pipeline_execution.json`
- `04_agentic/audits/optimization_quality_review.json`

The sparse-distance and scenario-runtime tests are the main source-controlled checks for the anchored pipeline path, including fixed-hub behavior and merged SiteScout discovery metadata.

## Suggested Validation Commands

For the current anchored workflow surface, the most relevant targeted validation commands are:

```powershell
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe -m pytest -q tests\test_pipeline_orchestrator_cli.py tests\test_agentic_workflow.py tests\test_sparse_distance_backend.py tests\test_scenario_runtime.py
cd frontend
npm run lint
npm run build
```

For broader backend validation:

```powershell
pwsh -File .\scripts\run-tests.ps1
```

For the enterprise runtime transition slice:

```powershell
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe -m pytest -q tests\test_enterprise_runtime.py tests\test_api_app.py
```

## SiteScout Phase 0 Characterization Harness

Phase 0 of the SiteScout improvement program (see docs/improvements/sitescout-implementation-phases.md) lands a deterministic characterization suite that locks the four documented invariants of the *current* (pre-Phase-1) agent.

Files:

- `tests/test_sitescout_characterization.py` — 14 deterministic tests covering golden-file shape, Cognitive Circuit Breaker, provider fallback, fail-loud LLM policy.
- `scripts/replay-sitescout.py` — replay harness with `--capture-baseline` (read-only, no network) and `--replay [--mock]` (re-runs the agent against a fresh run dir; `--mock` forces `WTB_TESTING_MODE=1` for Overpass-only execution).
- docs/improvements/baselines/sitescout-baseline-20260504T091913Z.json — committed Phase-0 telemetry baseline (normalized SHA-256 of the registry, plus per-target / per-provider summaries).
- `.github/workflows/ci.yml` (backend job) — blocking step that runs the suite three times for stability on every pull request and on pushes to `main` / `dev`.

Pinned reference run: `data/scenarios/global_coordinate_anchor/runs/20260504T091913Z/`.

Targeted validation commands:

```powershell
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe -m pytest -v tests\test_sitescout_characterization.py
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe scripts\replay-sitescout.py --capture-baseline
$env:PYTHONPATH='.'; .\.venv\Scripts\python.exe scripts\replay-sitescout.py --replay --mock
```

Notes for engineers landing Phase 1+:

- Any registry-shape change must regenerate the baseline JSON AND add a row to the [registry schema changelog](../architecture/registry-schema-changelog.md) (§15, enforced by `scripts/check-schema-version-changelog.py`). The CI gate surfaces this as an advisory until G-24 (Phase 13) makes it strict.
- The fixtures in the characterization suite use `monkeypatch.setenv(KEY, "")` (not `delenv`) because `site_scout_agent.py:51` autoloads `.env` via `dotenv.load_dotenv()`. Setting an explicit empty string defeats the autoload because `load_dotenv()` defaults to `override=False`.
- `_is_cognitive_failure` is exercised through its keyword/type contract; do not weaken its keyword set without updating both the test and the documented Claude-first fail-closed policy.

## Gaps

Verified gaps:

- no source-controlled frontend unit tests were found in the analyzed tree
- no source-controlled frontend end-to-end tests were found
- no source-controlled API contract tests for the current Next.js BFF routes were found
- the frontend is currently validated by `npm run lint` and `npm run build`, not by Playwright or Cypress
- no Redis/Postgres/S3 integration tests are present yet
- no long-running real pipeline worker integration test is present yet

Repository-local `__pycache__` entries reference some older test names, but those are not treated as current source of truth because the corresponding `.py` files are absent.
