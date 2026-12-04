'use client';

import { Bot, CheckCircle2, Clock, Loader2 } from 'lucide-react';
import type { RunTrace } from '@/lib/api/runs';
import type { JobEvent } from '@/lib/api/jobs';
import type { SemanticAuditResponse } from '@/lib/api/site';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { useStageHistory, type StageHistoryMap } from '@/hooks/useStageHistory';
import { cn } from '@/lib/utils';

export function AgenticTracePanel({
  trace,
  events,
  audit,
  dashboard,
  loading,
  phase,
}: {
  trace: RunTrace | null;
  events: JobEvent[];
  audit: SemanticAuditResponse | null;
  dashboard: SiteDashboardResponse | null;
  loading?: boolean;
  phase?: string;
}) {
  const stages = trace?.stages ?? dashboard?.runTrace?.stages ?? [];
  const isRunning = events.length > 0;
  const isPhaseActive = phase && phase !== 'idle';
  const { history: stageHistory } = useStageHistory(5);

  void audit; // surfaced in TribunalDecisionPanel

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">

      {/* Stage timeline */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden">
        <div className="border-b border-slate-100 dark:border-slate-700 px-4 py-3">
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Stage Timeline</p>
          <p className="mt-0.5 text-xs font-semibold text-slate-700 dark:text-slate-300">
            {loading ? 'Loading telemetry' : trace?.currentStage || dashboard?.runTrace?.currentStage || (isPhaseActive ? `${phase} initializing…` : 'No active run')}
          </p>
        </div>

        {stages.length > 0 || isPhaseActive ? (
          <div className="divide-y divide-slate-100 dark:divide-slate-700/50 max-h-64 overflow-y-auto">
            {isPhaseActive && stages.length === 0 && (
              <div className="flex items-center gap-3 px-4 py-3">
                <span className="h-2 w-2 flex-shrink-0 rounded-full bg-sky-500 animate-pulse" />
                <p className="text-xs font-semibold text-sky-700 dark:text-sky-400">Pipeline executing — stage telemetry will appear shortly</p>
              </div>
            )}
            {stages.map((stage) => (
              <div key={stage.stageId} className="flex items-center gap-3 px-4 py-2.5">
                <span className={cn(
                  'h-2 w-2 flex-shrink-0 rounded-full',
                  ['completed', 'ok'].includes(stage.status)           ? 'bg-emerald-500' :
                  ['running', 'in_progress'].includes(stage.status)    ? 'bg-sky-500 animate-pulse' :
                  ['failed', 'error'].includes(stage.status)           ? 'bg-rose-500' : 'bg-slate-300 dark:bg-slate-600',
                )} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-bold text-slate-900 dark:text-slate-100">{stage.label}</p>
                  <p className="text-[10px] text-slate-400 dark:text-slate-500">
                    {stage.status.replace(/_/g, ' ')}
                    {stage.durationSeconds != null ? ` · ${stage.durationSeconds.toFixed(1)}s` : ''}
                  </p>
                </div>
                <StatusDot status={stage.status} />
                <StageDurationSparkline stageId={stage.stageId} history={stageHistory} />
              </div>
            ))}
          </div>
        ) : (
          <EmptyBox
            icon={loading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Clock className="h-5 w-5" />}
            text={loading ? 'Loading stage telemetry…' : 'Stage telemetry appears when a run executes.'}
          />
        )}
      </div>

      {/* Live job events */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden">
        <div className="border-b border-slate-100 dark:border-slate-700 px-4 py-3">
          <div className="flex items-center justify-between">
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Job Events</p>
            {(isRunning || isPhaseActive) && (
              <span className="flex items-center gap-1.5 rounded-full bg-sky-50 dark:bg-sky-900/20 px-2 py-0.5 text-[9px] font-black uppercase tracking-widest text-sky-700 dark:text-sky-400">
                <span className="h-1.5 w-1.5 rounded-full bg-sky-500 animate-ping" />
                {isRunning ? 'Live' : 'Running'}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs font-semibold text-slate-700 dark:text-slate-300">
            {events.length > 0 ? `${events.length} event${events.length !== 1 ? 's' : ''} received` : isPhaseActive ? 'Background process running — polling for updates' : 'No active job'}
          </p>
        </div>

        {events.length > 0 ? (
          <div className="max-h-64 overflow-auto bg-slate-950 p-4 font-mono text-[11px] leading-5 text-emerald-300">
            {events.map((event, index) => (
              <p key={event.eventId || index}>
                <span className="text-slate-500">[{String(index).padStart(2, '0')}]</span>{' '}
                <span className="font-bold uppercase text-white">{event.eventType || 'event'}</span>{' '}
                {event.message}
              </p>
            ))}
          </div>
        ) : isPhaseActive ? (
          <div className="max-h-64 overflow-auto bg-slate-950 p-4 font-mono text-[11px] leading-5">
            <p className="flex items-center gap-2 text-sky-400">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-sky-400 animate-ping" />
              Pipeline process active. Events stream here when using the academy worker backend.
            </p>
            <p className="mt-2 text-slate-500">For local subprocess runs, stage telemetry updates every 3 seconds in the Stage Timeline panel.</p>
          </div>
        ) : (
          <EmptyBox
            icon={<Bot className="h-5 w-5" />}
            text="Live SSE events appear here when a job is running. Start a workflow step to activate."
          />
        )}
      </div>

      {/* Run summary row (when done and stages available) */}
      {!isRunning && stages.length > 0 && (
        <div className="lg:col-span-2 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <SummaryCard
            label="Stages Run"
            value={String(stages.length)}
            icon={<CheckCircle2 className="h-4 w-4 text-emerald-500" />}
          />
          <SummaryCard
            label="Completed"
            value={String(stages.filter((s) => ['completed', 'ok'].includes(s.status)).length)}
            icon={<CheckCircle2 className="h-4 w-4 text-emerald-500" />}
          />
          <SummaryCard
            label="Total Duration"
            value={`${stages.reduce((a, s) => a + (s.durationSeconds ?? 0), 0).toFixed(1)}s`}
            icon={<Clock className="h-4 w-4 text-slate-400" />}
          />
          <SummaryCard
            label="Current Stage"
            value={trace?.currentStage || dashboard?.runTrace?.currentStage || '—'}
            icon={<Bot className="h-4 w-4 text-slate-400" />}
          />
        </div>
      )}
    </div>
  );
}

function StatusDot({ status }: { status: string }) {
  if (['completed', 'ok'].includes(status)) {
    return <CheckCircle2 className="h-3.5 w-3.5 flex-shrink-0 text-emerald-500" />;
  }
  return null;
}

function SummaryCard({ label, value, icon }: { label: string; value: string; icon: React.ReactNode }) {
  return (
    <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-3">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-slate-300 dark:text-slate-600">{icon}</span>
        <p className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</p>
      </div>
      <p className="truncate text-sm font-black text-slate-900 dark:text-slate-100">{value}</p>
    </div>
  );
}

function EmptyBox({ icon, text }: { icon: React.ReactNode; text: string }) {
  return (
    <div className="flex items-center gap-3 px-4 py-8 text-xs text-slate-400 dark:text-slate-500">
      <span className="text-slate-300 dark:text-slate-600">{icon}</span>
      {text}
    </div>
  );
}

function StageDurationSparkline({ stageId, history }: { stageId: string; history: StageHistoryMap }) {
  const entries = history[stageId];
  if (!entries || entries.length < 2) return null;

  const durations = entries.map((e) => e.durationSeconds);
  const min = Math.min(...durations);
  const max = Math.max(...durations);
  const range = max - min || 1;
  const W = 48; const H = 16;
  const pts = durations.map((d, i) => {
    const x = (i / (durations.length - 1)) * W;
    const y = H - ((d - min) / range) * (H - 2) - 1;
    return `${x},${y}`;
  });
  const trending = durations[durations.length - 1] > durations[0];

  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="flex-shrink-0 opacity-60">
      <polyline
        points={pts.join(' ')}
        fill="none"
        stroke={trending ? '#f43f5e' : '#10b981'}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
