"""Claude-Vision facility detector (Roadmap 4.1 — Step 9).

Replaces the offline-default `_OfflineVLMDetector` in `facility_verifier.py`
with a real visual-language-model classifier. The detector takes one
`SatelliteImage` plus the candidate metadata, asks Claude to inspect the
true-color thumbnail, and returns a `VLMDetection` shaped to the documented
contract (`satellite_match ∈ {likely_present, uncertain, absent}` +
optional footprint area + confidence + reasons).

Design choices
--------------
- **Offline-by-default safe**: when `build_vlm_model()` cannot construct
  (no API key, no provider) the detector falls back to `uncertain` with a
  diagnostic note rather than raising. This mirrors the `_OfflineVLMDetector`
  semantics so the verifier's `verification_method=offline_default` invariant
  still holds.

- **Structured output**: the prompt asks Claude to emit a single JSON
  object with documented keys. Parsing is defensive — unparseable
  responses produce `uncertain`, never `likely_present` (we never invent
  positive evidence on a malformed response).

- **Cassette mode**: when `WTB_VLM_CASSETTE_DIR` is set, the detector
  reads its response from `<cassette_dir>/<image_id>.json` instead of
  invoking the LLM. CI uses this for deterministic tests.

- **Feature flag**: `WTB_FACILITY_VERIFIER_VISUAL=1` opts in to the
  Claude-Vision path. When unset, the verifier keeps using the offline
  default detector — same behaviour as before this step.

Reference: docs-vault:docs/08-knowledge/wtb/improvement-plan/2026-05-18_research-roadmap.md §4.1.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage

from src.agentic_layer.claude_provider import cached_system_message
from src.agentic_layer.services.facility_verifier import (
    ALL_SATELLITE_MATCH_LABELS,
    SATELLITE_MATCH_ABSENT,
    SATELLITE_MATCH_LIKELY_PRESENT,
    SATELLITE_MATCH_UNCERTAIN,
    SatelliteImage,
    VLMDetection,
    VLMDetector,
)

logger = logging.getLogger(__name__)


# Per-feedstock-category prompts. Palm-oil mills, poultry farms and food
# processors have visually distinct signatures from above; the detector
# leans on this when the candidate row carries a category.
_CATEGORY_HINTS: dict[str, str] = {
    "pome": (
        "Palm oil mills are large industrial complexes with multiple long "
        "warehouse-style buildings, a distinctive cluster of effluent ponds "
        "(brown / dark squares), and a network of access roads. Loading bays "
        "for fruit trucks are typical."
    ),
    "poultry": (
        "Poultry farms feature long narrow rectangular sheds arranged in "
        "parallel rows, often light-roofed, with feed silos at one end. "
        "Buildings are typically 100–200m long and 10–20m wide."
    ),
    "food_waste": (
        "Food-processing plants are mid-to-large industrial buildings with "
        "loading bays, refrigerated truck access, and outdoor product-handling "
        "areas. They often sit on a paved industrial estate."
    ),
    "dairy": (
        "Dairy plants combine processing buildings with cold-chain storage. "
        "Look for round silo-like tanks (milk silos), refrigerated truck "
        "bays, and clean light-roofed processing buildings."
    ),
    "slaughterhouse": (
        "Slaughterhouses / meat plants have a livestock unloading zone, "
        "large covered processing building, refrigerated truck bays, and "
        "wastewater handling infrastructure (clarifier ponds, septic tanks)."
    ),
}


VLM_SYSTEM_PROMPT = """\
You are a remote-sensing analyst inspecting a Sentinel-2 true-color image
(approximately 10m resolution) of a specific (latitude, longitude) point.

Your job is to determine whether an industrial facility consistent with the
described candidate type appears at the centre of the image. The candidate
metadata is provided. The expected visual signature for the feedstock
category is also provided.

Return EXACTLY ONE JSON object with the following keys:

  - "satellite_match": one of "likely_present" | "uncertain" | "absent"
  - "confidence": float in [0.0, 1.0]
  - "detected_footprint_m2": number (estimated total footprint of the
                              facility complex, or null if no facility is
                              visible) — order-of-magnitude estimate is OK
  - "reasons": short sentence (≤200 chars) summarising what you saw
  - "detected_features": list of short tokens you used as evidence
                         (e.g. ["effluent_pond", "long_warehouse",
                          "fruit_truck_bay"])

