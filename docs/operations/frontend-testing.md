# Frontend Tests (TD-007)

Two-layer test infrastructure:

## Unit tests — Vitest + Testing Library

Location: `frontend/tests/unit/`

```bash
npm run test              # one-shot
npm run test:watch        # auto-rerun on save
npm run test:coverage     # produces text + json-summary coverage
```

- `jsdom` environment, `@testing-library/jest-dom` matchers auto-loaded.
- Path alias `@` → `src/` matches production imports.
- Seed coverage targets the highest-regression-risk libs:
  - `transformers/coordinate-guard.test.ts` — WGS84 guard (drops corrupt UTM-meter lat/lon before Deck.gl).
  - `transformers/financial.test.ts` — financial projection contract (CAPEX/OPEX/ROI/DCF/stochastic bands).
  - `transformers/synthesize-arcs.test.ts` — map-arc synthesis (nearest-neighbor under 80 km + port arcs).

## E2E tests — Playwright

Location: `frontend/tests/e2e/`

```bash
npm run test:e2e:install  # one-time: install chromium binary (~150 MB)
npm run test:e2e          # run the suite (auto-spawns dev server on :3077)
```

Environment overrides:
- `WTB_E2E_PORT` — default `3077`.
- `WTB_E2E_BASE_URL` — full URL override (skip the auto-spawn webServer in CI).
- `WTB_E2E_SKIP_WEBSERVER=1` — assume the server is already running.

Seed E2E (`global-oracle-smoke.spec.ts`) protects:
- The Global Oracle landing page renders.
- `/site` (canonical anchored-run UI) is reachable.
- `/api/dashboard` (BFF entry) returns valid JSON.

## CI hookup

`npm run test` (unit) is the fast pre-merge gate. `npm run test:e2e` is the
slower post-merge / nightly gate — it requires a Chromium install and a
running dev server (or a pre-deployed preview URL via `WTB_E2E_BASE_URL`).
