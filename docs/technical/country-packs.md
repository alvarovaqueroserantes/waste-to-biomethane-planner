# Country Packs (S1)

**Last Updated:** 2026-05-26
**Sprint marker:** S1 — multi-country generalisation.
**Source files:** [src/agentic_layer/services/country_pack.py](../../src/agentic_layer/services/country_pack.py), [src/agentic_layer/services/isic_resolver.py](../../src/agentic_layer/services/isic_resolver.py), [config/country_packs/](../../config/country_packs/), [scripts/approve_country_pack.py](../../scripts/approve_country_pack.py), [scripts/ci_check_no_my_hardcodes.py](../../scripts/ci_check_no_my_hardcodes.py).

## Purpose

Country packs are the **single source of country-specific truth** for the SiteScout pipeline. Before S1, dozens of Country A-specific constants (FIT rate, EUR/MYR exchange rate, Body B registry shape, border latitude, polyglot share, ISIC category mapping, regulator names, capacity factors) lived scattered across ~30 source files. S1 absorbs all of them into a typed YAML pack per ISO-2 country.

The pack is the **only file that should change** when adding a new country. Source code stays put.

## Locked-in policy (2026-05-26 PO decision)

> Unknown countries — no `config/country_packs/<ISO2>.yaml` AND no `config/country_packs/_overrides/<ISO2>.yaml` — **BLOCK** the pipeline with `CountryPackUnapprovedError`.

The S4 bootstrap agent (Country Bootstrap Agent) drafts a candidate pack to `config/country_packs/_drafts/<ISO2>.yaml` for human approval via [`scripts/approve_country_pack.py`](../../scripts/approve_country_pack.py). Until an operator approves the draft, that anchor cannot run.

This is intentional: the platform refuses to produce a confident financial verdict in a country it doesn't know enough about. Better to ask than to ship a wrong answer.

## Pack directory layout

```text
config/country_packs/
├── MY.yaml                    # Approved Country A pack (the seed)
├── schema.json                # JSON Schema validator for *.yaml
├── _template.yaml             # Empty template — copy when bootstrapping a new country
├── _isic_taxonomy.yaml        # ISIC Rev. 4 ↔ internal-category resolver
├── _overrides/                # Operator corrections that overlay an approved pack
│   └── <ISO2>.yaml            # Optional; loaded BEFORE the approved pack
└── _drafts/                   # Bootstrap-agent output awaiting approval
    └── .gitkeep
```

## Loader semantics (`country_pack.py`)

```python
from src.agentic_layer.services.country_pack import load_country_pack, CountryPackUnapprovedError

pack = load_country_pack("MY")       # Returns CountryPack dataclass
pack = load_country_pack("BR")       # Raises CountryPackUnapprovedError when no pack exists
```

The loader cascades through:

1. **Approved pack** at `config/country_packs/<ISO2>.yaml` — required.
2. **Override overlay** at `config/country_packs/_overrides/<ISO2>.yaml` — optional; merged on top.
3. **Default fallbacks** baked into the loader for fields the pack omits (graceful degradation).

`load_country_pack()` is `@lru_cache`-decorated so repeated calls within a process are free. Mutations are forbidden — `CountryPack` is a frozen dataclass.

### Backwards-compat invariant

Loading `MY.yaml` reproduces the legacy SiteScout behavior **byte-for-byte**. Guarded by [`tests/test_country_pack_parity_my.py`](../../tests/test_country_pack_parity_my.py). Any pack change that breaks this test is a regression.

## Pack schema (1.0.0)

Validated by [`config/country_packs/schema.json`](../../config/country_packs/schema.json).

```yaml
schema_version: "1.0.0"

# 1. Identity
country_iso2: "MY"           # ISO-3166 alpha-2 (required)
country_name: "Country A"

# 2. Currency
currency:
  iso: "MYR"                 # ISO-4217 alpha-3
  eur_local_exchange_rate: 4.70

# 3. Geopolitical — border-friction pairs
border_pairs:
  - { with_country: "SG", border_latitude: 1.45 }

# 4. Languages (matches polyglot_sourcing.py shares)
languages:
  - { lang: en, share: 0.40 }
  - { lang: ms, share: 0.25 }
  - { lang: zh, share: 0.25 }
  - { lang: ta, share: 0.05 }
  - { lang: hi, share: 0.05 }

# 5. Regulators (per category)
regulators:
  pome: ["Body B", "Agency S"]      # Country A Palm Oil Board, Dept of Environment
  poultry: ["DVS"]            # Department of Veterinary Services
  food_waste: ["Agency H"]      # Solid Waste Management Corporation

# 6. Registries (called by enrichers)
registries:
  body_b:
    enabled: true
    csv_url: "https://body_b.gov.my/..."
    cache_days: 30
  gleif:
    enabled: true
  opencorporates:
    enabled: true
  wikidata:
    enabled: true

# 7. ISIC categories the country pack covers
isic_categories:
  pome: "1040"          # palm-oil processing
  poultry: "0146"
  food_waste: "3811"
  municipal_organic: "3811"
  agro_industrial: "1071"
  horeca_basin: "5610"

# 8. Capacity factors (used by specialists when other tiers fail)
capacity_factors:
  pome:
    ffb_t_per_hour_default: 45     # Body B mill-design median
    pome_per_ffb: 0.65             # m³/t FFB
  poultry:
    manure_kg_per_bird_per_year: 18

# 9. Fiscal overlays
fiscal:
  base_corporate_tax_rate: 0.17
  sez:
    name: "Region L SEZ"
    bbox: [1.30, 103.40, 2.10, 104.40]
    tax_rate: 0.15

# 10. Stopwords for text normalisation (drops "Ltd", "Berhad", …)
name_stopwords: ["sdn", "bhd", "berhad", "sdn bhd"]

# 11. Operator-bootstrap expected counts (used by the bootstrap agent)
expected_operator_counts:
  pome: { min: 400, max: 470 }     # Body B lists ~450 mills
  poultry: { min: 200, max: 600 }
```

