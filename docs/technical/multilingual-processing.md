# Multilingual Processing (S3)

**Last Updated:** 2026-05-26
**Sprint marker:** S3 — non-English / non-Latin-script ingestion.
**Source files:** [src/agentic_layer/services/nllb_translator.py](../../src/agentic_layer/services/nllb_translator.py), [src/agentic_layer/services/xlm_roberta_ner.py](../../src/agentic_layer/services/xlm_roberta_ner.py), [src/agentic_layer/services/text_normalizer.py](../../src/agentic_layer/services/text_normalizer.py), [src/agentic_layer/services/multilingual_unit_extractor.py](../../src/agentic_layer/services/multilingual_unit_extractor.py), [config/multilingual/unit_synonyms.yaml](../../config/multilingual/unit_synonyms.yaml).

## Purpose

SiteScout has always sampled queries in multiple languages (English / Malay / Mandarin / Tamil / Hindi for the Country A PoC). But once a candidate's evidence snippet comes back in Cyrillic, Devanagari, Chinese, Arabic, or Country E, the rest of the pipeline historically downgrades — the regex tonnage scan can still hit (units are in the synonyms config), but the **operator name** in the snippet may be in the local script, and the canonical-name matcher can't reconcile it with anything in the KG.

S3 closes that gap with four cooperating services, all **env-gated** so the CI / smoke-test path stays offline-deterministic.

## The four services

### 1. NLLB-200 Translator (`nllb_translator.py`)

Wrapper for Meta's `facebook/nllb-200-distilled-600M` — open-source 200-language translator that runs on CPU (slow but offline-capable) or GPU. Used as the **bulk-translation path** for the polyglot router; falls back to LLM-based translation (the existing W11 `PolyglotSourcing.translate_queries`) when the model can't load.

**Activation:** `WTB_USE_NLLB=true` (default `false`).

- **Lazy model load** — instantiation is free; the 600 M parameters only load on the first `translate()` call.
- **In-memory LRU cache** of recent `(query, target_lang)` pairs.
- **Graceful fallback** — if `transformers` is missing or the weights can't download, returns the input untranslated and logs the reason.
- **Mockable** — `_translate_impl` hook lets tests inject synthetic translations.

Reference: *NLLB-200* — "No Language Left Behind" (Costa-jussà et al. 2022, arXiv:2207.04672).

### 2. XLM-RoBERTa Cross-Lingual NER (`xlm_roberta_ner.py`)

Cross-lingual Named-Entity Recognition for non-Latin-script snippets. When the H1 retrieval evaluator encounters a snippet in Cyrillic / Devanagari / Chinese / Arabic / Country E, XLM-RoBERTa pulls ORG entities out into a list of canonical names the downstream fuzzy-matcher can transliterate.

**Activation:** `WTB_USE_XLM_R_NER=true` (default `false`).

Default checkpoint: `Davlan/xlm-roberta-large-finetuned-conll03-multilingual` — produces 4-class outputs (PER, ORG, LOC, MISC).

- **Lazy load** — free at construction; the ~1.3 GB checkpoint loads on first `extract_orgs()`.
- **Latin-script short-circuit** — snippets in Latin script return empty (the regex path is already adequate), saving ~50 ms inference per snippet on the common case.
- **Mockable** — `_pipeline_impl` hook for tests.

Reference: *XLM-RoBERTa* (Conneau et al. 2020, arXiv:1911.02116).

### 3. Text Normalizer (`text_normalizer.py`)

Single source of truth for canonicalising operator names. Consolidates three previously-duplicated paths (legacy `_canonical_name`, `_name_tokens`, Body B enricher alias). S3 adds:

1. **Transliteration to ASCII** so "Газпром" → "gazprom", "São José Açúcar" → "sao jose acucar", "李锦记" → "li jin ji". Uses `unidecode` when installed; falls back to `unicodedata.NFKD` strip otherwise.
2. **Pack-driven stopword sets** — a Brazilian operator's "Ltda" is dropped the way Country A "Ltd" is today. Country packs carry the list via `name_stopwords` (see [Country Packs](country-packs.md)).
3. **Deterministic + cached** — `canonicalize()` is pure-Python, no model calls.

**Backwards-compat invariant**: when called with the default (legacy) stop-word set, the function returns byte-identical output to the previous implementation. Guarded by tests.

### 4. Multilingual Unit Extractor (`multilingual_unit_extractor.py`)

Regex-based tonnage / volume extractor that recognises units across languages. Driven by [`config/multilingual/unit_synonyms.yaml`](../../config/multilingual/unit_synonyms.yaml). Examples:

