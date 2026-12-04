# Bayesian Capacity Model (S4)

**Last Updated:** 2026-05-26
**Sprint marker:** S4 — thin-data country support.
**Source files:** [src/agentic_layer/services/bayesian_capacity_model.py](../../src/agentic_layer/services/bayesian_capacity_model.py), [tests/test_bayesian_capacity_model.py](../../tests/test_bayesian_capacity_model.py).

## Purpose

For countries with thin public data (most of Africa, parts of SE Asia and Latin America), the H1 / H2 / H3 evidence ladder often leaves a candidate with only:

- a Sentinel-2 footprint,
- an OSM tag (`landuse=industrial` + `industrial=*` or `man_made=works`),
- and a distance-to-nearest-transport-hub.

The legacy fallback was a single point estimate. The Bayesian capacity model upgrades it to a **posterior distribution** over `t_per_month`, so downstream code (optimizer + financial report) can quote a 90 % CI rather than a misleading point estimate.

## Inputs (five evidence components)

All five are **optional**. Each contributes when present, gracefully ignored when missing.

| # | Component | Source | Mean | Variance |
|---|---|---|---|---|
| 1 | Sentinel-2 footprint area | H3.A `sentinel2_size_enricher.py` | footprint (ha) × pack-specific yield factor | scales with footprint uncertainty |
| 2 | OSM industrial-building count | Overpass query on the parcel | per-building average from pack | uniform per category |
| 3 | Distance to nearest transport hub | road graph (Sub-Phase 1.1A) | closer is bigger | inverse-distance decay |
| 4 | UNIDO INDSTAT country × ISIC benchmark | UNIDO INDSTAT (country-level industry mean) | country mean | INDSTAT stddev |
| 5 | Parent-company prior (Wikidata Q-number, S2) | Universal Entity Resolver | sibling-plant average for the same QID parent | pooled stddev across siblings |

## Output

```python
@dataclass
class BayesianVerdict:
    t_per_month_mean: float
    t_per_month_p10: float
    t_per_month_p50: float
    t_per_month_p90: float
    components: dict[str, ComponentContribution]   # which evidence sources contributed
    tier: TonnageTier  # always TonnageTier.BAYESIAN_PRIOR
    citation: str      # human-readable summary, e.g. "Bayesian (S2 footprint + UNIDO + parent QID)"
```

## Algorithm (conjugate-normal mixture)

Each evidence component contributes a normal distribution `N(μᵢ, σᵢ²)` to the posterior. The conjugate-normal mixture posterior is the precision-weighted average:

```
posterior_precision = Σᵢ (1 / σᵢ²)
posterior_mean      = (Σᵢ μᵢ / σᵢ²) / posterior_precision
posterior_variance  = 1 / posterior_precision
```

`p10`, `p50`, `p90` are then standard normal quantiles around `posterior_mean` with stddev `√posterior_variance`. The implementation is in `_combine_components()`.

When **no** components fire, the model returns a wide uninformative prior (the country pack's `capacity_factors.<category>.min` and `.max` mapped to P10 / P90) so the downstream optimizer at least has a band to reason about.

## When the Bayesian model fires

In the specialist ladder (see [Specialists & Enrichers](specialists-and-enrichers.md)):

```
1. WEB_EVIDENCE_CITED         (Tier 1)
2. REGISTRY_LOOKUP             (Tier 2 — fan-out consensus)
3. REGISTRY_SINGLE             (Tier 2 — single registry)
4. SENTINEL2_FOOTPRINT         (Tier 2.5 — H3.A)
5. SCALED_ESTIMATE             (Tier 3)
6. BAYESIAN_PRIOR              (Tier 4) ← THIS
7. NO_INFO_EXTRACTED           (nullable)
```

Tier 4 is the safety net — used when **all** previous tiers fail to produce a verdict. In practice this happens for ~10–20 % of candidates in well-covered countries (e.g. Country A), but for newly-bootstrapped countries with no Body B-equivalent registry, it may be the dominant tier on the first run.

## Active-learning hook

When the Bayesian model is the **only** evidence the specialist has, the candidate is automatically pushed to the [Active Learning Queue](reflexion-writeback.md#active-learning-queue) for operator review on the next session. This way the operator's first session in a new country focuses on validating the Bayesian-only verdicts; once those are corrected, the [Reflexion Writeback](reflexion-writeback.md) service writes them to `entity_capacity_kg` so the second run starts from Tier 1 / Tier 2 for those operators.

## Pack-driven priors

The model reads the following country-pack fields:

```yaml
capacity_factors:
  pome:
    ffb_t_per_hour_default: 45         # used by component 1 + 5
    pome_per_ffb: 0.65                 # unit conversion
    min: 200                           # P10 floor for the uninformative prior
    max: 9_000                         # P90 ceiling
  poultry:
    manure_kg_per_bird_per_year: 18
    birds_per_industrial_building: 30_000
```

Without these pack values, the model still works but with wider bands (uses module-level defaults).

## Configuration

The module reads no environment variables.

## Reference

- Conjugate-normal mixture: any standard Bayesian-statistics textbook (e.g. *Bayesian Data Analysis*, Gelman et al. ch. 2).
- UNIDO INDSTAT: country-level industry statistics database — <https://www.unido.org/researchers/statistical-databases>.
- The model intentionally stays **closed-form** rather than MCMC; a conjugate-normal posterior is exact and runs in microseconds, which is the right trade-off for a Tier-4 fallback that fires on hundreds of candidates per run.

## See Also

- [Country Packs (S1)](country-packs.md) — `capacity_factors` consumed as priors
- [Specialists & Enrichers](specialists-and-enrichers.md) — Tier 4 sits at the bottom of the ladder
- [Knowledge Graph](knowledge-graph.md) — parent-QID prior reads the KG
- [Active Learning Queue + Reflexion Writeback (S4)](reflexion-writeback.md)
- [Facility Verifier](facility-verifier.md) — adjacent Sentinel-2 surface (verifier confirms presence; this model estimates size)
