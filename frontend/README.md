# Biomethane Planner — Frontend

Next.js 15 App Router cockpit (React 19). This file is intentionally minimal: the frontend documentation is [`docs/technical/frontend.md`](../docs/technical/frontend.md) and the test guidance is [`docs/operations/frontend-testing.md`](../docs/operations/frontend-testing.md). Both are verified by the repository's doc-reference gate. Plans, design briefs and other dated records about the cockpit belong in `alvarovaqueroserantes/docs-vault`, not in this package — see [Documentation Standards](../docs/contributing/documentation-standards.md).

## Minimum dev commands

```bash
npm install
npm run dev -- --port 3077    # dev server on 3077 by convention (plain `npm run dev` uses the Next.js default, 3000)
npm run build
npm run lint
npm test                       # vitest unit tests
npm run test:e2e               # playwright (requires `npm run test:e2e:install` once)
```

For everything else — environment variables, BFF routes, state management, design tokens, the site-v2 shell, the Portfolio Cockpit, SSE hooks — read [docs/technical/frontend.md](../docs/technical/frontend.md).
