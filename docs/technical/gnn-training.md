# GNN Training Pipeline (GATv2 / Temporal / Heterogeneous)

**Last Updated:** 2026-05-21
**Roadmap:** Steps 13–15 / Roadmap 2.1, 2.2, 2.3.
**Source files:** [src/neural_graphs/](../../src/neural_graphs/), [scripts/train_gatv2.py](../../scripts/train_gatv2.py), [scripts/finetune_gatv2.py](../../scripts/finetune_gatv2.py), [ops/cron/finetune_gatv2.cron](../../ops/cron/finetune_gatv2.cron).

## Architecture

The neural-graph subsystem has three pluggable layers:

1. **Base encoder** — `SpatialFinancialEncoder` ([gat_encoder.py](../../src/neural_graphs/gat_encoder.py)). GATv2 attention over the road graph; outputs per-node financial scores + attention weights for explainability.
2. **Temporal encoder** — Roadmap 2.3 (Step 14). 12-dim monthly_index node features (seasonal feedstock availability) concatenated to the GAT input via `TemporalEncoder`. Opt-in: `WTB_GNN_TEMPORAL=1`. Pure additive — when disabled, the encoder behaves identically to base GATv2.
3. **Heterogeneous backbone** — Roadmap 2.2 (Step 15). 4 node types × 4 edge relations, RGCN (relational GCN) backbone behind the same scoring contract. Opt-in: `WTB_GNN_HETERO=1`. Same return signature as GATv2 so downstream stages do not need to branch.

All three respect `WTB_ACCELERATION_MODE=auto` for CUDA → MPS → CPU device selection.

## Verdict-Driven Label Generation (Step 13)

Every signed tribunal memo emits a row to the NDJSON label store:

```text
cache/training/node_labels.ndjson
```

Each line is a JSON object:

```json
{
  "ts": "2026-05-04T09:19:13Z",
  "run_ref": "20260504T091913Z",
  "verdict": "PROCEED",
  "candidates": [
    {"entity_id": "uuid5(...)", "score": 0.81, "marketability_band": "low_carbon", "field_outcome": null}
  ],
  "field_feedback": [
    {"entity_id": "uuid5(...)", "outcome": "confirmed_supplier", "reward": 1.0}
  ]
}
```

The synthesiser is **idempotent** — re-running on the same memo overwrites the same line, never duplicates. Operator-curated `field_feedback` rows arrive separately via `POST /api/v1/field-feedback` and are merged into the same label store.

## Cron-gated Refit

The weekly cron at `ops/cron/finetune_gatv2.cron` invokes `scripts/finetune_gatv2.py`:

```cron
30 2 * * 0 cd $PROJECT_ROOT && .venv/bin/python -m scripts.finetune_gatv2 --min-label-count $MIN_LABELS >> data/.finetune_gatv2.log 2>&1
```

Defaults: Sunday 02:30 local, `MIN_LABELS=50`.

The script:

1. Counts NDJSON labels.
2. If below threshold → logs notice, exits 0 (cron never fails on quiet weeks).
3. If above threshold → kicks off training; promotes the new version into the model registry as `LATEST` unless `--no-promote`.

Lazy `torch` import keeps the dry-run path fast. Idempotency: repeat invocations on the same week do not double-train.

## Manual Training (`scripts/train_gatv2.py`)

Subcommands:

| Subcommand | Purpose |
|---|---|
| `synthetic` | Contrastive pretraining without field feedback. Defaults: `--epochs 6 --learning-rate 1e-3`. |
| `field_feedback` | Supervised training on field-verified labels. Defaults: `--epochs 10 --learning-rate 5e-4 --contrastive-warmup 2`. Warm-starts from the previous version when available. |
| `list` | Show registered versions; the latest is marked `← LATEST`. |
| `prune` | Delete old versions, keep the N most recent + the LATEST pointer (`--keep 5`). |

All training modes emit a JSON manifest (model version, weights path, metrics, timestamp). The registry lives in `data/models/gatv2/` and is consulted by the pipeline orchestrator when `WTB_GATV2_LOAD_LATEST=1`.

## Model Loading at Pipeline Time

Sub-Phase 1.3 (Neural Graph Attention) consults the model registry:

- `WTB_GATV2_LOAD_LATEST=1` — load the version marked as `LATEST` in the manifest.
- Default — use the encoder's built-in weights bundle (deterministic for tests).

Heterogeneous and temporal modes work **with** versioned weights: when their respective flags are enabled, the loader expects the weights bundle to carry the appropriate parameter tensors and skips the feature if not.

## Training Data Provenance

Three sources feed the label store:

1. **Tribunal verdicts** — every PROCEED / CONDITIONAL / HALT memo emits labels for the candidates it scored.
2. **Field feedback** — operator-curated outcomes (`POST /api/v1/field-feedback`): `confirmed_supplier`, `volume_match`, `quality_issue`, etc.
3. **Replay baselines** — Phase-0 captured baselines exist at docs/improvements/baselines/; the replay harness can re-generate canonical labels from a pinned run.

## Configuration

| Variable | Default | Effect |
|---|---|---|
| `WTB_GNN_TEMPORAL` | `0` | Enable temporal encoder (12-dim monthly_index) |
| `WTB_GNN_HETERO` | `0` | Swap GATv2 backbone for RGCN heterogeneous GNN |
| `WTB_GATV2_LOAD_LATEST` | `0` | Load latest fine-tuned weights from the registry |
| `WTB_ACCELERATION_MODE` | `auto` | Master device-selection knob (CUDA → MPS → CPU) |

## Tests

- [tests/test_gatv2_training.py](../../tests/test_gatv2_training.py) — synthetic + field-feedback training paths.
- [tests/test_gatv2_model_registry.py](../../tests/test_gatv2_model_registry.py) — version management, warm-start.
- [tests/test_heterogeneous_gnn.py](../../tests/test_heterogeneous_gnn.py) — RGCN contract.
- [tests/test_spatiotemporal_gnn.py](../../tests/test_spatiotemporal_gnn.py) — temporal encoder feature attach.

## See Also

- [Pipeline Stages — Sub-Phase 1.3 GATv2](pipeline-stages.md#13-graph-attention-gatv2)
- [Spatial Algorithms](spatial-algorithms.md)
- Phase 13 Schema Version Enforcement Sign-Off
- Phase 14 Schema 3.0.0 Sign-Off
- [Learning Loop (RLAIF)](../agents/learning-loop.md)
- Research Roadmap — Items 2.1, 2.2, 2.3
