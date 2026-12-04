'use client';

import { Activity, ChevronDown, CircleDot, MapPin, RefreshCw } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { RunSummary } from '@/lib/api/runs';

interface RunSwitcherProps {
  runs: RunSummary[];
  activeRunRef: string | null;
  onSelectRun: (runRef: string | null) => void;
  onRefresh: () => void;
  loading?: boolean;
}

function shortRef(runRef: string): string {
  return runRef.split('-').pop() ?? runRef;
}

function statusDot(status?: string | null): string {
  const normalized = String(status ?? '').toLowerCase();
  if (['completed', 'ready', 'ok'].includes(normalized)) return 'bg-emerald-500';
  if (['running', 'in_progress', 'queued'].includes(normalized)) return 'bg-sky-500 animate-pulse';
  if (['failed', 'error'].includes(normalized)) return 'bg-rose-500';
  if (['draft_discovery', 'pending'].includes(normalized)) return 'bg-amber-500';
  return 'bg-slate-300';
}

export function RunSwitcher({ runs, activeRunRef, onSelectRun, onRefresh, loading }: RunSwitcherProps) {
  const activeRun = runs.find((run) => run.runRef === activeRunRef) ?? null;

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4 shadow-sm">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 dark:bg-slate-700 text-white">
              <Activity className="h-4 w-4" />
            </div>
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Active Run Control</p>
              <h1 className="truncate text-xl font-black tracking-tight text-slate-950 dark:text-slate-100">
                {activeRun?.anchorLabel || activeRunRef || 'New Fixed-Plant Analysis'}
              </h1>
            </div>
          </div>
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative min-w-[280px]">
            <select
              value={activeRunRef ?? ''}
              onChange={(event) => onSelectRun(event.target.value || null)}
              className="h-11 w-full appearance-none rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 pr-9 text-sm font-semibold text-slate-900 dark:text-slate-100 outline-none transition focus:border-slate-400 dark:focus:border-slate-500"
            >
              <option value="">No run selected</option>
              {runs.map((run) => (
                <option key={run.runRef} value={run.runRef}>
                  {shortRef(run.runRef)} · {run.status.replace(/_/g, ' ')} · {run.anchorLabel || run.mode || 'run'}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-3 top-3.5 h-4 w-4 text-slate-400 dark:text-slate-500" />
          </div>
          <button
            onClick={onRefresh}
            className="inline-flex h-11 items-center justify-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-4 text-xs font-black uppercase tracking-widest text-slate-600 dark:text-slate-400 transition hover:border-slate-300 dark:hover:border-slate-600 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <RefreshCw className={cn('h-3.5 w-3.5', loading && 'animate-spin')} />
            Refresh
          </button>
        </div>
      </div>

      <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <RunMeta label="Run" value={activeRunRef ? shortRef(activeRunRef) : 'None'} mono />
        <RunMeta label="Status" value={activeRun?.status?.replace(/_/g, ' ') ?? 'No active run'} dot={statusDot(activeRun?.status)} />
        <RunMeta label="Mode" value={activeRun?.mode?.replace(/_/g, ' ') ?? 'anchored single site'} />
        <RunMeta label="Anchor" value={activeRun?.anchorLabel || 'Coordinates not attached'} icon={<MapPin className="h-3 w-3" />} />
      </div>
    </section>
  );
}

function RunMeta({ label, value, dot, mono, icon }: { label: string; value: string; dot?: string; mono?: boolean; icon?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5">
      <p className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</p>
      <div className="mt-1 flex items-center gap-2">
        {dot ? <CircleDot className={cn('h-3 w-3 rounded-full text-transparent', dot)} /> : icon}
        <p className={cn('truncate text-xs font-bold capitalize text-slate-900 dark:text-slate-100', mono && 'font-mono normal-case')}>{value}</p>
      </div>
    </div>
  );
}