```yaml
tonnes_per_month:
  - "t/month"
  - "tonnes/mes"            # Spanish
  - "ton/bulan"             # Malay
  - "吨/月"                 # Mandarin
  - "тонн/месяц"            # Russian
  - "टन/महीना"             # Hindi

cubic_metres_per_day:
  - "m³/day"
  - "m3/dia"
  - "立方米/天"
```

The extractor is **always-on** — it doesn't require any env flag because there's no model dependency, just the YAML table.

## Universal IDs (S2 — works with S3 normalisation)

`text_normalizer.canonicalize()` is the first step of the **Universal Entity Resolver** ([universal_entity_resolver.py](../../src/agentic_layer/services/universal_entity_resolver.py)). The resolver cascades a normalised name + country across:

1. **Wikidata** — pulls a Q-number when a match exists.
2. **OpenCorporates** — requires `OPENCORPORATES_API_KEY`; graceful no-op when absent.
3. **GLEIF** — Legal Entity Identifier (LEI), open and free.
4. **ROR** — Research Organization Registry (for university / research orgs).

Output: `UniversalIdSet(qid, lei, opencorporates_id, ror_id)`. Used by:

- The qualify-stage post-LLM hook (every accepted verdict gets its universal IDs filled in opportunistically so the KG accumulates cross-country / cross-run unification).
- The country-bootstrap discovery agent (S4) — to seed expected operator counts.
- The operator-dossier builder (H3.C) — for cross-country clustering of operators that appear in multiple countries (Peer E, Peer F, Peer G, Peer H, Peer C).

**Activation:** `WTB_USE_UNIVERSAL_IDS=true` (default `false`) gates the cascade so this code path is opt-in until S2 is fully validated.

**Cache:** Per-source 7-day on-disk cache at `data/.cache/universal_ids/`, keyed by `(canonical_name, country_iso2)`.

References: *BLINK* (Wu et al. 2020) for entity-linking; *Microsoft GraphRAG* for KG-based entity-claim stores.

## End-to-end multilingual flow

```
candidate evidence snippet (Cyrillic, Mandarin, Hindi, …)
   │
   ├─► [Latin-script check] — short-circuit if already Latin
   │
   ├─► XLM-RoBERTa NER ────► extract ORG mentions
   │      (WTB_USE_XLM_R_NER=true)
   │
   ├─► NLLB-200 translation ────► English gloss for LLM consumption
   │      (WTB_USE_NLLB=true)
   │
   ├─► text_normalizer.canonicalize() ────► ASCII canonical name
   │      drops pack-driven stopwords
   │      transliterates via unidecode / NFKD
   │
   ├─► multilingual_unit_extractor ────► tonnage / volume regex match
   │      reads config/multilingual/unit_synonyms.yaml
   │
   └─► universal_entity_resolver.resolve(name, country_iso2)
          (WTB_USE_UNIVERSAL_IDS=true)
          ├─► Wikidata search → Q-number
          ├─► OpenCorporates API → company id
          ├─► GLEIF API → LEI
          └─► ROR API → ROR id
          → UniversalIdSet persisted on the KG entity
```

## Configuration cheat sheet

| Variable | Default | Effect |
|---|---|---|
| `WTB_USE_NLLB` | `false` | Enable NLLB-200 bulk translation |
| `WTB_USE_XLM_R_NER` | `false` | Enable cross-lingual NER for non-Latin snippets |
| `WTB_USE_UNIVERSAL_IDS` | `false` | Enable universal-ID cascade (Wikidata → OC → GLEIF → ROR) |
| `OPENCORPORATES_API_KEY` | unset | Required for the OpenCorporates step; graceful no-op when absent |
| `WTB_UNIVERSAL_IDS_CACHE_TTL_DAYS` | `7` | On-disk cache TTL for the cascade |

## Tests

- [tests/test_nllb_translator.py](../../tests/test_nllb_translator.py)
- [tests/test_xlm_roberta_ner.py](../../tests/test_xlm_roberta_ner.py)
- [tests/test_text_normalizer.py](../../tests/test_text_normalizer.py)
- [tests/test_multilingual_unit_extractor.py](../../tests/test_multilingual_unit_extractor.py)
- [tests/test_universal_id_enrichers.py](../../tests/test_universal_id_enrichers.py)
- [tests/test_universal_entity_resolver.py](../../tests/test_universal_entity_resolver.py)
- [tests/test_entity_capacity_kg_universal_ids.py](../../tests/test_entity_capacity_kg_universal_ids.py)

## See Also

- [Country Packs (S1)](country-packs.md) — `name_stopwords` table consumed by `text_normalizer`
- [Knowledge Graph](knowledge-graph.md) — universal IDs persisted alongside UUID5 entity IDs
- [Specialists & Enrichers](specialists-and-enrichers.md) — registry fan-out uses universal IDs to break tie-cases
