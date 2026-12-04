import { describe, it, expect } from 'vitest';

import { num, getCoercionWarningCount } from '@/lib/safeParse';

describe('num()', () => {
  it('returns finite numbers unchanged', () => {
    expect(num(42)).toBe(42);
    expect(num(0)).toBe(0);
    expect(num(-3.5)).toBe(-3.5);
  });

  it('parses numeric strings (trimmed)', () => {
    expect(num('3.14')).toBeCloseTo(3.14);
    expect(num('  10 ')).toBe(10);
  });

  it('falls back for null/undefined WITHOUT recording corruption', () => {
    const before = getCoercionWarningCount();
    expect(num(null)).toBe(0);
    expect(num(undefined)).toBe(0);
    expect(num(null, 7)).toBe(7);
    // null/undefined are expected absences, not silent corruption → no warning.
    expect(getCoercionWarningCount()).toBe(before);
  });

  it('falls back AND records a warning for present-but-uncoercible values', () => {
    const before = getCoercionWarningCount();
    expect(num('not-a-number')).toBe(0);
    expect(num({}, 5)).toBe(5);
    expect(getCoercionWarningCount()).toBe(before + 2);
  });

  it('rejects non-finite numbers', () => {
    expect(num(NaN)).toBe(0);
    expect(num(Infinity, 1)).toBe(1);
  });
});
