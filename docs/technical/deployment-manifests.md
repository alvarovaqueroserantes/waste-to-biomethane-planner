# Deployment Manifests

**Last Updated:** 2026-05-25
**Source files:** [src/config/deployment_manifest.py](../../src/config/deployment_manifest.py), [config/deployments/](../../config/deployments/), [config/schemas/deployment_manifest.schema.json](../../config/schemas/deployment_manifest.schema.json), [tests/test_deployment_manifest.py](../../tests/test_deployment_manifest.py).

## Purpose

A deployment manifest is the **only file that should change** when redeploying the platform to a new geography. Source code stays put.

A manifest captures:

- Operator-pinned anchor POIs (and per-run priority).
- Per-category discovery quotas (W5).
- Polyglot search-budget split by language.
- Financing terms reference into `config/financing_scenarios.json`.
- Objective mode (feedstock-first / heat-first / balanced).
- Tier schedule + verifier top-N.

The CLI loads a manifest with `--deployment-manifest config/deployments/<region>.yaml`; the API surface (`POST /api/v1/workflows`) accepts a `deploymentManifest` reference (planned for W2026 v2 — see Roadmap).

## Schema

JSON Schema: [config/schemas/deployment_manifest.schema.json](../../config/schemas/deployment_manifest.schema.json). Top-level fields:

| Field | Type | Required | Purpose |
|---|---|---|---|
| `schema_version` | string ("1.0.0") | ✅ | Schema fence; bumps emit a warning when the loader detects drift |
| `region_id` | string | ✅ | Slug used in telemetry + dashboards |
| `country` | ISO-2 string | ✅ | Drives sector-priority defaults + currency |
| `anchor_radius_km` | float | ✅ | Default radius for runs against this manifest |
| `anchor_pois` | array of `AnchorPoi` | ✅ | Pinned operator anchors |
| `languages` | array of `{lang, share}` | optional | Polyglot search-budget split (must sum to ~1.0) |
| `discovery` | `DiscoverySettings` | optional | Per-category quotas + tier schedule + verifier N |
| `financing` | `FinancingSettings` | optional | Reference into `config/financing_scenarios.json` |
| `objective_mode` | enum | optional | `feedstock_first` / `heat_first` / `balanced` (default `balanced`) |

## `AnchorPoi`

```yaml
- id: "synthetic:inventory:example"
  lat: 10.02976
  lon: 20.85758
  label: "Example Site A"
  city: "Example Operator Example Site"
  priority: 1
```

- `id` is the POI registry source_id; setting it allows the run to **pin** Phase 1 against this specific entity (`--anchor-poi-id`). When `id` is null, the SiteSelector picks the nearest POI to `(lat, lon)`.
- `priority` orders the anchors when batch-sweeping (Deliverable 4 walks priorities 1 → 4).
- The selector uses **one anchor per run**. To run all four anchors in a deliverable batch, invoke the workflow four times with the matching `--anchor-poi-id` (or have the runner script iterate).

## `DiscoverySettings`

```yaml
discovery:
  categories_enabled:
    - pome
    - poultry
    - food_waste
    - municipal_organic
    - agro_industrial
    - horeca_basin
    - heat_consumer
  per_category_quotas:        # W5 — Approval-Gate caps
    pome: 60
    poultry: 30
    food_waste: 40
    municipal_organic: 25
    agro_industrial: 20
    horeca_basin: 25
  global_safety_ceiling: 200
  quota_strategy: fill_down   # fill_down | round_robin | strict
  tier_schedule_km: [25, 50, 75, 100]
  verify_top_n: 20
```

| Field | Notes |
|---|---|
| `categories_enabled` | List of 8 valid categories (see [Discovery Keywords](discovery-keywords.md)). Disabling a category skips its keyword YAML + dataset. |
| `per_category_quotas` | Approval-Gate caps. Sum must respect `global_safety_ceiling`. Anchor POI is reserved on top of all quotas. |
| `global_safety_ceiling` | Hard cap on total approved (200 for sweet-spot envelope, can be lifted to 500 once AI rate limits reset). |
| `quota_strategy` | `fill_down` (top-N priority per cat), `round_robin` (interleave across cats), `strict` (don't overfill any category even if budget is left). |
| `tier_schedule_km` | Override `WTB_SITESCOUT_TIER_SCHEDULE_KM`. Default `[25, 50, 75]` for sweet-spot, `[25, 50, 75, 100]` for full-power. |
| `verify_top_n` | Override `WTB_SITESCOUT_VERIFY_TOP_N` (top-N for Sentinel-2 + SAR). |

## `FinancingSettings`

```yaml
financing:
  financing_terms_ref: MY_region_a   # Key into config/financing_scenarios.json
```

References a financing scenario from `config/financing_scenarios.json`. See [Business-Case Overlays](business-case-overlays.md).

## Loader semantics

[`load_manifest(path)`](../../src/config/deployment_manifest.py) reads the YAML, validates against the JSON schema, and returns a `DeploymentManifest` dataclass. Errors are surfaced as `argparse.ArgumentTypeError` so a bad manifest blocks the CLI launch cleanly.

`load_manifest_cached(path_str)` memoises by path so repeated subprocess invocations within a single test session don't re-parse.

`_resolve_manifest_overrides(args)` in `src/pipeline_orchestrator.py` applies values into the argparse namespace with precedence:

```
explicit CLI flag > manifest value > argparse default
```

`primary_anchor()` returns the lowest-priority `AnchorPoi` whose `id` is set, or `None` if none are pinned yet.

## Validation rules

- `schema_version` must match `"1.0.0"` exactly (loose match supported via `[info]` / `[warn]` markers).
- At least one `anchor_pois` entry must have valid `lat` / `lon` in WGS84 range.
- `languages.share` values must sum to a value in `[0.95, 1.05]` (tolerance for rounding).
- All `per_category_quotas` keys must appear in `categories_enabled`.
- `sum(per_category_quotas.values()) <= global_safety_ceiling + anchor_reserve`.

## Operator workflow

1. **Bootstrap a new region.** Copy `config/deployments/region_a.yaml` to `config/deployments/<new_region>.yaml`. Update `region_id`, `country`, `anchor_pois`, `languages`.
2. **Calibrate quotas.** Start with the sweet-spot defaults (`global_safety_ceiling: 200`, quotas summing to ~180). Raise to 500 after AI rate-limit reset.
3. **Pin anchors.** Run one no-quota discovery against each anchor coordinate; copy the resolved `source_id` back into the manifest's `anchor_pois[].id`.
4. **Run.** `python -m src.pipeline_orchestrator --deployment-manifest config/deployments/<region>.yaml --anchor-poi-id <id_of_anchor_1>`.
5. **Iterate.** Adjust quotas / languages / financing reference. The manifest is the single source of truth; re-running with the same manifest is fully reproducible.

## Tests

- [tests/test_deployment_manifest.py](../../tests/test_deployment_manifest.py) — schema validation, override precedence, anchor selection.

## See Also

- [SpatialIntelligenceWorkflow](spatial-intelligence-workflow.md)
- [Discovery Keywords](discovery-keywords.md)
- [Business-Case Overlays](business-case-overlays.md)
- [Heat-First Objective Mode](heat-first-objective.md)
