# RLAIF Learning Loop

**Last Updated:** 2026-05-26

> **2026-05-26 — research-roadmap item 4.3 (active-learning loop) closed.** The two services that close it are documented in [Reflexion Writeback & Active Learning Queue](../technical/reflexion-writeback.md). They are **separate streams** from the RLAIF loop below:
>
> - **RLAIF loop** (this document) — tribunal field-tasks → operator verification → reward signal → MARL retraining + GATv2 NDJSON labels. Long horizon, model-weights-affecting.
> - **Active Learning + Reflexion Writeback** (new) — H2.A disagreements + weak-Tier-1 + first-run candidates → operator review → corrections written to `_overrides/<ISO2>.yaml`, `entity_capacity_kg`, and `lessons_learned.jsonl`. Short horizon, run-state-affecting. Future runs read corrections back via the country-pack overlay cascade.
>
> Together they close the loop in both directions: model-weight updates from RLAIF, run-state updates from Reflexion.

The WTB platform implements a closed-loop reinforcement learning from AI feedback (RLAIF) cycle that connects field-verification outcomes back into the tribunal agents' training data.

## Architecture Overview

```
Tribunal generates field tasks
        │
        ▼
Analyst verifies tasks in the field
        │
        ▼
FieldOperationsChecklist → POST /api/v1/field-feedback
        │
        ▼
Reward signal computed + stored in SQLite
        │
        ▼
load_real_feedback_episodes() reads rejections
        │
        ▼
MARL training injects catastrophic episodes every 10 epochs
        │
        ▼
Agents improve calibration on real failure patterns
```

---

## 1. Task Generation

The Risk Agent generates `field_operations_tasks` when it votes HALT or CONDITIONAL and one or more uncertainty flags are active:

| Flag | Trigger |
| --- | --- |
| `ROI_SPREAD_EXCESSIVE` | P90 − P10 ROI spread > 20 pp |
| `CAPEX_UNCERTAINTY_HIGH` | Monte Carlo CAPEX sigma > 35% |
| `P10_ROI_NEGATIVE` | P10 ROI < 0% |
| `COMPETITOR_DENSITY_HIGH` | ≥ 3 competing facilities in registry |

Each task has three fields: `target` (facility or supplier name), `coordinates` (lat/lon string), `action` (required field engineering step).

Tasks flow through:

```
risk_agent.py → debate_transcript.json[].field_operations_tasks
              → investment_verdict.json.field_operations_tasks
              → final_investment_memo.md (table section)
              → site_service.py tribunal.fieldOperationsTasks
              → FieldOperationsChecklist.tsx
```

---

## 2. Field Verification

Analysts interact with the `FieldOperationsChecklist` component in the Decision Room (`/site`).

For each task they can:

1. Set the status to `Verified` or `Rejected`
2. Enter the actual measured tonnage per day (optional)
3. Add free-text notes
4. Click **Submit** to POST to `/api/v1/field-feedback`

The component shows a reward signal badge after submission so analysts understand the signal their feedback is sending to the training system.

---

## 3. Feedback Endpoint

```
POST /api/v1/field-feedback
```

**Request:**

```json
{
  "run_ref": "20260504T091913Z",
  "task_index": 0,
  "target": "Acme Poultry Farm",
  "coordinates": "3.12N, 101.7E",
  "verified": true,
  "actual_tonnage_tpd": 12.5,
  "notes": "Confirmed active. Gate fee ~18 EUR/t.",
  "submitted_by": "analyst"
}
```

**Response:**

```json
{
  "feedback_id": 7,
  "run_ref": "20260504T091913Z",
  "task_index": 0,
  "reward_signal": 1.0,
  "stored": true
}
```

---

## 4. Reward Signal Design

| Signal | Condition | Value |
| --- | --- | --- |
| `SUPPLY_CONFIRMED` | `verified = true` | `+1.0` |
| `SUPPLY_REJECTED` | `verified = false` | `-0.8` |
| `TONNAGE_OVERESTIMATE` | `verified = true` AND `actual_tpd < 70% of registry estimate` | `-0.4` |

