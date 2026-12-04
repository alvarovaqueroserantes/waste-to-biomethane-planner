/**
 * Single source of truth for KG edge-predicate presentation (color + label)
 * across the /swarm surface.
 *
 * Previously duplicated inline in `SwarmGraphPanel` and `KgForceGraph`; both
 * now import from here so the legend, the full Graph tab, and the Assistant
 * mini-graph render identical edge colors. The human labels live in
 * `lib/api/kg.ts` (`KG_PREDICATE_LABEL`) next to the canonical predicate list;
 * we re-export them here so callers have one import for everything predicate.
 */
import { KG_PREDICATES, KG_PREDICATE_LABEL } from '@/lib/api/kg';

/**
 * Predicate → edge color. Distinct, brand-adjacent, AA against white.
 *   • COMPETES …      rose   — rivalry
 *   • SHARES_LOGISTICS indigo — logistics
 *   • POTENTIAL_BUYER  green  — buyer (brand)
 *   • DOWNSTREAM       amber  — flow
 */
export const PREDICATE_COLOR: Record<string, string> = {
  COMPETES_FOR_FEEDSTOCK_WITH: '#E11D48',
  SHARES_LOGISTICS_CORRIDOR_WITH: '#5B6CFF',
  POTENTIAL_FEEDSTOCK_BUYER_OF: '#76BC21',
  DOWNSTREAM_OF: '#F59E0B',
};

/** Color for predicates outside the canonical four (stone-400). */
export const PREDICATE_FALLBACK = '#A8A29E';

/** Human label for a predicate (re-exported from the API contract module). */
export const PREDICATE_LABEL = KG_PREDICATE_LABEL;

/** Canonical, display-ordered predicate list (re-exported for one-import use). */
export const PREDICATE_ORDER = KG_PREDICATES;

/** Resolve a predicate to its edge color (fallback-safe). */
export function predicateColor(predicate: string | null | undefined): string {
  if (!predicate) return PREDICATE_FALLBACK;
  return PREDICATE_COLOR[predicate] ?? PREDICATE_FALLBACK;
}

/** Resolve a predicate to its human label (falls back to the raw token). */
export function predicateLabel(predicate: string): string {
  return PREDICATE_LABEL[predicate] ?? predicate;
}
