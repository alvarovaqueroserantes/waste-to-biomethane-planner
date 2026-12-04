/**
 * TD-007 — unit coverage for the WGS84 coordinate guard.
 *
 * The repo's known-limitation note: real data has corrupt UTM-meter
 * coordinates (e.g. lat=190194.73). Without this guard those silently
 * land in Deck.gl, distorting the map. This is a small but production-
 * critical function — exactly the kind of thing that should be locked
 * down by a unit test before any other regression-protection work.
 */
import { describe, it, expect } from 'vitest';
import { isValidWgs84 } from '@/lib/transformers';

describe('isValidWgs84', () => {
  it('accepts coordinates inside the Earth bounding box', () => {
    expect(isValidWgs84(0, 0)).toBe(true);
    expect(isValidWgs84(10.5, 20.5)).toBe(true);
    expect(isValidWgs84(-89.9, -179.9)).toBe(true);
    expect(isValidWgs84(89.9, 179.9)).toBe(true);
  });

  it('accepts coordinates exactly at the boundary', () => {
    expect(isValidWgs84(-90, -180)).toBe(true);
    expect(isValidWgs84(90, 180)).toBe(true);
  });

  it('rejects corrupt UTM-meter latitudes (production-observed regression)', () => {
    // From `docs-vault:docs/08-knowledge/wtb/report/2026-06-16_current-state.md`: poultry/port nodes had `lat=190194.73`.
    expect(isValidWgs84(190194.73, 20.65958)).toBe(false);
  });

  it('rejects out-of-range longitudes', () => {
    expect(isValidWgs84(0, 200)).toBe(false);
    expect(isValidWgs84(0, -200)).toBe(false);
  });

  it('rejects non-finite values', () => {
    expect(isValidWgs84(NaN, 0)).toBe(false);
    expect(isValidWgs84(0, NaN)).toBe(false);
    expect(isValidWgs84(Infinity, 0)).toBe(false);
    expect(isValidWgs84(0, -Infinity)).toBe(false);
  });

  it('rejects non-numeric inputs', () => {
    expect(isValidWgs84('1.0' as unknown, 103)).toBe(false);
    expect(isValidWgs84(1.0, null as unknown)).toBe(false);
    expect(isValidWgs84(undefined as unknown, 103)).toBe(false);
    expect(isValidWgs84({}, [])).toBe(false);
  });
});
