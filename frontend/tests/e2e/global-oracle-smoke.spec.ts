/**
 * TD-007 — Playwright smoke test for the Global Oracle landing page.
 *
 * Goal: prove the dev server boots, the React tree renders, the
 * navigation works, and the API route is reachable. This is the
 * smallest meaningful E2E test that protects against catastrophic
 * regressions (build errors, broken routing, API route hangs) without
 * depending on backend artifacts.
 *
 * Critical workflows that this seed protects:
 *   • The cold-start "no active run" landing page renders.
 *   • The `/site` route is reachable (the canonical anchored-run UI).
 *   • The `/api/dashboard` route returns valid JSON (the BFF entry).
 *
 * Future E2E targets (deferred to follow-up PRs):
 *   • Full tribunal trigger flow (`/site` → submit → tribunal section).
 *   • Field feedback submission round-trip.
 *   • SiteScout SSE stream consumption.
 */
import { expect, test } from '@playwright/test';

test.describe('Global Oracle landing', () => {
  test('renders the WTB command portrait', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveTitle(/WTB|Spatial|Intelligence/i);
    await expect(
      page.getByRole('heading', { name: /Industrial AI command portrait/i }),
    ).toBeVisible();
  });

  test('exposes the four capability tiles', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByText(/Discovery/i)).toBeVisible();
    await expect(page.getByText(/Optimization/i)).toBeVisible();
    await expect(page.getByText(/Agents/i).first()).toBeVisible();
    await expect(page.getByText(/Artifacts/i)).toBeVisible();
  });
});

test.describe('Routing health', () => {
  test('`/site` route is reachable', async ({ page }) => {
    const response = await page.goto('/site');
    expect(response?.status() ?? 0).toBeLessThan(500);
  });
});

test.describe('BFF API health', () => {
  test('dashboard API route returns JSON', async ({ request }) => {
    const response = await request.get('/api/dashboard');
    expect(response.status()).toBeLessThan(500);
    // The route may return 200 with an `empty` status when no run exists —
    // we only care that the BFF is reachable and produces valid JSON.
    const ct = response.headers()['content-type'] ?? '';
    expect(ct).toMatch(/application\/json/);
  });
});