Decision rules:
  - "likely_present" requires AT LEAST TWO visual signatures matching the
    category, AND the structures must be at the centre of the image.
  - "absent" requires CLEAR evidence the location is empty / forest /
    residential / open water. Do not return "absent" if cloud cover or
    haze obscures the scene.
  - "uncertain" is the safe default: cloud-covered, partial occlusion,
    ambiguous structures, single weak signature, or anything you can't
    cleanly classify.

NEVER fabricate features. NEVER claim "likely_present" on a single weak
signature. If in doubt, return "uncertain" — the downstream verifier
treats that as "did not contribute positive evidence" rather than as a
false positive.
"""


def _resolve_cassette_dir() -> Path | None:
    raw = os.getenv("WTB_VLM_CASSETTE_DIR")
    if not raw or not raw.strip():
        return None
    path = Path(raw.strip()).expanduser()
    if not path.exists() or not path.is_dir():
        logger.warning(
            "WTB_VLM_CASSETTE_DIR=%s does not exist; cassette mode disabled.", path,
        )
        return None
    return path


def visual_feature_flag_enabled() -> bool:
    """Roadmap 4.1 — `WTB_FACILITY_VERIFIER_VISUAL=1` opts in to Claude Vision.

    Truthy values: 1 | true | yes | on (case-insensitive). Anything else
    keeps the offline-default detector in place.
    """
    raw = os.getenv("WTB_FACILITY_VERIFIER_VISUAL", "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _parse_vlm_response(content: str) -> dict[str, Any]:
    """Defensive JSON parse — robust extraction + observable failure (D-022).

    Returns {} when nothing parseable is found (recorded as a counted parse
    failure). The caller coerces that into the documented `uncertain` outcome.
    """
    from src.runtime.llm_json import loud_extract_json

    parsed = loud_extract_json(content, expect=dict, context="vlm_detector")
    return parsed if isinstance(parsed, dict) else {}


def _coerce_detection(payload: dict[str, Any]) -> VLMDetection:
    """Translate the parsed JSON payload into a documented `VLMDetection`.

    Unknown / malformed labels are coerced to `uncertain` — the verifier
    treats that as "no positive evidence" rather than as a false positive.
    """
    label = str(payload.get("satellite_match", "")).strip().lower()
    if label not in ALL_SATELLITE_MATCH_LABELS:
        label = SATELLITE_MATCH_UNCERTAIN

    try:
        confidence = float(payload.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    footprint_raw = payload.get("detected_footprint_m2")
    footprint: float | None
    try:
        footprint = float(footprint_raw) if footprint_raw is not None else None
        if footprint is not None and footprint < 0:
            footprint = None
    except (TypeError, ValueError):
        footprint = None

    reasons = str(payload.get("reasons") or "")[:240]
    features = payload.get("detected_features") or []
    if isinstance(features, list) and features:
        # Append the first 5 features to the notes for audit-trail purposes
        tail = ", ".join(str(f) for f in features[:5])
        notes = f"{reasons} | features: {tail}" if reasons else f"features: {tail}"
    else:
        notes = reasons

    return VLMDetection(
        satellite_match=label,
        detected_footprint_m2=footprint,
        confidence=confidence,
        notes=notes[:240],
    )


class _CassetteVLMDetector:
    """Reads responses from `<WTB_VLM_CASSETTE_DIR>/<image_id>.json`.

    The cassette file contains the raw JSON payload Claude would have
    returned. This lets CI test the Step-9 wiring end-to-end without
    paying for vision-model calls.
    """

    name = "claude_vision_cassette"

    def __init__(self, cassette_dir: Path) -> None:
        self._cassette_dir = Path(cassette_dir)

    def detect(self, *, image: SatelliteImage, candidate: dict[str, Any]) -> VLMDetection:
        path = self._cassette_dir / f"{image.image_id}.json"
        if not path.exists():
            return VLMDetection(
                satellite_match=SATELLITE_MATCH_UNCERTAIN,
                detected_footprint_m2=None,
                confidence=0.0,
                notes=f"cassette miss for image_id={image.image_id}",
            )
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return VLMDetection(
                satellite_match=SATELLITE_MATCH_UNCERTAIN,
                detected_footprint_m2=None,
                confidence=0.0,
                notes=f"cassette read error: {type(exc).__name__}: {exc}",
            )
        return _coerce_detection(payload if isinstance(payload, dict) else {})


class ClaudeVisionVLMDetector:
    """Live Claude-Vision detector — used when `WTB_FACILITY_VERIFIER_VISUAL=1`.

    Conforms to `VLMDetector` Protocol. Lazy-loads `build_vlm_model()`
    so test environments without API keys never trigger the import path.
    """

    name = "claude_vision"

    def __init__(self) -> None:
        self._llm: Any | None = None
        self._init_error: str | None = None

    def _ensure_llm(self) -> Any | None:
        if self._llm is not None or self._init_error is not None:
            return self._llm
        try:
            from src.agentic_layer.claude_provider import build_vlm_model

            self._llm = build_vlm_model(temperature=0.0)
        except Exception as exc:  # noqa: BLE001 — defensive
            self._init_error = f"{type(exc).__name__}: {exc}"
            logger.warning(
                "ClaudeVisionVLMDetector: build_vlm_model unavailable (%s). "
                "Facility verifier will report 'uncertain'.",
                self._init_error,
            )
        return self._llm

    def detect(self, *, image: SatelliteImage, candidate: dict[str, Any]) -> VLMDetection:
        llm = self._ensure_llm()
        if llm is None or not image.thumbnail_url:
            return VLMDetection(
                satellite_match=SATELLITE_MATCH_UNCERTAIN,
                detected_footprint_m2=None,
                confidence=0.0,
                notes=(
                    "VLM unavailable" if llm is None
                    else "no thumbnail URL on image"
                ),
            )

        category = str(candidate.get("category") or candidate.get("feedstock_category") or "").strip().lower()
        category_hint = _CATEGORY_HINTS.get(category, "No category-specific signature available.")
        candidate_label = str(candidate.get("name") or candidate.get("canonical_name") or candidate.get("location_label") or "")
        # Prompt caching: the rubric (`VLM_SYSTEM_PROMPT`) is identical
        # across every candidate in a run AND across runs. We send it as
        # a cached system message; the dynamic per-candidate fields go in
        # the user message alongside the image. The Sentinel-2 detector
        # fires once per candidate (~75 calls per discovery run) — every
        # call after the first is a cache hit.
        candidate_user_text = (
            f"Candidate label: {candidate_label or '<unknown>'}\n"
            f"Feedstock category: {category or 'unknown'}\n"
            f"Captured at: {image.captured_at.isoformat() if isinstance(image.captured_at, datetime) else 'unknown'}\n\n"
            f"Expected visual signature: {category_hint}"
        )
        messages = [
            cached_system_message(VLM_SYSTEM_PROMPT),
            HumanMessage(content=[
                {"type": "text", "text": candidate_user_text},
                {"type": "image_url", "image_url": {"url": image.thumbnail_url}},
            ]),
        ]

        try:
            from src.runtime.llm_telemetry import llm_context

            with llm_context(role="vlm"):
                response = llm.invoke(messages)
            content = getattr(response, "content", str(response))
        except Exception as exc:  # noqa: BLE001 — defensive
            logger.warning("ClaudeVisionVLMDetector invoke failed: %s", exc)
            return VLMDetection(
                satellite_match=SATELLITE_MATCH_UNCERTAIN,
                detected_footprint_m2=None,
                confidence=0.0,
                notes=f"VLM invoke error: {type(exc).__name__}: {exc}",
            )

        payload = _parse_vlm_response(str(content))
        if not payload:
            return VLMDetection(
                satellite_match=SATELLITE_MATCH_UNCERTAIN,
                detected_footprint_m2=None,
                confidence=0.0,
                notes="VLM returned unparseable response",
            )
        return _coerce_detection(payload)


def build_default_vlm_detector() -> VLMDetector | None:
    """Roadmap 4.1 — pick the detector based on env config.

    Resolution rules:
      • `WTB_VLM_CASSETTE_DIR` set + directory exists → cassette detector
        (CI deterministic mode)
      • `WTB_FACILITY_VERIFIER_VISUAL=1` (any truthy) → live Claude Vision
      • Anything else → None (caller keeps the offline-default detector)
    """
    cassette_dir = _resolve_cassette_dir()
    if cassette_dir is not None:
        logger.info(
            "ClaudeVisionVLMDetector: cassette mode active (%s). No LLM calls.",
            cassette_dir,
        )
        return _CassetteVLMDetector(cassette_dir)
    if visual_feature_flag_enabled():
        logger.info(
            "ClaudeVisionVLMDetector: live Claude Vision active "
            "(WTB_FACILITY_VERIFIER_VISUAL=1)."
        )
        return ClaudeVisionVLMDetector()
    return None


__all__ = (
    "ClaudeVisionVLMDetector",
    "VLM_SYSTEM_PROMPT",
    "build_default_vlm_detector",
    "visual_feature_flag_enabled",
    "_CassetteVLMDetector",
    "_coerce_detection",
    "_parse_vlm_response",
    "_resolve_cassette_dir",
)
