# Reflexion Writeback & Active Learning Queue (S4)

**Last Updated:** 2026-05-26
**Sprint marker:** S4 — operator-correction loop closure.
**Source files:** [src/agentic_layer/services/reflexion_writeback.py](../../src/agentic_layer/services/reflexion_writeback.py), [src/agentic_layer/services/active_learning_queue.py](../../src/agentic_layer/services/active_learning_queue.py), [tests/test_reflexion_writeback.py](../../tests/test_reflexion_writeback.py), [tests/test_active_learning_queue.py](../../tests/test_active_learning_queue.py).

## Why this exists

The research roadmap's outstanding item — **4.3 active-learning loop** — was the only one not shipped through the 14-item batch closeout. S4 closes it.

Two cooperating services:

- **Active Learning Queue** — captures candidates that *need* human review.
- **Reflexion Writeback** — turns operator corrections into durable state that future runs read back.

Reference: *Reflexion* (Shinn et al. 2023, arXiv:2303.11366) — verbal reinforcement learning for LLM agents. The pattern: when the agent makes a mistake, write the lesson to a durable store; the next invocation reads it back. We adapt the pattern to **operator-driven correction** (not LLM self-criticism), which is safer for the production pipeline.

---

## Active Learning Queue

`src/agentic_layer/services/active_learning_queue.py` — captures three classes of candidate:

1. **Disagreements** from the H2.A multi-registry fan-out (registries agree on the entity but tonnage values differ by > 15 %).
2. **Weak Tier-1 claims** from the H2.C IsSup demotion (LLM emitted a citation but self-graded the support as `weak` or `uncited`).
3. **First-run candidates** for newly-bootstrapped countries — the operator should sanity-check the first batch before the system accepts pack-driven verdicts at scale.

### Storage

A sibling table inside `entity_capacity_kg.sqlite3` so the queue shares the existing connection + write-lock. Adding sibling tables avoids the operational complexity of a second database file while keeping the schema cleanly separated.

```sql
CREATE TABLE active_learning_queue (
  id INTEGER PRIMARY KEY,
  candidate_id TEXT NOT NULL,
  reason TEXT NOT NULL,          -- 'disagreement' | 'weak_tier1' | 'first_run'
  payload_json TEXT NOT NULL,    -- full candidate + evidence + verdicts
  enqueued_at TIMESTAMP NOT NULL,
  reviewed_at TIMESTAMP,         -- NULL when pending
  reviewed_by TEXT,
  decision TEXT,                 -- 'accept' | 'override' | 'reject'
  decision_payload_json TEXT
);
```

### Operator interaction

The Decision Room (`/site`) shows the queue size as a badge; clicking opens a review panel. The CLI form is:

```bash
# List pending review items
python -m src.agentic_layer.services.active_learning_queue list

# Review one item (interactive prompt)
python -m src.agentic_layer.services.active_learning_queue review <id>
```

On `accept`, the candidate's tonnage verdict is upserted into `entity_capacity_kg` at tier `web_evidence_cited`. On `override`, the operator-supplied number wins, and the Reflexion Writeback service writes the lesson to the durable stores below. On `reject`, the candidate is dropped from any future optimizer input.

---

## Reflexion Writeback

`src/agentic_layer/services/reflexion_writeback.py` — when an operator corrects a verdict, the correction propagates to **three durable stores** so future runs benefit immediately:

### 1. `config/country_packs/_overrides/<ISO2>.yaml`

A country-pack overlay file. Loaded BEFORE the approved pack by `country_pack.load_country_pack()`, so a single operator correction silently fixes every subsequent run in that country without modifying the canonical pack.

Example — after the operator corrects "Peer D Cocoa Ltd" from category `pome` to category `food_waste`:

```yaml
# config/country_packs/_overrides/MY.yaml
schema_version: "1.0.0"
country_iso2: "MY"
entity_overrides:
  - entity_id: "uuid5(MY::Peer D Cocoa_sdn_bhd)"
    category: "food_waste"
    note: "Manual reclassification; cocoa processor, not palm-oil mill"
    corrected_by: "operator:c.marcos"
    corrected_at: "2026-05-25T11:30:00Z"
```

### 2. `entity_capacity_kg`

The KG row for the corrected operator is upserted with the human-supplied tonnage. The tier is marked `web_evidence_cited` so the next run's seed-on-load picks it up immediately.

### 3. `data/.cache/lessons_learned.jsonl`

Append-only audit log the country-bootstrap agent reads on subsequent runs to avoid re-discovering corrections already approved.

```jsonl
{"ts": "2026-05-25T11:30:00Z", "country_iso2": "MY", "entity_id": "uuid5(...)", "lesson": "category corrected pome -> food_waste", "operator": "c.marcos"}
{"ts": "2026-05-26T09:14:00Z", "country_iso2": "BR", "lesson": "language profile pt=0.90 not 0.85 (operator preference)", "operator": "j.silva"}
```

The bootstrap agent (S4) reads `lessons_learned.jsonl` filtered by `country_iso2` and applies the lessons before drafting a new pack — so a correction in MY informs the BR bootstrap if both countries share the lesson family (e.g. "always check cocoa-vs-palm name confusion").

## Effect on the pipeline (active-learning loop closed)

```
Run 1 (Brazil bootstrap)
  ├── Bayesian capacity model fires for 60 % of candidates
  ├── First-run candidates pushed to active_learning_queue
  └── Operator reviews top-20 priority candidates
       └── Reflexion Writeback writes corrections to:
            - _overrides/BR.yaml (12 entity-level overrides)
            - entity_capacity_kg (12 web_evidence_cited rows)
            - lessons_learned.jsonl (12 lessons)

Run 2 (Brazil follow-up, 1 week later)
  ├── country_pack.load_country_pack("BR") merges _overrides/BR.yaml
  ├── 12 operators now resolve at Tier 1 (web_evidence_cited)
  ├── Bayesian model fires for 35 % of candidates (down from 60 %)
  ├── New first-run candidates pushed to AL queue (smaller batch)
  └── …
```

This is the **roadmap item 4.3 closure**. The loop is bidirectional and durable.

## Configuration

| Variable | Default | Effect |
|---|---|---|
| `WTB_S4_ACTIVE_LEARNING_QUEUE` | `false` in code (`config/feature_flags.yaml` recommends `1`) | Gate for SiteScout's review-queue enqueues |
| `WTB_LESSONS_LEARNED_PATH` | `data/.cache/lessons_learned.jsonl` | Audit log path |

## Tests

- [tests/test_active_learning_queue.py](../../tests/test_active_learning_queue.py) — enqueue + dequeue + decision propagation
- [tests/test_reflexion_writeback.py](../../tests/test_reflexion_writeback.py) — three-store write contract + idempotency

## Reference

- *Reflexion: Language Agents with Verbal Reinforcement Learning* (Shinn et al. 2023, arXiv:2303.11366).
- *Active Learning Literature Survey* (Settles 2010) — the queue uses uncertainty sampling (disagreement) and stream-based active learning patterns.

## See Also

- [Country Packs (S1)](country-packs.md) — `_overrides/<ISO2>.yaml` overlay
- Country Bootstrap Agent (S4) — reads `lessons_learned.jsonl`
- [Specialists & Enrichers](specialists-and-enrichers.md) — H2.A disagreement detection feeds the queue
- [Knowledge Graph](knowledge-graph.md) — `entity_capacity_kg` row upserts
- [Learning Loop (RLAIF)](../agents/learning-loop.md) — adjacent loop for GATv2 fine-tuning labels (different stream)
