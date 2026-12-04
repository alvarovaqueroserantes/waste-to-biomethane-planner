/**
 * Single source of truth for feedstock → brand color across the /swarm
 * surface, so the Map (SwarmMap) and the Graph (SwarmGraphPanel) render
 * identical legends and node/marker fills.
 *
 * Extracted verbatim from the original SwarmMap palette — do not diverge.
 */

/** Feedstock → marker/node color. Falls back to stone-500 for unknown. */
export const FEEDSTOCK_COLOR: Record<string, string> = {
  pome: '#76BC21', // brand green
  poultry: '#F59E0B', // signal conditional (amber)
  food_waste: '#5B6CFF', // signal info (indigo)
  other_waste: '#E11D48', // signal halt (rose)
};

/** Color for feedstock categories not in the explicit palette. */
export const FEEDSTOCK_FALLBACK = '#78716C'; // stone-500

/** Resolve a feedstock category to its color (fallback-safe). */
export function feedstockColor(feedstock: string | null | undefined): string {
  if (!feedstock) return FEEDSTOCK_FALLBACK;
  return FEEDSTOCK_COLOR[feedstock] ?? FEEDSTOCK_FALLBACK;
}
