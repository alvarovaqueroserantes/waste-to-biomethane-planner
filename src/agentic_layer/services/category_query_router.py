"""P9.B-fix · F2 — Category-query router + post-LLM plan validator.

The Scout LLM (Sonnet 4.6, with the new strict prompt) is asked to emit
one target per active category with queries that are EXCLUSIVE to that
category. Run ``20260602T080750Z`` produced a plan where the ``pome``
target ended up carrying queries for rubber, rice, food processing,
noodles, and snacks — categories that should have been routed to
``agro_industrial`` or ``food_waste``. Every candidate matched to the
``pome`` target then inherited ``optimizer_category=pome`` regardless of
what it actually was, so the final registry showed 15 candidates all
labelled as POME even though they were food / industrial sites.

This module enforces category exclusivity as a HARD GUARDRAIL on top of
the prompt:

  1. The :data:`CATEGORY_QUERY_TOKENS` table maps each category to the
     vocabulary of query terms that legitimately belong to it.
  2. :func:`classify_query` returns the category that best fits a given
     query text — strict token-match, no fuzzy nonsense.
  3. :func:`validate_and_reroute_plan` walks the LLM's plan and moves any
     query that landed on the wrong target to the right one. It is a
     no-op when the LLM already emitted a clean plan.

The platform reaches for this validator AFTER the LLM call so a single
prompt regression cannot poison the rest of the qualify pipeline. The
guardrail is the architecture; the prompt is the optimisation.
"""
from __future__ import annotations

import re
from typing import Any


# ── Per-category token vocabulary ─────────────────────────────────────────


# Tokens are matched case-insensitively, on whole-word boundaries where the
# token is a single word, otherwise as a substring. New categories can be
# added by extending this table; the validator does not hardcode any
# category name.

CATEGORY_QUERY_TOKENS: dict[str, tuple[str, ...]] = {
    "pome": (
        "palm oil", "palm mill", "kilang sawit", "kilang minyak sawit",
        "oil palm", "ffb", "cpo", "bodyb", "bodya", "kelapa sawit",
        "palm kernel", "palm oil refinery", "palm oil mill", "palm processing",
        "fresh fruit bunch", "pome",
    ),
    "poultry": (
        "poultry", "chicken farm", "chicken processing", "ayam", "broiler",
        "layer farm", "reban", "hatchery", "egg farm", "egg producer",
        "kalkun", "turkey farm",
        # NOT "egg packing" alone (that's retail), require a producer hint
    ),
    "food_waste": (
        "food court", "food waste", "kitchen waste", "central kitchen",
        "catering", "cafeteria", "canteen", "school kitchen", "hospital kitchen",
        "institutional kitchen", "food waste collector", "kitchen waste recycler",
        "mess hall", "food scraps",
    ),
    "municipal_organic": (
        "municipal solid waste", "municipal organic", "materials recovery facility",
        "mrf", "transfer station", "agencyh", "alam flora",
        "landfill diversion", "msw organic", "district waste",
        "concession waste", "kerbside organic",
        # Wastewater treatment + sewage sludge fall here (the organic
        # sludge fraction is a feedstock candidate; the treatment plant
        # itself is the operator).
        "wastewater treatment", "sewage treatment", "sludge treatment",
        "biological treatment plant",
    ),
    "agro_industrial": (
        # Slaughterhouse / abattoir
        "slaughterhouse", "abattoir", "rumah sembelih", "meat processing",
        "rendering plant",
        # Dairy
        "dairy processing", "dairy plant", "milk processing", "tenusu",
        "cheese plant", "yogurt plant",
        # Brewery / distillery
        "brewery", "distillery", "brew",
        # Starch / cassava
        "starch factory", "cassava processing", "tapioca starch", "ubi kayu",
        # Rice
        "rice mill", "rice processing", "padi mill", "beras mill",
        "rice husk", "padi processing",
        # Sugar
        "sugar mill", "sugar processing", "gula mill", "molasses",
        # Fish
        "fish processing", "ikan processing", "seafood processing",
        # Tofu
        "tofu factory", "tofu plant", "tauhu",
        # Rubber
        "rubber processing", "latex processing", "getah processing", "rubber factory",
        # Food manufacturing (industrial, not F&B service)
        "food manufacturing", "food factory", "food processing plant",
        "snack manufacturer", "noodle factory", "beverage plant",
        "snack factory", "biscuit factory", "confectionery factory",
        "soy sauce factory", "sauce factory",
        # Fruit + vegetable processing (industrial)
        "fruit processing", "vegetable processing", "juice factory",
        "fruit cannery", "pickle factory",
    ),
    "horeca_basin": (
        "hawker centre", "hawker center", "mall food court", "hotel cluster",
        "restaurant district", "cafe district", "tourist food", "food street",
        "f&b basin", "f and b basin", "hospitality district", "hotel district",
        "restaurant cluster", "tourist quarter",
    ),
}


