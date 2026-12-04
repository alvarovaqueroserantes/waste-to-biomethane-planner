/**
 * INFINRG · Phase 5 Slice 13 — refactor-gate middleware
 *
 * When `NEXT_PUBLIC_INFINRG_REFACTOR=0` (default), rewrites the canonical
 * routes (`/`, `/site/*`, `/runs/*`, `/portfolio`) to their `/legacy/*`
 * counterparts so the old screens render at the canonical URLs.
 *
 * When `NEXT_PUBLIC_INFINRG_REFACTOR=1`, the rewrite is skipped — the new
 * INFINRG screens render at canonical paths, and `/legacy/*` paths
 * remain directly reachable for parity testing.
 *
 * Slice 14 removes this file and deletes the `/legacy/*` tree.
 */
import { NextResponse, type NextRequest } from 'next/server';

const REFACTOR_ON = process.env.NEXT_PUBLIC_INFINRG_REFACTOR === '1';

export function middleware(req: NextRequest) {
  if (REFACTOR_ON) return NextResponse.next();

  const { pathname } = req.nextUrl;

  // Don't rewrite legacy paths back into themselves
  if (pathname.startsWith('/legacy')) return NextResponse.next();
  // Don't rewrite API routes
  if (pathname.startsWith('/api')) return NextResponse.next();
  // Don't rewrite static assets
  if (pathname.startsWith('/_next')) return NextResponse.next();

  let target: string | null = null;
  if (pathname === '/') target = '/legacy';
  else if (pathname === '/site' || pathname.startsWith('/site/')) target = `/legacy${pathname}`;
  else if (pathname === '/runs' || pathname.startsWith('/runs/')) target = `/legacy${pathname}`;
  else if (pathname === '/portfolio') target = '/legacy/portfolio';

  if (!target) return NextResponse.next();
  const url = req.nextUrl.clone();
  url.pathname = target;
  return NextResponse.rewrite(url);
}

export const config = {
  matcher: ['/', '/site/:path*', '/runs/:path*', '/portfolio'],
};
