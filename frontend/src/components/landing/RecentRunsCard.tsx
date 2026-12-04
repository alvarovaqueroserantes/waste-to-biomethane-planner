'use client';

/**
 * INFINRG · Phase 5 Slice 6 — RecentRunsCard
 *
 * 5 most-recent runs after the active one. Click → /site?runRef.
 */
import Link from 'next/link';
import { Card, CardKicker, CardTitle, CardFooter } from '@/components/ui-v2/Card';
import { Button } from '@/components/ui-v2/Button';
import { StatusPill } from '@/components/ui-v2/StatusPill';
import type { RunSummary } from '@/lib/api/runs';

function verdictVariant(status?: string | null) {
  const s = status?.toUpperCase();
  if (s === 'PROCEED' || s === 'COMPLETED') return 'verdict-proceed' as const;
  if (s === 'HALT' || s === 'FAILED') return 'verdict-halt' as const;
  if (s === 'CONDITIONAL') return 'verdict-conditional' as const;
  return 'run-active' as const;
}

export function RecentRunsCard({
  runs,
  loading,
  skip = 1,
  limit = 5,
}: {
  runs: RunSummary[];
  loading?: boolean;
  skip?: number;
  limit?: number;
}) {
  const slice = runs.slice(skip, skip + limit);

  if (loading) {
    return (
      <Card variant="flat" padding="lg" className="animate-pulse">
        <CardKicker>Recent runs</CardKicker>
        {Array.from({ length: 3 }, (_, i) => (
          <div key={i} className="mt-3 h-4 w-2/3 rounded-md bg-stone-200" />
        ))}
      </Card>
    );
  }

  if (slice.length === 0) {
    return (
      <Card variant="flat" padding="lg">
        <CardKicker>Recent runs</CardKicker>
        <CardTitle className="mt-3">Stream is quiet.</CardTitle>
        <p className="mt-2 text-body-sm text-text-muted">Past runs appear here.</p>
      </Card>
    );
  }

  return (
    <Card variant="flat" padding="lg">
      <CardKicker>Recent runs</CardKicker>
      <ul role="list" className="mt-3 flex flex-col">
        {slice.map((r) => (
          <li
            key={r.runRef}
            role="listitem"
            className="-mx-2 rounded-md transition-colors duration-micro hover:bg-stone-100"
          >
            <Link
              href={`/site?runRef=${encodeURIComponent(r.runRef)}`}
              className="flex items-center justify-between gap-3 px-2 py-2"
            >
              <span className="truncate font-mono text-mono-sm text-text-secondary">
                {r.runRef}
              </span>
              <StatusPill variant={verdictVariant(r.status)} size="sm" dot>
                {(r.status ?? '?').toUpperCase()}
              </StatusPill>
            </Link>
          </li>
        ))}
      </ul>
      <CardFooter>
        <Button asChild size="sm" variant="ghost">
          <Link href="/runs">See all runs</Link>
        </Button>
      </CardFooter>
    </Card>
  );
}
