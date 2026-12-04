#!/usr/bin/env bash
# Resume Phase 1 from an existing approved_candidate_registry.json
# (skips Phase 0 — used when Overpass causes Phase 1 to die)
set -euo pipefail

cd "$(dirname "$0")/.."

set -a
source .env
set +a

export WTB_REQUIRE_APPROVED_REGISTRY=1
export WTB_CIRCUIT_BREAKER_DISABLE=0
export WTB_ENABLE_MONTE_CARLO=1
export WTB_MONTE_CARLO_SIMULATIONS=1000
export WTB_SITESCOUT_ALLOW_INVENTORY_FALLBACK=1
export WTB_SITESCOUT_ALLOW_LLM_SCORING=1
export WTB_SITESCOUT_MAX_CANDIDATES=200
export WTB_SITESCOUT_QUALIFY_WORKERS=6
export WTB_SITESCOUT_QUERY_WORKERS=4
export WTB_SITESCOUT_WEB_EVIDENCE_MAX_WORKERS=4
export WTB_SITESCOUT_VERIFY_TOP_N=20
export WTB_SITESCOUT_TIER_SCHEDULE_KM="25,50,75,100"
export WTB_SITESCOUT_POLYGLOT_LANGUAGES="en,ms,zh"
export WTB_BRAVE_SNIPPETS_PER_CANDIDATE=5
export WTB_BORDER_LATITUDE=1.45
export WTB_DISABLE_LEGACY_MIRROR=1

export WTB_SITESCOUT_TRIAGE_FALLBACK_MODEL=gpt-4.1-nano
export WTB_SITESCOUT_QUALIFY_FALLBACK_MODEL=gpt-4.1-nano
export WTB_SITESCOUT_GRAPHRAG_FALLBACK_MODEL=gpt-4.1-nano
export WTB_SITESCOUT_POLYGLOT_FALLBACK_MODEL=gpt-4.1-nano
export WTB_OPENAI_MODEL=gpt-4.1-nano

export WTB_HTTP_USER_AGENT="wtb-spatial/1.0 (deliverable4)"

ANCHOR_LAT="$1"
ANCHOR_LON="$2"
CITY_LABEL="$3"
ANCHOR_LABEL="$4"
LOG_NAME="$5"
REGISTRY_PATH="$6"
# Optional positional args (post-W19):
#   $7 — ANCHOR_POI_ID  (empty = skip)
#   $8 — DEPLOYMENT_MANIFEST (empty = skip)
ANCHOR_POI_ID="${7:-}"
DEPLOYMENT_MANIFEST="${8:-}"

mkdir -p logs/deliverable4

echo "=== RESUMING Phase 1 for: ${ANCHOR_LABEL} ==="
echo "    registry: ${REGISTRY_PATH}"
echo "    anchor_poi_id: ${ANCHOR_POI_ID:-<none>}"
echo "    deployment_manifest: ${DEPLOYMENT_MANIFEST:-<none>}"
echo "    started: $(date -u +%Y-%m-%dT%H:%M:%SZ)"

EXTRA_ARGS=()
if [[ -n "${ANCHOR_POI_ID}" ]]; then
    EXTRA_ARGS+=(--anchor-poi-id "${ANCHOR_POI_ID}")
fi
if [[ -n "${DEPLOYMENT_MANIFEST}" ]]; then
    EXTRA_ARGS+=(--deployment-manifest "${DEPLOYMENT_MANIFEST}")
fi

.venv/bin/python -m src.pipeline_orchestrator \
    --anchor-site "${ANCHOR_LAT},${ANCHOR_LON}" \
    --anchor-label "${ANCHOR_LABEL}" \
    --city "${CITY_LABEL}" \
    --anchor-radius-km 100 \
    --approval-mode auto_approve_all \
    --use-approved-registry "${REGISTRY_PATH}" \
    "${EXTRA_ARGS[@]}" \
    2>&1 | tee "logs/deliverable4/${LOG_NAME}"

echo "=== Finished resume: ${ANCHOR_LABEL} ==="
echo "    finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
