/**
 * Phase 13 (G-24) — consumer-side `schema_version` validation for the
 * Decision Room frontend.
 *
 * Mirrors the Python validator at
 * `src/agentic_layer/services/schema_version_validator.py`. Any change to
 * `KNOWN_SCHEMA_VERSIONS` here must be made in lockstep with the Python
 * counterpart and the §15 Registry Changelog in
 * docs/architecture/registry-schema-changelog.md.
 *
 * Reference: docs-vault:docs/08-knowledge/wtb/improvement-plan/2026-05-09_sitescout-improvement-plan.md §8 G-24,
 *            docs-vault:docs/08-knowledge/wtb/improvement-plan/2026-05-09_sitescout-implementation-phases.md §16.
 */

export const KNOWN_SCHEMA_VERSIONS: readonly string[] = [
  '2.0.0', // Phase 1
  '2.0.1', // Phase 2
  '2.0.2', // Phase 3
  '2.0.3', // Phase 4
  '2.1.0', // Phase 6
  '2.1.1', // Phase 7
  '2.1.2', // Phase 9
  '2.2.0', // Phase 11
  '3.0.0', // Phase 14 — verification block + verification_telemetry
];

export const MINIMUM_SUPPORTED_SCHEMA_VERSION = '2.0.0';

export type SchemaVersionStatus =
  | { accepted: true; observed: string | null; source: string; reason?: string }
  | {
      accepted: false;
      observed: string | null;
      source: string;
      reason: string;
      knownVersions: readonly string[];
    };

function parseSemver(value: string): [number, number, number] | null {
  const parts = value.split('.');
  if (parts.length !== 3) return null;
  const out: number[] = [];
  for (const part of parts) {
    const n = Number(part);
    if (!Number.isFinite(n) || !Number.isInteger(n)) return null;
    out.push(n);
  }
  return [out[0], out[1], out[2]];
}

function isVersionBelowFloor(observed: string): boolean {
  const a = parseSemver(observed);
  const f = parseSemver(MINIMUM_SUPPORTED_SCHEMA_VERSION);
  if (!a || !f) return false;
  for (let i = 0; i < 3; i += 1) {
    if (a[i] < f[i]) return true;
    if (a[i] > f[i]) return false;
  }
  return false;
}

function extractSchemaVersion(payload: unknown): string | null {
  if (!payload || typeof payload !== 'object') return null;
  const raw = (payload as Record<string, unknown>).schema_version;
  if (raw === null || raw === undefined) return null;
  if (typeof raw === 'string') {
    const trimmed = raw.trim();
    return trimmed.length > 0 ? trimmed : null;
  }
  // Defensive — coerce non-string (legacy producers occasionally emitted
  // ints) to string.
  return String(raw).trim() || null;
}

/**
 * Non-throwing validator. Mirrors Python's `validate_schema_version`:
 *
 *   • Missing `schema_version` → accepted with a `reason` (legacy
 *     producer); downstream renderers may still degrade.
 *   • Below the floor → rejected.
 *   • Unknown version → rejected.
 *
 * Use this in transformer code where a refusal must be communicated to
 * the UI (banner / empty state) rather than thrown.
 */
export function validateSchemaVersion(
  payload: unknown,
  source: string,
): SchemaVersionStatus {
  const observed = extractSchemaVersion(payload);
  if (observed === null) {
    return {
      accepted: true,
      observed: null,
      source,
      reason:
        'schema_version missing — legacy producer; downstream renderers may degrade.',
    };
  }
  if (isVersionBelowFloor(observed)) {
    return {
      accepted: false,
      observed,
      source,
      reason: `observed ${observed} is below the documented floor ${MINIMUM_SUPPORTED_SCHEMA_VERSION}; producer is too old.`,
      knownVersions: KNOWN_SCHEMA_VERSIONS,
    };
  }
  if (!KNOWN_SCHEMA_VERSIONS.includes(observed)) {
    return {
      accepted: false,
      observed,
      source,
      reason: `observed ${observed} is not in KNOWN_SCHEMA_VERSIONS; the consumer build does not understand the new shape.`,
      knownVersions: KNOWN_SCHEMA_VERSIONS,
    };
  }
  return { accepted: true, observed, source };
}
