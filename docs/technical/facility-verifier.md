# Facility Verifier (Visual + SAR)

**Last Updated:** 2026-05-26
**Roadmap:** Step 9 / Roadmap 4.1 — signed off in phase-10-operational-hardening.md family. Extended 2026-05-26 with the **Sentinel-2 size-proxy enricher (H3.A)**.
**Source files:** [src/agentic_layer/services/facility_verifier.py](../../src/agentic_layer/services/facility_verifier.py), [src/agentic_layer/services/sar_verifier.py](../../src/agentic_layer/services/sar_verifier.py), [src/agentic_layer/services/vlm_detector.py](../../src/agentic_layer/services/vlm_detector.py), [src/agentic_layer/services/sentinel_fetcher.py](../../src/agentic_layer/services/sentinel_fetcher.py), [src/agentic_layer/specialists/enrichers/sentinel2_size_enricher.py](../../src/agentic_layer/specialists/enrichers/sentinel2_size_enricher.py) 🆕.

## H3.A — Sentinel-2 size-proxy enricher (2026-05-26 addition)

The verifier above answers *"is there a real industrial facility at these coordinates?"*. The H3.A size-proxy enricher answers a different question on the same Sentinel-2 scene: *"how big is it?"*.

The mapping from built footprint area (ha) to FFB throughput (t/hr) follows the Body B Mill Plant Design Standard:

| Footprint area | FFB throughput | Class |
|---|---|---|
| ≤ 2 ha | ≈ 15 t FFB/hr | small |
| 2–3 ha | ≈ 30 t FFB/hr | medium-small |
| 3–5 ha | ≈ 45 t FFB/hr | medium (most common) |
| 5–7 ha | ≈ 60 t FFB/hr | medium-large |
| ≥ 7 ha | ≈ 75 t FFB/hr | large |

The enricher is **deterministic**: it pulls the cached Sentinel-2 scene record (`CachedSentinel2Fetcher`) and computes the area from `raw_payload`. If the cassette ships no pre-computed area, the enricher uses a stable lat/lon-seeded heuristic in the 2-6 ha band so unit tests are reproducible. The production inference layer (Mask R-CNN over the Sentinel band stack) drops in through the same interface without breaking callers.

