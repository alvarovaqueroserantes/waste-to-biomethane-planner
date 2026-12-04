#!/usr/bin/env bash
# Deliverable-4 runner — applies sweet-spot envelope on top of .env
# Anthropic is throttled to 2026-06-01; OpenAI fallback forced to gpt-4.1-nano
# to avoid the gpt-4.1-mini TPM saturation that killed the 2026-05-22T07:54 run.
set -euo pipefail

cd "$(dirname "$0")/.."

# Load base .env
set -a
source .env
set +a

# Brief envelope (operator-supplied, MAX_CANDIDATES reduced to sweet spot)
export WTB_REQUIRE_APPROVED_REGISTRY=1
export WTB_CIRCUIT_BREAKER_DISABLE=0
export WTB_ENABLE_MONTE_CARLO=1
export WTB_MONTE_CARLO_SIMULATIONS=1000
export WTB_SITESCOUT_ALLOW_INVENTORY_FALLBACK=1
export WTB_SITESCOUT_ALLOW_LLM_SCORING=1
export WTB_SITESCOUT_MAX_CANDIDATES=200
# Concurrency reduced further (6→4) on 2026-05-25 — we now fire 6 categories
# instead of 2, so the per-minute LLM-token burst is ~3× larger. Workers=4
# stays under the OpenAI gpt-4.1-nano 200K TPM cap across all sub-stages.
export WTB_SITESCOUT_QUALIFY_WORKERS=4
export WTB_SITESCOUT_QUERY_WORKERS=4
export WTB_SITESCOUT_WEB_EVIDENCE_MAX_WORKERS=4

# G5 — enable the 6 categories Client asked for (POME + poultry + the 4 new
# feedstock classes). The corpus YAMLs in config/discovery_keywords/ already
# define synonyms × 5 languages and the tonnage_factors block per category.
export WTB_DISCOVERY_CATEGORIES="pome,poultry,food_waste,municipal_organic,agro_industrial,horeca_basin"
export WTB_SITESCOUT_VERIFY_TOP_N=20
export WTB_SITESCOUT_TIER_SCHEDULE_KM="25,50,75,100"
export WTB_SITESCOUT_POLYGLOT_LANGUAGES="en,ms,zh"
export WTB_BRAVE_SNIPPETS_PER_CANDIDATE=5
export WTB_BORDER_LATITUDE=1.45
export WTB_DISABLE_LEGACY_MIRROR=1

# Force OpenAI fallback to nano on every SiteScout sub-stage to avoid TPM saturation
export WTB_SITESCOUT_TRIAGE_FALLBACK_MODEL=gpt-4.1-nano
export WTB_SITESCOUT_QUALIFY_FALLBACK_MODEL=gpt-4.1-nano
export WTB_SITESCOUT_GRAPHRAG_FALLBACK_MODEL=gpt-4.1-nano
export WTB_SITESCOUT_POLYGLOT_FALLBACK_MODEL=gpt-4.1-nano
export WTB_OPENAI_MODEL=gpt-4.1-nano

# Pin OSRM/Overpass user-agent so Overpass doesn't 406 us
export WTB_HTTP_USER_AGENT="wtb-spatial/1.0 (deliverable4)"

# ── H1 / H2 / H3 — research-grounded SiteScout enhancements ──────────────────
# H1: CRAG + FLARE + LongRAG evidence enrichment (default ON).
export WTB_H1_EVIDENCE_ENRICHMENT="${WTB_H1_EVIDENCE_ENRICHMENT:-true}"
export WTB_H1_ACTIVE_RESEARCH="${WTB_H1_ACTIVE_RESEARCH:-true}"
export WTB_H1_PDF_EXTRACT="${WTB_H1_PDF_EXTRACT:-true}"
export WTB_PDF_FETCH_MAX_PER_CANDIDATE="${WTB_PDF_FETCH_MAX_PER_CANDIDATE:-2}"

# H2.A: Multi-registry fan-out (BODYB + BODYA + BODYC + BODYD + AGENCYS).
export WTB_H2_REGISTRY_FANOUT="${WTB_H2_REGISTRY_FANOUT:-true}"
# H2.B: Persistent entity capacity KG — seed-on-load + persist.
export WTB_H2_KG_SEED_ON_LOAD="${WTB_H2_KG_SEED_ON_LOAD:-true}"
export WTB_H2_KG_PERSIST="${WTB_H2_KG_PERSIST:-true}"

# H3.A: Sentinel-2 mill-footprint size proxy. Opt-in.
export WTB_H3_SENTINEL_SIZE_PROXY="${WTB_H3_SENTINEL_SIZE_PROXY:-false}"
# H3.B: ReAct loop for residual candidates. Opt-in.
export WTB_H3_REACT_LOOP="${WTB_H3_REACT_LOOP:-false}"

ANCHOR_LAT="$1"
ANCHOR_LON="$2"
CITY_LABEL="$3"
ANCHOR_LABEL="$4"
LOG_NAME="$5"
# Optional positional args (post-W19):
#   $6 — ANCHOR_POI_ID  (candidate_id to pin via --anchor-poi-id; empty = skip)
#   $7 — DEPLOYMENT_MANIFEST  (path to a YAML under config/deployments/; empty = skip)
ANCHOR_POI_ID="${6:-}"
DEPLOYMENT_MANIFEST="${7:-}"

mkdir -p logs/deliverable4

echo "=== Starting run: ${ANCHOR_LABEL} (${ANCHOR_LAT},${ANCHOR_LON}) ==="
echo "    log: logs/deliverable4/${LOG_NAME}"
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
    "${EXTRA_ARGS[@]}" \
    2>&1 | tee "logs/deliverable4/${LOG_NAME}"

echo "=== Finished run: ${ANCHOR_LABEL} ==="
echo "    finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
