/**
 * TD-014 — pin the legacy-route redirect contract.
 *
 * The four pre-`/site` route shells (`/cockpit`, `/chat`, `/tribunal`,
 * `/region_a-mill`) live in `next.config.mjs` as permanent (308) redirects
 * to `/site`. This test asserts that every legacy entry point still
 * exists and that the wildcard `/:path*` variants are also present, so
 * a bookmarked `/cockpit/sub/page` keeps resolving.
 *
 * If somebody removes a legacy route entirely (instead of just removing
 * the shim), this test will fire and the change can be reviewed
 * explicitly.
 */
import { describe, expect, it } from 'vitest';

interface RedirectEntry {
  source: string;
  destination: string;
  permanent: boolean;
}

// Importing the ESM next.config.mjs in a Vitest run requires loading it
// at runtime via a dynamic import (Next.js itself does the same thing).
async function loadRedirects(): Promise<RedirectEntry[]> {
  // The repo root sits two levels up from this test file.
  const cfg = await import('../../../next.config.mjs');
  const fn = (cfg.default as { redirects?: () => Promise<RedirectEntry[]> }).redirects;
  if (typeof fn !== 'function') {
    throw new Error('next.config.mjs is missing the `redirects()` export');
  }
  return await fn();
}

describe('next.config.mjs legacy redirects', () => {
  it('redirects every documented legacy route to /site', async () => {
    const redirects = await loadRedirects();
    const expectedSources = [
      '/cockpit',
      '/chat',
      '/tribunal',
      '/region_a-mill',
    ];
    for (const source of expectedSources) {
      const entry = redirects.find((r) => r.source === source);
      expect(entry, `Missing redirect for ${source}`).toBeDefined();
      expect(entry!.destination).toBe('/site');
      expect(entry!.permanent).toBe(true);
    }
  });

  it('also handles wildcard subpaths for each legacy route', async () => {
    const redirects = await loadRedirects();
    const wildcards = [
      '/cockpit/:path*',
      '/chat/:path*',
      '/tribunal/:path*',
      '/region_a-mill/:path*',
    ];
    for (const source of wildcards) {
      const entry = redirects.find((r) => r.source === source);
      expect(entry, `Missing wildcard redirect for ${source}`).toBeDefined();
      expect(entry!.destination).toBe('/site');
      expect(entry!.permanent).toBe(true);
    }
  });
});
