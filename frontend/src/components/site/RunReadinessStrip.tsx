'use client';

import { AlertTriangle, CheckCircle2, Cpu, Database, Network, Shield } from 'lucide-react';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { cn } from '@/lib/utils';

interface RunReadinessStripProps {
  dashboard: SiteDashboardResponse | null;
  coordsValid: boolean;
  runAligned: boolean;
  providerStatus?: string | null;
}

export function RunReadinessStrip({ dashboard, coordsValid, runAligned, providerStatus }: RunReadinessStripProps) {
  const quality = dashboard?.qualitySignals;
  const items = [
    {
      label: 'Coordinates',
      value: coordsValid ? 'Valid' : 'Required',
      ok: coordsValid,
      icon: Network,
    },
    {
      label: 'Run Alignment',
      value: !dashboard ? 'No run' : runAligned ? 'Matched' : 'Different site',
      ok: Boolean(dashboard && runAligned),
      icon: Shield,
    },
    {
      label: 'Discovery',
      value: quality ? `${Math.round(quality.discoveryConfidence * 100)}%` : dashboard?.discovery.status || 'Pending',
      ok: Boolean(quality ? quality.discoveryConfidence >= 0.5 : dashboard?.discovery.status),
      icon: Database,
    },
    {
      label: 'Provider',
      value: providerStatus || dashboard?.provenance.externalMapsProvider || 'Checking',
      ok: !String(providerStatus || '').toLowerCase().includes('error'),
      icon: Cpu,
    },
  ];

  return (
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {items.map(({ label, value, ok, icon: Icon }) => (
        <div key={label} className="flex items-center gap-3 rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-4 py-3 shadow-sm dark:shadow-slate-900/50">
          <div className={cn('flex h-9 w-9 items-center justify-center rounded-xl', ok ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-600 dark:text-emerald-400' : 'bg-amber-50 dark:bg-amber-900/20 text-amber-600 dark:text-amber-400')}>
            {ok ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
          </div>
          <div className="min-w-0">
            <p className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</p>
            <p className="truncate text-xs font-bold text-slate-900 dark:text-slate-100">{value}</p>
          </div>
          <Icon className="ml-auto h-4 w-4 text-slate-200 dark:text-slate-700" />
        </div>
      ))}
    </section>
  );
}
