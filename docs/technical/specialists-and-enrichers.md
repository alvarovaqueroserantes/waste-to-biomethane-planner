# Specialists & Enrichers

**Last Updated:** 2026-05-26
**Source files:** [src/agentic_layer/specialists/](../../src/agentic_layer/specialists/), [src/agentic_layer/specialists/enrichers/](../../src/agentic_layer/specialists/enrichers/).

## Why specialists?

The legacy SiteScout qualification step asked one LLM to score every candidate against a generic rubric. The LLM doesn't know that for **POME**, the right tonnage estimate comes from FFB throughput × the Body B POME-generation factor; that for **poultry**, the right number is bird-count × Body B daily manure factor; that for **HORECA**, the right number is restaurant-cluster food-waste mass × catering wastage factor.

A specialist is a typed agent that owns one `optimizer_category` and consults a deterministic ladder of evidence to produce a `TonnageVerdict`:

```text
TonnageVerdict {
   t_per_month_mean    float
   tier                TonnageTier  (web_evidence_cited → registry_lookup → corpus_default → bayesian_prior)
   p10, p50, p90       float        (when Bayesian model fires)
   citation            str
   components          dict          (which evidence sources contributed and how)
}
```

## The six specialists

`src/agentic_layer/specialists/_factory.py` maps optimizer category → specialist instance (memoised). Categories not in this table fall back to the legacy LLM rubric.

| Specialist | Category | Tier resolution |
|---|---|---|
| `pome_specialist.py` | `pome` | (1) regex tonnage in snippet → (2) Body B licensed-mills CSV via Body B enricher → (3) corpus default × Body B factor (0.65 m³/t FFB) |
| `poultry_specialist.py` | `poultry` | (1) regex bird-count or kg/day → (2) Department of Veterinary Services registry → (3) Body B-style daily manure factor (18 kg/bird/year) |
| `food_waste_specialist.py` | `food_waste` | (1) explicit volume → (2) municipal-services registry → (3) ISIC 3811 default |
| `municipal_organic_specialist.py` | `municipal_organic` | (1) population × per-capita organic waste → (2) Agency H / equivalent registry → (3) Sentinel-2 footprint × density |
| `agro_industrial_specialist.py` | `agro_industrial` | (1) explicit volume → (2) FAOSTAT country × commodity baseline → (3) ISIC 1071 default |
| `horeca_basin_specialist.py` | `horeca_basin` | (1) restaurant count × waste/restaurant/month → (2) tourism-industry overlay → (3) population-based fallback |

All specialists subclass `SpecialistAgent` and implement `estimate_tonnage(candidate, *, evidence_items, llm_verdict) -> TonnageVerdict`.

### Tonnage tiers (in priority order)

```python
class TonnageTier(str, Enum):
    WEB_EVIDENCE_CITED   = "web_evidence_cited"   # T1 — explicit citation in a snippet
    REGISTRY_LOOKUP      = "registry_lookup"      # T2 — multi-registry consensus (Tier 2.0)
    REGISTRY_SINGLE      = "registry_single"      # T2 — single registry, 0.65 confidence
    SENTINEL2_FOOTPRINT  = "sentinel2_footprint"  # T2.5 — Sentinel-2 size proxy (H3.A)
    SCALED_ESTIMATE      = "scaled_estimate"      # T3 — corpus default × pack factor
    BAYESIAN_PRIOR       = "bayesian_prior"       # T4 — conjugate-normal mixture
    NO_INFO_EXTRACTED    = "no_info_extracted"    # Nullable, surfaces in qualification_warning
```

Higher tier (lower string distance to `web_evidence_cited`) implies stronger provenance.

## The six enrichers (multi-registry fan-out)

Each enricher is a registry-specific data fetcher with a uniform `enrich(candidate)` contract. The fan-out (`H2.A`) calls every enricher in parallel for one candidate and runs a validator step to resolve disagreements.

| Enricher | Source | Notes |
|---|---|---|
| `body_b_enricher.py` | Country A Palm Oil Board licensed-mills CSV | FFB throughput → POME via 0.65 m³/t factor |
| `gleif_enricher.py` | GLEIF (Global Legal Entity Identifier Foundation) | Open / free; LEI + structured legal data |
| `opencorporates_enricher.py` | OpenCorporates API | Requires `OPENCORPORATES_API_KEY`; graceful no-op without |
| `wikidata_enricher.py` | Wikidata SPARQL | Open / free; Q-number + parent-company graph |
| `sentinel2_size_enricher.py` (H3.A) | Sentinel-2 mill-footprint area | Area (ha) → FFB t/hr mapping (Body B Mill Plant Design Standard) |
| `registry_fanout.py` (H2.A validator) | All of the above | Orchestrates the parallel call + validator step |