See [Specialists & Enrichers §H3.A](specialists-and-enrichers.md#h3a--sentinel-2-size-proxy-enricher) for how the enricher integrates with the multi-registry fan-out.

Reference: Rodriguez & Wegner, *Country-scale Tropical Forest Monitoring* (arXiv:2105.11207, MAE ± 7.3 trees/ha) — same active-learning Sentinel-2 baseline.

## Why two modalities?

SiteScout discovers feedstock facilities from maps, web evidence, and LLM qualification. The next confidence layer is satellite ground-truth — "does this address actually contain a palm-oil mill?"

Two modalities, because each has a failure mode the other covers:

- **Optical (Sentinel-2 + Claude Vision)** — high-resolution colour imagery; fails in equatorial tropics where cloud cover is the norm.
- **SAR (Sentinel-1)** — synthetic-aperture radar; cloud-independent but lower-resolution and harder to interpret visually.

For tropical SE Asia (the platform's reference geography), the SAR fallback is essential. For arid / temperate regions, optical alone is usually enough.

## Pipeline

```
candidate (lat, lon, claimed_category)
   │
   ▼
[ sentinel_fetcher ]  ── fetch S2 / S1 tile via STAC ────────► cache/sentinel/<tile_id>/
   │
   ▼
[ vlm_detector ]  ── Claude Vision prompt + Sentinel-2 image
   │                  ► confidence + bounding box + category match
   │
   ▼ (if confidence < threshold OR cloud cover > 0.4)
[ sar_verifier ]  ── Sentinel-1 SAR signature analysis
   │
   ▼
verification_result = {
  modality: "optical" | "sar" | "both",
  confidence: 0.0–1.0,
  category_match: bool,
  cloud_cover: float | null,
  evidence_uri: <cached image / SAR raster>
}
```

The result is attached to the candidate's `provenance_bundle` and surfaces in the dashboard's evidence ribbon.

## Sentinel-2 fetcher

[sentinel_fetcher.py](../../src/agentic_layer/services/sentinel_fetcher.py) (294 lines) queries the public STAC API for the most recent low-cloud tile at the candidate coordinate. It writes the tile to `cache/sentinel/<tile_id>/` so repeat runs do not re-download.

Cassette mode: under `WTB_TESTING_MODE=1` or when a cassette directory is set, the fetcher reads cached fixtures so CI runs deterministically without external HTTP. Phase 9 sign-off requires fixtures for the four canonical Region A anchors.

## Claude Vision detector

The VLM detector renders the cached Sentinel-2 tile (PNG-quantised) and submits it to the configured vision model (`WTB_CLAUDE_VLM_MODEL`, default `claude-sonnet-4-6`) with a structured prompt:

> Look at this satellite image. The candidate at coordinates (lat, lon) is claimed to be a {category} facility. Identify visible structures, scale, surrounding land use. Return JSON: `{visible_structures: [...], category_match: bool, confidence: 0.0–1.0, cloud_cover: 0.0–1.0, notes: "..."}`.

The prompt template is in [vlm_detector.py](../../src/agentic_layer/services/vlm_detector.py); it is cached via `cached_text_block` (see [prompt-caching.md](prompt-caching.md)) so re-verifications hit the cache.

## SAR fallback

When optical confidence is low or cloud cover is high, [sar_verifier.py](../../src/agentic_layer/services/sar_verifier.py) runs a non-VLM SAR analysis on the corresponding Sentinel-1 tile:

- Backscatter signature checks (palm mills, slaughterhouses, and food-waste yards have distinctive amplitudes).
- Heuristic-driven rather than VLM-driven (SAR images do not look like RGB and current Claude vision models do not reliably parse them).
- Output: confidence ∈ [0, 1] + a heuristic explanation.

The SAR confidence is combined with the optical confidence (max-confidence rule) for the final verification result.

## Feature gate and CI cassettes

The verifier is **opt-in**:

```text
WTB_FACILITY_VERIFIER_VISUAL=1
```

When disabled (default), SiteScout relies on the LLM qualification + provider evidence; no satellite calls are made. When enabled:

- Production: hits the public STAC API and the configured Claude Vision endpoint.
- CI / tests: requires a cassette directory; tests will fail loud rather than silently skip if cassettes are missing.

Cassette directories live under `cache/sentinel/cassettes/` and are checked in for the canonical regression scenarios.

## When the verifier runs

SiteScout calls the verifier on the **top-N candidates after qualification**:

| Tier | N (default) |
|---|---|
| today (25 km) | 20 (`WTB_SITESCOUT_VERIFY_TOP_N`) |
| sweet-spot (50 km) | 30 |
| full-power (75–100 km) | 40 |

Verifying everything would be cost-prohibitive (Claude Vision calls + Sentinel-2 fetches). The qualification step is the funnel.

## Output

Each verified candidate carries:

```json
{
  "facility_verifier": {
    "modality": "optical",
    "confidence": 0.87,
    "category_match": true,
    "cloud_cover": 0.12,
    "evidence_uri": "cache/sentinel/T48NUH_20260301/preview.png",
    "verified_at": "2026-05-04T09:34:12Z"
  }
}
```

The dashboard renders this as a small verifier badge on the candidate card (optical / SAR / unverified) with a click-through to the cached image.

## Configuration

| Variable | Default | Effect |
|---|---|---|
| `WTB_FACILITY_VERIFIER_VISUAL` | `0` | Master gate (optical + SAR) |
| `WTB_CLAUDE_VLM_MODEL` | `claude-sonnet-4-6` | Vision model for optical detection |
| `WTB_SENTINEL_CASSETTE_DIR` | unset | Override the cassette directory (CI / tests) |

## Tests

- [tests/test_facility_verifier.py](../../tests/test_facility_verifier.py) — general flow.
- [tests/test_facility_verifier_step9.py](../../tests/test_facility_verifier_step9.py) — Sentinel-2 + Claude Vision integration.
- [tests/test_sar_verifier.py](../../tests/test_sar_verifier.py) — SAR fallback.
- [tests/test_sentinel_fetcher.py](../../tests/test_sentinel_fetcher.py) — STAC fetch + cassette mode.
- [tests/test_vlm_detector.py](../../tests/test_vlm_detector.py) — vision prompt + structured output parsing.

## See Also

- [Agentic Intelligence](agentic-intelligence.md)
- SiteScout Implementation Phases — Phase 9
- Phase 9 sign-off
- Research Roadmap — Item 4.1
- [Capabilities §1.5 — External Data Integration](capabilities.md#15-data-ingestion--business-context)
