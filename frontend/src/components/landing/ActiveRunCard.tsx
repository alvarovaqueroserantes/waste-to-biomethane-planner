'use client';

/**
 * INFINRG · Phase 5 Slice 6 — ActiveRunCard
 *
 * Top-right card on `/`. Renders the most-recent PROCEED run if any in
 * the last 7 days, otherwise the latest run. Empty state per Phase 3 §B.3.
 */
import Link from 'next/link';
import { ChevronRight, Sparkles } from 'lucide-react';
import { Card, CardKicker, CardTitle, CardFooter } from '@/components/ui-v2/Card';
import { Button } from '@/components/ui-v2/Button';
import { StatusPill } from '@/components/ui-v2/StatusPill';
import type { RunSummary } from '@/lib/api/runs';

function pickActive(runs: RunSummary[]): RunSummary | null {
  if (!runs.length) return null;
  const SEVEN_DAYS = 7 * 24 * 60 * 60 * 1000;
  const now = Date.now();
  const recentProceed = runs.find((r) => {
    const ts = Date.parse(r.createdAt || '');
    return r.status?.toUpperCase() === 'PROCEED' && Number.isFinite(ts) && now - ts < SEVEN_DAYS;
  });
  return recentProceed ?? runs[0];
}

function verdictVariant(status?: string | null) {
  const s = status?.toUpperCase();
  if (s === 'PROCEED' || s === 'COMPLETED' || s === 'COMPLETE') return 'verdict-proceed' as const;
  if (s === 'HALT' || s === 'FAILED' || s === 'ERROR') return 'verdict-halt' as const;
  if (s === 'CONDITIONAL') return 'verdict-conditional' as const;
  return 'run-active' as const;
}

export function ActiveRunCard({
  runs,
  loading,
}: {
  runs: RunSummary[];
  loading?: boolean;
}) {
  const active = pickActive(runs);

  if (loading) {
    return (
      <Card variant="raised" padding="lg" className="min-h-[180px] animate-pulse">
        <CardKicker>Active run</CardKicker>
        <div className="mt-3 h-6 w-3/5 rounded-md bg-stone-200" />
        <div className="mt-2 h-3 w-1/2 rounded-md bg-stone-200" />
      </Card>
    );
  }

  if (!active) {
    return (
      <Card variant="flat" padding="lg" className="min-h-[180px]">
        <CardKicker>Active run</CardKicker>
        <CardTitle className="mt-3">No run yet.</CardTitle>
        <p className="mt-2 text-body-sm text-text-muted">
          Drop a Maps URL or pick a scenario to begin.
        </p>
        <CardFooter>
          <Button asChild size="sm" variant="ghost" iconRight={<ChevronRight size={14} />}>
            <Link href="/site">Open Decision Room</Link>
          </Button>
        </CardFooter>
      </Card>
    );
  }

  return (
    <Card variant="raised" padding="lg" className="min-h-[180px]">
      <div className="flex items-center justify-between gap-3">
        <CardKicker>Active run</CardKicker>
        <Sparkles size={14} strokeWidth={1.5} className="text-brand-green-500" />
      </div>
      <p className="mt-3 font-mono text-mono-md text-text-secondary">{active.runRef}</p>
      <div className="mt-3 flex items-center gap-2">
        <StatusPill variant={verdictVariant(active.status)} size="md">
          {active.status?.toUpperCase() ?? 'PENDING'}
        </StatusPill>
        {active.anchorLabel ? (
          <span className="text-caption-sm text-text-muted">{active.anchorLabel}</span>
        ) : null}
      </div>
      <CardFooter>
        <Button asChild size="sm" variant="primary" iconRight={<ChevronRight size={14} />}>
          <Link href={`/site?runRef=${encodeURIComponent(active.runRef)}`}>Open Decision Room</Link>
        </Button>
      </CardFooter>
    </Card>
  );
}