### H2.A — Multi-registry fan-out validator

`registry_fanout.py` calls every registered enricher in parallel for one candidate and runs a Validator step:

1. **Resolves conflicting `ffb_t_per_hour` / `capacity_t_per_year`** estimates across registries.
2. **When ≥ 2 registries agree within ±15 %** → returns unified verdict with `agreement_count ≥ 2` and Tier-2 confidence `0.78`.
3. **When only one registry hits** → returns that registry's result with `0.65` confidence.
4. **When registries disagree by > 15 %** → returns the median and flags `disagreement=True` so the downstream LLM or the active-learning queue can break the tie.

Reference: *Multi-Agent KPI Extraction* (arXiv:2505.19197) — domain prompt tuning + cross-source validation lifts extraction F1 +12.3 points over single-LLM baselines.

### H3.A — Sentinel-2 size proxy enricher

`sentinel2_size_enricher.py` estimates POME mill capacity (FFB t/hr) from the satellite-derived built footprint area:

| Footprint area | FFB throughput | Class |
|---|---|---|
| ≤ 2 ha | ≈ 15 t FFB/hr | small |
| 2–3 ha | ≈ 30 t FFB/hr | medium-small |
| 3–5 ha | ≈ 45 t FFB/hr | medium (most common) |
| 5–7 ha | ≈ 60 t FFB/hr | medium-large |
| ≥ 7 ha | ≈ 75 t FFB/hr | large |

Per the Body B Mill Plant Design Standard. The enricher is **deterministic**: it pulls the cached Sentinel-2 scene record (`CachedSentinel2Fetcher`) and computes the area from `raw_payload`. If the cassette ships no pre-computed area, the enricher uses a stable lat/lon-seeded heuristic in the 2-6 ha band so unit tests are reproducible. The production inference layer (Mask R-CNN over the Sentinel band stack) drops in through the same interface without breaking callers.

Reference: Rodriguez & Wegner, *Country-scale Tropical Forest Monitoring* (arXiv:2105.11207, MAE ± 7.3 trees/ha) for the active-learning Sentinel-2 baseline.

## Fan-out integration in qualification

SiteScout's qualify stage now follows this order:

```
for each candidate after Brave + maps providers + LLM rubric:
   1. resolve optimizer_category (from candidate.category)
   2. specialist = get_specialist_for(optimizer_category)
   3. if specialist:
        verdict = specialist.estimate_tonnage(candidate, evidence_items, llm_verdict)
      else:
        verdict = legacy LLM rubric (unchanged)
   4. when verdict.tier >= REGISTRY_SINGLE:
        also run registry_fanout.fanout(candidate) for cross-validation
        when verdict.tier <= SCALED_ESTIMATE AND confidence below threshold:
            push to active_learning_queue (S4) for operator review
   5. when verdict.tier is BAYESIAN_PRIOR or no-evidence:
        run bayesian_capacity_model.estimate(candidate) for P10/P50/P90
```

## Configuration

| Variable | Default | Effect |
|---|---|---|
| `WTB_H2_REGISTRY_FANOUT` | `true` | POME specialist runs the H2.A multi-registry fan-out; `false` falls back to the single-Body B lookup |

## Tests

- [tests/test_pome_specialist.py](../../tests/test_pome_specialist.py)
- [tests/test_poultry_specialist.py](../../tests/test_poultry_specialist.py)
- [tests/test_agro_industrial_specialist.py](../../tests/test_agro_industrial_specialist.py)
- [tests/test_food_waste_specialist.py](../../tests/test_food_waste_specialist.py)
- [tests/test_registry_fanout.py](../../tests/test_registry_fanout.py)
- [tests/test_registry_fanout_pack_driven.py](../../tests/test_registry_fanout_pack_driven.py)
- [tests/test_registry_fanout_qnumber_agreement.py](../../tests/test_registry_fanout_qnumber_agreement.py)
- [tests/test_sentinel2_size_enricher.py](../../tests/test_sentinel2_size_enricher.py)
- [tests/test_discovery_tools.py](../../tests/test_discovery_tools.py)

## See Also

- [Country Packs (S1)](country-packs.md) — pack-driven registry switches + capacity factors
- [Knowledge Graph](knowledge-graph.md) — universal IDs persisted by enrichers
- [Bayesian Capacity Model (S4)](bayesian-capacity-model.md) — Tier 4 fallback for thin-data candidates
- [Facility Verifier](facility-verifier.md) — adjacent Sentinel-2 + SAR verifier (different goal: ground-truth confirmation, not size estimation)
- [Active Learning Queue (S4)](reflexion-writeback.md#active-learning-queue) — operator-review queue for disagreement cases
