# Discovery Keywords (Per-Category YAMLs)

**Last Updated:** 2026-05-26
**Source files:** [config/discovery_keywords/](../../config/discovery_keywords/) — 8 YAMLs.

> **2026-05-26.** The keyword YAMLs remain the canonical **per-category** corpus, but the **per-country** polyglot share split now lives in [Country Packs](country-packs.md). On a run, the polyglot router multiplies the per-category keyword set by the per-country language share. Adding a new country edits the pack, not the keyword YAMLs.

## Purpose

SiteScout's polyglot keyword corpus used to live in code as Python dicts. Since 2026-05-23 it is **externalised** to per-category YAML files. This makes the keyword set:

1. **Operator-editable** without code changes.
2. **Version-controllable** alongside deployment manifests.
3. **Per-category-tuneable** without disturbing other categories.
4. **Polyglot-first** — every category carries its English / Malay / Mandarin / Tamil / Hindi terms.

## File layout

```text
config/discovery_keywords/
  ├── pome.yaml                  # Palm-oil mill effluent (carbon-rich)
  ├── poultry.yaml               # Poultry farming + manure (nitrogen-rich)
  ├── food_waste.yaml            # Food-waste handlers (industrial + commercial)
  ├── municipal_organic.yaml     # Municipal organic waste / collection
  ├── agro_industrial.yaml       # Agro-industrial processors (sugar, dairy, etc.)
  ├── horeca_basin.yaml          # Hotels / restaurants / catering — HORECA basin
  ├── heat_consumer.yaml         # Heat-consumer clusters (W11 — heat-first mode)
  └── other_waste.yaml           # Catch-all for region-specific edge cases
```

## YAML shape (per category)

```yaml
category: pome
display_name: "Palm-Oil Mill Effluent"
thermo_role: carbon_rich
optimizer_category: pome

# Keywords per language. The polyglot sampler draws from these proportionally
# to the deployment manifest's `languages` shares (Client #10).
languages:
  en:
    primary:
      - "palm oil mill"
      - "palm kernel mill"
      - "POME treatment"
    secondary:
      - "palm oil refinery"
      - "palm biomass plant"
  ms:
    primary:
      - "kilang minyak sawit"
      - "kilang sawit"
    secondary:
      - "kilang isirung sawit"
  zh:
    primary:
      - "棕榈油厂"
      - "棕榈油磨"

# Negative filters — strings that, when present in the candidate name or
# evidence, signal a likely category mismatch. Used by name_category_sanity.py.
exclude_terms:
  - "cocoa"
  - "rubber"
  - "tea"

# Per-language synonyms for the GraphRAG triplet extractor.
graphrag_synonyms:
  - "POME"
  - "palm-oil mill effluent"
  - "palm oil waste water"

# Minimum candidate count expected per tier. Falling below this in a
# fully-explored tier triggers a coverage warning in the run manifest.
expected_min_candidates_per_tier:
  tier_25: 3
  tier_50: 10
  tier_75: 20
  tier_100: 30
```

Not every category exercises every YAML field — the loader is permissive and defaults missing fields to safe values.

## Eight categories — current scope

| Category | Thermo role | Optimizer category | Heat-consumer role |
|---|---|---|---|
| `pome` | carbon_rich | `pome` | — |
| `poultry` | nitrogen_rich | `poultry` | — |
| `food_waste` | carbon_rich | `food_waste` | — |
| `municipal_organic` | mixed | `municipal_organic` | — |
| `agro_industrial` | carbon_rich | `agro_industrial` | — |
| `horeca_basin` | carbon_rich | `horeca` | — |
| `heat_consumer` | — | — | sink (W11 heat-first mode anchors here) |
| `other_waste` | mixed | `other` | — |

## Polyglot sampling

`src/agentic_layer/services/polyglot_sourcing.py` reads:

- The deployment manifest's `languages` shares.
- The per-category YAML's `languages.<lang>.primary` and `.secondary`.

For each tier, it samples a keyword budget that sums to `WTB_SITESCOUT_QUERY_WORKERS` queries, weighted by language share. Default 60/25/15 split for en/ms/zh in MY; Tamil and Hindi receive 5% each when configured.

## Sanity rules

[`name_category_sanity.py`](../../src/agentic_layer/services/name_category_sanity.py) cross-checks each qualified candidate against the YAML's `exclude_terms`:

> Example Industrial Park's anchor `Peer D Cocoa Ltd` is tagged `pome` in the client inventory — the sanity rule fires because "cocoa" is in `pome.exclude_terms`. The result surfaces in caveat 5 of §7 of the 22 May final report (docs-vault).

When a sanity flag fires, the candidate is **not** rejected outright; it is flagged in the registry's `qualification_warning` field for operator review.

## HORECA basin builder

`horeca_basin_builder.py` aggregates `horeca_basin.yaml` results across a tier sweep and clusters them spatially into "basins" — sufficiently dense restaurant/hotel zones that can sustain a satellite collection route. The clustering output is what feeds the optimizer as a single `optimizer_category=horeca` super-candidate per basin.

## Tests

- [tests/test_horeca_basin_builder.py](../../tests/test_horeca_basin_builder.py)
- [tests/test_polyglot_sourcing.py](../../tests/test_polyglot_sourcing.py)
- [tests/test_name_category_sanity.py](../../tests/test_name_category_sanity.py) (if present — verify the sanity-rule fire behaviour)

## Operator workflow — add a new keyword

1. Edit the relevant YAML.
2. Re-run a single anchor in `--dry-run` mode to confirm the keyword count increases as expected.
3. Commit the YAML change separately from any code change so the diff is unambiguous.

## See Also

- [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md)
- [Deployment Manifests](deployment-manifests.md)
- [Agentic Intelligence](agentic-intelligence.md)
