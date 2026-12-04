import { describe, it, expect } from 'vitest';

import {
  validateSchemaVersion,
  KNOWN_SCHEMA_VERSIONS,
  MINIMUM_SUPPORTED_SCHEMA_VERSION,
} from '@/lib/schemaVersion';

describe('validateSchemaVersion()', () => {
  it('accepts a known current version', () => {
    const r = validateSchemaVersion({ schema_version: '3.0.0' }, 'unit');
    expect(r.accepted).toBe(true);
    expect(r.observed).toBe('3.0.0');
  });

  it('accepts (with a reason) when schema_version is missing — legacy producer', () => {
    const r = validateSchemaVersion({}, 'unit');
    expect(r.accepted).toBe(true);
    expect(r.observed).toBeNull();
    expect(r.reason).toMatch(/missing/i);
  });

  it('treats non-object payloads as missing rather than throwing', () => {
    expect(validateSchemaVersion(null, 'unit').accepted).toBe(true);
    expect(validateSchemaVersion('x', 'unit').observed).toBeNull();
  });

  it('rejects versions below the documented floor', () => {
    const r = validateSchemaVersion({ schema_version: '1.0.0' }, 'unit');
    expect(r.accepted).toBe(false);
    if (!r.accepted) {
      expect(r.reason).toContain(MINIMUM_SUPPORTED_SCHEMA_VERSION);
    }
  });

  it('rejects unknown versions and surfaces the known set', () => {
    const r = validateSchemaVersion({ schema_version: '9.9.9' }, 'unit');
    expect(r.accepted).toBe(false);
    if (!r.accepted) {
      expect(r.knownVersions).toEqual(KNOWN_SCHEMA_VERSIONS);
    }
  });

  it('keeps the floor inside the known-version set', () => {
    expect(KNOWN_SCHEMA_VERSIONS).toContain(MINIMUM_SUPPORTED_SCHEMA_VERSION);
    expect(KNOWN_SCHEMA_VERSIONS).toContain('3.0.0');
  });
});
