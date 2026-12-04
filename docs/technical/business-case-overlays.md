# Business-Case Overlays (Financing, CAPEX, DCF, Excel Ground Truth)

**Last Updated:** 2026-05-25
**Source files:** [src/business_case/](../../src/business_case/) — `assumptions.py`, `dcf_calculator.py`, `ci_score.py`, `financing.py`, `capex_resolver.py`, `excel_ground_truth.py`, `heat_consumer_registry.py`, `infrastructure_context.py`, `pipeline_router.py`, `projector.py`, `registry_builder.py`, `sez.py`, `thermo_oracle.py`. Config: [config/business_case_assumptions.json](../../config/business_case_assumptions.json), [config/financing_scenarios.json](../../config/financing_scenarios.json), [config/capex_supplier_tiers.json](../../config/capex_supplier_tiers.json), [config/dcf_defaults.json](../../config/dcf_defaults.json).

## Why overlays?

The business-case engine has historically baked Country A-Region A defaults into Python constants. As the platform scales to multiple regions, those constants need to become **data**, loaded from versioned JSON files that operators can edit without touching code.

Four overlays land in 2026-05-24 → 2026-05-25:

1. **Financing scenarios** — named WACC / debt / equity / tax-rate bundles, referenced from deployment manifests.
2. **CAPEX supplier tiers** — concrete CAPEX numbers by supplier tier (premium / mid / value).
3. **DCF defaults** — discount rate, lifespan, depreciation method, default inflation.
4. **Excel ground-truth ingest** — operator-supplied CSV / XLSX that overrides specific BC fields per scenario.

## 1. Financing Scenarios

File: [`config/financing_scenarios.json`](../../config/financing_scenarios.json).
Module: [`src/business_case/financing.py`](../../src/business_case/financing.py).

Shape:

```json
{
  "scenarios": {
    "MY_region_a": {
      "wacc": 0.08,
      "debt_fraction": 0.60,
      "equity_fraction": 0.40,
      "debt_interest_rate": 0.045,
      "equity_required_return": 0.12,
      "corporate_tax_rate": 0.17,
      "sez_corporate_tax_rate": 0.15,
      "depreciation_years": 10,
      "currency": "EUR",
      "fx_to_eur": null
    },
    "EU_baseline": {
      "wacc": 0.07,
      "debt_fraction": 0.50,
      "...": "..."
    }
  }
}
```

Loaded by `FinancingTerms.from_json(key)` and merged into `BusinessCaseProjector` at build time. Deployment manifests reference scenarios by key (`financing.financing_terms_ref: MY_region_a`).

## 2. CAPEX Supplier Tiers

File: [`config/capex_supplier_tiers.json`](../../config/capex_supplier_tiers.json).
Module: [`src/business_case/capex_resolver.py`](../../src/business_case/capex_resolver.py).

Shape:

```json
{
  "selection_rule": "throughput_to_tier",
  "hub_upcharge_factor": 1.15,
  "tiers": [
    {
      "tier_id": "tier_XS",
      "label": "Compact / micro-digester",
      "throughput_tons_y_max": 10000,
      "capex_eur_min": 3000000,
      "capex_eur_mid": 4000000,
      "capex_eur_max": 5000000,
      "vendor_examples": ["..."]
    },
    { "tier_id": "tier_S", "...": "..." },
    { "tier_id": "tier_M", "...": "..." },
    { "tier_id": "tier_L", "...": "..." },
    { "tier_id": "tier_XL", "throughput_tons_y_max": null, "...": "..." }
  ]
}
```

`select_capex_tier()` in `src/business_case/assumptions.py` picks the lowest tier whose `throughput_tons_y_max` covers the facility's annual throughput (`null` = unbounded) and applies `hub_upcharge_factor` to hub facilities. `src/heuristics/site_selector.py` uses the resolver only while `objective_toggles.use_variable_capex` is on in `config/business_case_assumptions.json`; there is no environment-variable switch.

## 3. DCF Defaults

File: [`config/dcf_defaults.json`](../../config/dcf_defaults.json).
Module: [`src/business_case/dcf_calculator.py`](../../src/business_case/dcf_calculator.py).

```json
{
  "project_lifespan_years": 20,
  "construction_phase_years": 2,
  "devex_phase_years": 2,
  "default_inflation_pct_year": 0.02,
  "depreciation_method": "straight_line",
  "salvage_value_pct_capex": 0.05,
  "p10_p90_simulations": 1000,
  "monte_carlo_seed_offset": 42
}
```

Override on a per-run basis with `--skip-monte-carlo`, `WTB_MONTE_CARLO_SIMULATIONS`, etc.

## 4. Excel Ground Truth

Module: [`src/business_case/excel_ground_truth.py`](../../src/business_case/excel_ground_truth.py).
Schema: [`config/schemas/excel_ground_truth_sheet_map.schema.json`](../../config/schemas/excel_ground_truth_sheet_map.schema.json).

The Region A PoC is to take site-specific overrides for electricity / heat / gas / CO₂ certificate prices from an operator-supplied business-case workbook.

Sheet-map JSON tells the loader which cells map to which BC fields:

```json
{
  "sheet_name": "Inputs",
  "cells": {
    "electricity_price_eur_mwh": "B12",
    "heat_price_eur_mwh": "B13",
    "gas_price_eur_mwh": "B14",
    "co2_certificate_eur_t": "B17",
    "fit_rate_myr_kwh": "B22",
    "land_price_myr_acre": "B25"
  }
}
```

The ingest is not wired yet: `excel_ground_truth.py` ships the parser interface and the sheet-map schema only, and `ground_truth_status()` always reports `not_yet_wired`. No environment variable enables it.

Tests: [tests/test_excel_ground_truth_stub.py](../../tests/test_excel_ground_truth_stub.py).

## Heat-Consumer Registry

Module: [`src/business_case/heat_consumer_registry.py`](../../src/business_case/heat_consumer_registry.py).

When `--objective-mode heat_first` (W11) is active, the SiteSelector consumes a parallel registry of **heat consumers** (factories, district-heating networks, drying facilities). Sources:

1. SiteScout discoveries with `category=heat_consumer` (uses [`config/discovery_keywords/heat_consumer.yaml`](../../config/discovery_keywords/heat_consumer.yaml)).
2. Operator-supplied CSV overrides under `data/00_client_inputs/infraestructure/heat_consumers.csv` (when present).

See [Heat-First Objective Mode](heat-first-objective.md) for the optimizer integration.

## Precedence

For a given run, the final business-case parameter value is resolved as:

```
operator Excel ground-truth override
   > deployment manifest financing scenario
   > deployment manifest infrastructure CSV
   > BC assumptions JSON (Country A defaults)
   > Python module-level default
```

This is the only chain that should be relied on — any other ordering is a bug.

## Tests

- [tests/test_financing.py](../../tests/test_financing.py)
- [tests/test_capex_resolver.py](../../tests/test_capex_resolver.py)
- [tests/test_excel_ground_truth_stub.py](../../tests/test_excel_ground_truth_stub.py)
- [tests/test_assumptions_parity.py](../../tests/test_assumptions_parity.py)

## See Also

- [Pipeline Stages — Sub-Phase 1.5 Business Case](pipeline-stages.md#15-business-case--dcf)
- [Deployment Manifests](deployment-manifests.md)
- [Heat-First Objective Mode](heat-first-objective.md)