## ISIC resolver (`isic_resolver.py`)

`config/country_packs/_isic_taxonomy.yaml` is the **shared** taxonomy file (not country-specific). It maps internal categories to ISIC Rev. 4 codes plus metadata:

```python
from src.agentic_layer.services.isic_resolver import (
    category_to_isic, isic_to_categories, isic_metadata,
)

category_to_isic("pome")            # → "1040"
isic_to_categories("3811")          # → ("food_waste", "municipal_organic")
isic_metadata("1040")               # → {label: "Manufacture of vegetable and animal oils ...", ...}
```

The S4 bootstrap agent uses these mappings to query world / regional ISIC sub-trees when drafting a new country pack.

## Operator override file (`_overrides/<ISO2>.yaml`)

When an operator submits a correction via [`scripts/approve_country_pack.py`](../../scripts/approve_country_pack.py) or via the future Decision-Room UI, the correction propagates to **three durable stores** (see [Reflexion Writeback](reflexion-writeback.md)):

1. `config/country_packs/_overrides/<ISO2>.yaml` — country-pack overlay.
2. `entity_capacity_kg` — the KG row for the corrected operator.
3. `data/.cache/lessons_learned.jsonl` — append-only audit log.

The overlay is **loaded BEFORE the approved pack** in the cascade. A single operator correction silently fixes every subsequent run in that country without modifying the canonical pack — so packs stay in version control as the team's collective baseline, and operator corrections accumulate as a sideband that doesn't fight the merge process.

## CLI — `scripts/approve_country_pack.py`

```bash
# Bootstrap + approve in one go (asks the S4 agent to draft, then prompts)
python scripts/approve_country_pack.py BR

# List every pending draft
python scripts/approve_country_pack.py --list

# Approve a specific draft (skip the bootstrap step)
python scripts/approve_country_pack.py BR --no-bootstrap

# Dry-run: show the YAML diff without prompting
python scripts/approve_country_pack.py BR --dry-run
```

The CLI prints the YAML side-by-side, prompts per section, and on operator approval moves the draft from `_drafts/<ISO2>.yaml` to `<ISO2>.yaml` so the loader treats it as an approved pack.

## CI — `scripts/ci_check_no_my_hardcodes.py`

A guard script invoked from the SiteScout CI gate. It walks `src/` looking for hardcoded `MY` / `Country A` / `MYR` / `Body B` / `Ltd` constants. The intent is to catch new hardcodes before they merge — the rule is "any country-specific value belongs in the pack, not in code". Some false-positives are whitelisted in the script's `ALLOWLIST` (e.g. the legacy parity test file).

## Pack-driven downstream behavior

Every consumer of a country-specific fact now reads from the pack:

| Subsystem | Pack field consumed |
|---|---|
| `polyglot_sourcing` | `languages` — share-weighted query sampling |
| `text_normalizer` | `name_stopwords` — drop "Ltd" etc. on canonicalisation |
| `registry_fanout` enrichers | `registries.<source>.enabled` + `csv_url` + `cache_days` |
| `isic_resolver` | `isic_categories` — internal → ISIC code |
| `bayesian_capacity_model` | `capacity_factors` — country-level prior |
| `sez_overlay` (business case) | `fiscal.sez` — bbox + tax rate |
| `border_friction_penalty` | `border_pairs` — penalty edges |
| `country_bootstrap_agent` | `expected_operator_counts` — sanity bands for the draft |

## Tests

- [tests/test_country_pack_loader.py](../../tests/test_country_pack_loader.py)
- [tests/test_country_pack_parity_my.py](../../tests/test_country_pack_parity_my.py) — byte-for-byte legacy parity
- [tests/test_country_pack_discovery_agent.py](../../tests/test_country_pack_discovery_agent.py)
- [tests/test_approve_country_pack_cli.py](../../tests/test_approve_country_pack_cli.py)
- [tests/test_isic_resolver.py](../../tests/test_isic_resolver.py)

## Operator workflow — add a new country

1. Run any workflow against an anchor in the new country: `python -m src.pipeline_orchestrator --anchor-site -15.0,-47.0 --city brazil_anchor`. The pipeline raises `CountryPackUnapprovedError` and points at `_drafts/BR.yaml`.
2. The Country Bootstrap Agent has already drafted `_drafts/BR.yaml` (idempotent — re-run anytime to refresh).
3. Approve: `python scripts/approve_country_pack.py BR` — the CLI prompts section-by-section.
4. Re-run the workflow. It now proceeds normally.
5. As corrections arrive (operator review in the Decision Room), the [Reflexion Writeback](reflexion-writeback.md) service writes them to `_overrides/BR.yaml`; subsequent runs absorb the corrections automatically.

## See Also

- Country Bootstrap Agent (S4) — drafts the `_drafts/<ISO2>.yaml`
- [Reflexion Writeback](reflexion-writeback.md) — operator-correction durable stores
- [Multilingual Processing (S3)](multilingual-processing.md) — text-normalizer pack integration
- [Specialists & Enrichers](specialists-and-enrichers.md) — registry-driven tonnage estimation
- [Bayesian Capacity Model (S4)](bayesian-capacity-model.md) — country-pack prior in the Bayesian mixture
- [Deployment Manifests](deployment-manifests.md) — region-level operator anchors + quotas
- [Knowledge Graph](knowledge-graph.md) — universal IDs + ISIC codes per entity
