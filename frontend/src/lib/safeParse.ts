/**
 * Boundary coercion helpers (D-046).
 *
 * The dashboard transformers consume untyped (`any`) JSON from the FastAPI BFF.
 * A `?? 0` fallback only catches null/undefined — a present-but-non-numeric
 * field (a string, "N/A", an object) slips through and surfaces as a silent
 * `NaN` KPI. `num()` coerces safely and RECORDS when a present value could not
 * be parsed, so the corruption is observable instead of silent. It never throws.
 */
let _coercionWarnings = 0;

export function num(value: unknown, fallback = 0): number {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : fallback;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  if (value !== null && value !== undefined) {
    _coercionWarnings += 1;
    if (typeof console !== 'undefined') {
      console.warn('[transform] non-numeric value coerced to fallback:', value);
    }
  }
  return fallback;
}

/** Test/diagnostic hook: how many present-but-uncoercible values were seen. */
export function getCoercionWarningCount(): number {
  return _coercionWarnings;
}
