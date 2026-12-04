'use client';

/**
 * Mission Control (M5) — Throughput panel.
 *
 * Coverage + volume KPIs for the swarm: cycles, regions covered, desks run,
 * KG size, plus continent chips. Defensive against null/empty.
 */
import { Activity, Globe2 } from 'lucide-react';
import { Card, CardKicker } from '@/components/ui-v2/Card';
import { Chip } from '@/components/ui-v2/Chip';
import { StatusPill } from '@/components/ui-v2/StatusPill';
import { Skeleton } from '@/components/ui-v2/Skeleton';
import type { SwarmThroughput } from '@/lib/api/swarm';
import { cn } from '@/lib/utils';

function fmtNum(v?: number | null): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return v.toLocaleString('en-US');
}

function KPI({ label, value, loading }: { label: string; value: React.ReactNode; loading?: boolean }) {
  return (
    <div className="min-w-0">
      <CardKicker>{label}</CardKicker>
      {loading ? (
        <Skeleton className="mt-1 h-7 w-16" />
      ) : (
        <p className="mt-0.5 truncate font-display text-title-sm tabular-nums-strict text-text-primary">
          {value}
        </p>
      )}
    </div>
  );
}

export interface ThroughputPanelProps {
  throughput: SwarmThroughput | null | undefined;
  loading?: boolean;
  /** Reached the backend but telemetry is unavailable. */
  unavailable?: boolean;
  className?: string;
}

export function ThroughputPanel({
  throughput,
  loading,
  unavailable,
  className,
}: ThroughputPanelProps) {
  const firstLoad = loading && !throughput;
  const continents = throughput?.continentsCovered ?? [];

  return (
    <Card variant="flat" padding="none" className={cn('overflow-hidden', className)}>
      <header className="flex items-center justify-between gap-3 border-b border-border-subtle px-4 py-3">
        <div className="flex items-center gap-2">
          <Activity size={16} strokeWidth={1.5} className="text-brand-green-700" />
          <p className="text-body-sm font-medium text-text-primary">Throughput</p>
        </div>
        {unavailable ? (
          <StatusPill variant="provider-down" size="sm">
            UNAVAILABLE
          </StatusPill>
        ) : null}
      </header>

      {!throughput && !firstLoad ? (
        <div className="px-4 py-8 text-center">
          <p className="text-body-sm text-text-muted">No throughput telemetry available.</p>
        </div>
      ) : (
        <div className="space-y-4 p-4">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <KPI label="Cycles" value={fmtNum(throughput?.cycleCount)} loading={firstLoad} />
            <KPI label="Regions" value={fmtNum(throughput?.regionsCovered)} loading={firstLoad} />
            <KPI label="Desks run" value={fmtNum(throughput?.desksRun)} loading={firstLoad} />
            <KPI label="KG entities" value={fmtNum(throughput?.kgEntities)} loading={firstLoad} />
          </div>

          <div>
            <div className="flex items-center gap-1.5">
              <Globe2 size={13} strokeWidth={1.5} aria-hidden="true" className="text-text-muted" />
              <CardKicker>Continents covered</CardKicker>
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {firstLoad ? (
                <Skeleton className="h-6 w-16 rounded-sm" />
              ) : continents.length > 0 ? (
                continents.map((c) => (
                  <Chip key={c} variant="neutral" size="sm">
                    {c}
                  </Chip>
                ))
              ) : (
                <span className="text-body-sm text-text-muted">—</span>
              )}
            </div>
          </div>
        </div>
      )}
    </Card>
  );
}