The endpoint looks up the candidate registry for the run to compare reported tonnage against the SiteScout estimate. If the registry lookup fails the signal defaults to `+1.0` / `-0.8` without the overestimate check.

---

## 5. Feedback Storage

Feedback is persisted to the `field_feedback` table in `cache/agentic_memory.db` (SQLite):

```sql
CREATE TABLE field_feedback (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp          TEXT NOT NULL,
    run_ref            TEXT NOT NULL,
    task_index         INTEGER NOT NULL,
    target             TEXT,
    coordinates        TEXT,
    verified           INTEGER NOT NULL,
    actual_tonnage_tpd REAL,
    notes              TEXT,
    reward_signal      REAL NOT NULL,
    submitted_by       TEXT
);
```

Available methods on `AgenticMemoryManager`:

| Method | Purpose |
| --- | --- |
| `store_field_feedback(feedback)` | Insert a feedback row |
| `get_feedback_for_run(run_ref)` | Retrieve all feedback for a run |
| `compute_sitescout_accuracy(geography=None)` | Compute verified/total ratio, optionally filtered by geography |

---

## 6. MARL Integration

**File:** `src/agentic_layer/training/marl_debater.py`

The offline MARL self-play pipeline (`run_marl_pipeline()`) injects real-world failure patterns every 10 epochs:

```python
# Pre-load at pipeline start
_real_episodes = load_real_feedback_episodes(memory, limit=50)

# Every 10th epoch
if epoch % 10 == 0 and _real_episodes:
    episode = _real_episodes[_real_idx % len(_real_episodes)]
    # episode is a force_catastrophic=True synthetic scenario
    # biasing agents toward real rejection patterns
```

`load_real_feedback_episodes()` queries all `field_feedback` rows with `reward_signal < 0` (rejected or tonnage-overestimated tasks) and maps each to a `force_catastrophic=True` synthetic episode. This biases training toward the failure modes that actually occurred in the field rather than randomly sampled catastrophes.

---

## 7. Synthetic Scenario Alignment

`src/agentic_layer/training/synthetic_scenarios.py` generates the ground-truth verdict labels for training. The labeling logic is aligned with the production `_resolve_verdict()` function:

| Condition | Label |
| --- | --- |
| `catastrophic = True` | `HALT` |
| `roi < 5%` OR `haldane_toxic` OR `ci_score > 15` | `CONDITIONAL` |
| `p10_roi < 0%` | `CONDITIONAL` |
| `roi_spread > 20pp` AND `capex_uncertainty > 35%` | `CONDITIONAL` |
| Otherwise | `PROCEED` |

The P10 and spread checks were added to match the `P10_ROI_NEGATIVE` / `ROI_SPREAD_EXCESSIVE` flags that the production Risk Agent emits, closing the training/inference gap.

---

## 8. Accuracy Monitoring

```python
from src.agentic_layer.graph.memory import get_memory_manager

mem = get_memory_manager()
accuracy = mem.compute_sitescout_accuracy()          # global
accuracy_my = mem.compute_sitescout_accuracy("Country A")  # by geography
```

The returned float (0.0–1.0) represents the fraction of field-verified tasks that confirmed supplier existence. This is the primary leading indicator for SiteScout discovery quality over time.

---

## 9. Production Considerations

- The `field_feedback` SQLite table is local. Migrate to the Postgres adapter (`src/runtime/persistence`) for multi-analyst deployments.
- The MARL training loop is fully offline. It does not update live LLM weights; it trains soft-calibration patterns via few-shot argument trajectories stored in `cache/marl_trajectories.db`.
- The `FieldOperationsChecklist` feedback POST calls the FastAPI backend directly from the browser. In production route this through the Next.js BFF to enforce session auth.
- `run_marl_pipeline()` should be scheduled as a nightly batch job (e.g. cron or Academy `meta_tool` job type) so the training loop consumes the day's field feedback before the next morning's tribunal runs.
