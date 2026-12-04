/**
 * Run A — `lib/swarm/predicates` centralized predicate presentation.
 *
 * SwarmGraphPanel and KgForceGraph previously each carried their own copy of the
 * four predicate colors; both now import from here. These tests pin the exact
 * brand colors (so the Map/Graph/Assistant legends never silently diverge) and
 * the fallback behavior for unknown predicates.
 */
import { describe, expect, it } from 'vitest';
import { KG_PREDICATES, KG_PREDICATE_LABEL } from '@/lib/api/kg';
import {
  PREDICATE_COLOR,
  PREDICATE_FALLBACK,
  PREDICATE_LABEL,
  PREDICATE_ORDER,
  predicateColor,
  predicateLabel,
} from '@/lib/swarm/predicates';

describe('predicate colors', () => {
  it('defines the exact brand color for each canonical predicate', () => {
    expect(PREDICATE_COLOR.COMPETES_FOR_FEEDSTOCK_WITH).toBe('#E11D48');
    expect(PREDICATE_COLOR.SHARES_LOGISTICS_CORRIDOR_WITH).toBe('#5B6CFF');
    expect(PREDICATE_COLOR.POTENTIAL_FEEDSTOCK_BUYER_OF).toBe('#76BC21');
    expect(PREDICATE_COLOR.DOWNSTREAM_OF).toBe('#F59E0B');
  });

  it('covers every canonical predicate', () => {
    for (const p of KG_PREDICATES) {
      expect(PREDICATE_COLOR[p]).toMatch(/^#[0-9A-Fa-f]{6}$/);
    }
  });

  it('falls back to the neutral color for unknown / nullish predicates', () => {
    expect(predicateColor('SOMETHING_ELSE')).toBe(PREDICATE_FALLBACK);
    expect(predicateColor(null)).toBe(PREDICATE_FALLBACK);
    expect(predicateColor(undefined)).toBe(PREDICATE_FALLBACK);
    expect(predicateColor('DOWNSTREAM_OF')).toBe('#F59E0B');
  });
});

describe('predicate labels + order', () => {
  it('re-exports the canonical labels + order from the API contract', () => {
    expect(PREDICATE_LABEL).toBe(KG_PREDICATE_LABEL);
    expect(PREDICATE_ORDER).toBe(KG_PREDICATES);
  });

  it('resolves a human label, falling back to the raw token', () => {
    expect(predicateLabel('DOWNSTREAM_OF')).toBe('Downstream of');
    expect(predicateLabel('UNKNOWN_PREDICATE')).toBe('UNKNOWN_PREDICATE');
  });
});