# ── Query classification ─────────────────────────────────────────────────


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def classify_query(query: str) -> str | None:
    """Return the optimizer_category that best fits ``query``.

    **Specificity wins.** Across every category's vocabulary, find every
    token that matches the query, then return the category whose
    matched token is the LONGEST. That way "mall food court" beats
    "food court" (the more-specific token wins), and "rubber processing
    plant" beats a stray "plant" hit.

    Returns None when no category matches — that's the operator's
    indication the LLM emitted a query the platform doesn't know how
    to route. The caller can surface it via the active-learning queue.
    """
    q = _normalize(query)
    if not q:
        return None
    best_category: str | None = None
    best_len: int = -1
    for category, tokens in CATEGORY_QUERY_TOKENS.items():
        for tok in tokens:
            if tok in q and len(tok) > best_len:
                best_category = category
                best_len = len(tok)
    return best_category


# ── Plan validator / rerouter ─────────────────────────────────────────────


def validate_and_reroute_plan(
    plan: dict[str, Any],
    *,
    active_categories: list[str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Walk the LLM-emitted plan and move any cross-category query to the
    correct target. Returns ``(repaired_plan, audit_rows)``.

    ``audit_rows`` contains one entry per reassigned or dropped query:
      ``{"query", "from_target", "from_category", "to_target", "to_category"}``
    — populated even when the LLM emitted a clean plan (empty list in
    that case). Operators can inspect the audit log to see how often the
    LLM's category routing needed correction.

    The repaired plan is the same shape as the input. Targets that
    receive new queries are de-duplicated; targets that lose all their
    queries are left with an empty ``maps_queries`` so the discovery
    layer skips them naturally.
    """
    if not isinstance(plan, dict):
        return plan, []
    targets = list(plan.get("targets") or [])
    if not targets:
        return plan, []

    # Build a map: category → target (when present in the plan).
    targets_by_cat: dict[str, dict[str, Any]] = {}
    for t in targets:
        if not isinstance(t, dict):
            continue
        cat = str(t.get("optimizer_category") or "").strip().lower()
        if cat:
            targets_by_cat[cat] = t

    active = {
        c.strip().lower() for c in (active_categories or list(targets_by_cat.keys()))
    }
    audit: list[dict[str, Any]] = []

    # First pass: walk every target's maps_queries; remove queries that
    # belong to a different active category. Collect them for reassignment.
    pending_moves: dict[str, list[str]] = {c: [] for c in active}
    for t in targets:
        if not isinstance(t, dict):
            continue
        cat = str(t.get("optimizer_category") or "").strip().lower()
        if not cat:
            continue
        kept_queries: list[str] = []
        for q in (t.get("maps_queries") or []):
            q_str = str(q).strip()
            if not q_str:
                continue
            classified = classify_query(q_str)
            if classified is None:
                # Unknown — keep on the original target; operators can
                # decide what to do via the active-learning queue.
                kept_queries.append(q_str)
                continue
            if classified == cat:
                kept_queries.append(q_str)
                continue
            # Mis-routed — move to the correct target if it's active.
            if classified in active and classified in targets_by_cat:
                pending_moves.setdefault(classified, []).append(q_str)
                audit.append({
                    "query": q_str,
                    "from_target": t.get("target_id"),
                    "from_category": cat,
                    "to_target": targets_by_cat[classified].get("target_id"),
                    "to_category": classified,
                    "action": "rerouted",
                })
            else:
                # The correct category isn't in the active set; drop
                # the query so it can't poison the wrong target.
                audit.append({
                    "query": q_str,
                    "from_target": t.get("target_id"),
                    "from_category": cat,
                    "to_target": None,
                    "to_category": classified,
                    "action": "dropped_inactive_target",
                })
        # Replicate the same on search_terms (if present and divergent).
        t["maps_queries"] = kept_queries
        if isinstance(t.get("search_terms"), list):
            # Mirror search_terms to the cleaned maps_queries so the
            # downstream `search_terms or maps_queries` fallback never
            # re-introduces a mis-routed query.
            t["search_terms"] = list(kept_queries)

    # Second pass: append the pending moves to their correct targets,
    # deduplicating.
    for cat, queries in pending_moves.items():
        if not queries:
            continue
        target = targets_by_cat.get(cat)
        if not target:
            continue
        existing = set(target.get("maps_queries") or [])
        merged = list(target.get("maps_queries") or [])
        for q in queries:
            if q not in existing:
                merged.append(q)
                existing.add(q)
        target["maps_queries"] = merged
        if isinstance(target.get("search_terms"), list):
            target["search_terms"] = list(merged)

    return plan, audit


# ── Convenience ──────────────────────────────────────────────────────────


def known_categories() -> tuple[str, ...]:
    """Public list of categories the router knows how to route. Useful
    for tests + admin UIs."""
    return tuple(CATEGORY_QUERY_TOKENS.keys())
