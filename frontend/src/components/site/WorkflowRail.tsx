'use client';

import { Brain, CheckCircle2, Loader2, Play, Search, ShieldCheck } from 'lucide-react';
import { cn } from '@/lib/utils';

export interface WorkflowAction {
  key: 'discovery' | 'review' | 'optimization' | 'tribunal';
  title: string;
  subtitle: string;
  status: 'idle' | 'ready' | 'running' | 'done' | 'blocked';
  disabledReason?: string | null;
  onClick: () => void;
}

const STEP_META: Record<WorkflowAction['key'], { icon: React.ElementType }> = {
  discovery:    { icon: Search },
  review:       { icon: ShieldCheck },
  optimization: { icon: Play },
  tribunal:     { icon: Brain },
};

const STATUS_COLORS: Record<string, { ring: string; bg: string; icon: string }> = {
  done:    { ring: 'border-emerald-400',                                  bg: 'bg-emerald-500',                                icon: 'text-white' },
  running: { ring: 'border-sky-400',                                      bg: 'bg-sky-500',                                    icon: 'text-white' },
  ready:   { ring: 'border-slate-900 dark:border-slate-500',              bg: 'bg-slate-900 dark:bg-slate-700',                icon: 'text-white' },
  blocked: { ring: 'border-slate-200 dark:border-slate-700',              bg: 'bg-slate-100 dark:bg-slate-800',                icon: 'text-slate-300 dark:text-slate-600' },
  idle:    { ring: 'border-slate-200 dark:border-slate-700',              bg: 'bg-white dark:bg-slate-900',                    icon: 'text-slate-400 dark:text-slate-500' },
};

const STATUS_CHIP: Record<string, string> = {
  done:    'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400',
  running: 'bg-sky-50 dark:bg-sky-900/20 text-sky-700 dark:text-sky-400',
  ready:   'bg-slate-900 dark:bg-slate-700 text-white',
  blocked: 'bg-slate-100 dark:bg-slate-800 text-slate-400 dark:text-slate-500',
  idle:    'bg-slate-100 dark:bg-slate-800 text-slate-400 dark:text-slate-500',
};

const STATUS_LABEL: Record<string, string> = {
  done: 'Complete', running: 'Running', ready: 'Ready', blocked: 'Blocked', idle: 'Idle',
};

export function WorkflowRail({
  actions,
  notice,
  progress,
  vertical = false,
}: {
  actions: WorkflowAction[];
  notice?: string | null;
  progress?: number;
  vertical?: boolean;
}) {
  if (vertical) return <VerticalRail actions={actions} notice={notice} progress={progress} />;
  return <HorizontalRail actions={actions} notice={notice} progress={progress} />;
}

// ─── Vertical Rail ────────────────────────────────────────────────────────────

function VerticalRail({ actions, notice, progress }: { actions: WorkflowAction[]; notice?: string | null; progress?: number }) {
  return (
    <div>
      <p className="mb-4 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Execution Workflow</p>
      <div className="relative">
        {actions.map((action, index) => {
          const Icon = STEP_META[action.key].icon;
          const colors = STATUS_COLORS[action.status] ?? STATUS_COLORS.idle;
          const isLast = index === actions.length - 1;
          const isRunning = action.status === 'running';
          const isDone = action.status === 'done';
          const isReady = action.status === 'ready' && !action.disabledReason;

          return (
            <div key={action.key} className="relative flex gap-3">
              {/* Vertical connector line */}
              {!isLast && (
                <div className="absolute left-[15px] top-8 bottom-0 w-px bg-slate-200 dark:bg-slate-700 overflow-hidden">
                  {isDone && <div className="w-full h-full bg-emerald-400 dark:bg-emerald-600" />}
                </div>
              )}

              {/* Icon node */}
              <div className={cn(
                'relative z-10 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-xl border-2 transition-all duration-200',
                colors.ring, colors.bg,
                isRunning && 'animate-pulse',
              )}>
                {isDone ? (
                  <CheckCircle2 className="h-4 w-4 text-white" />
                ) : isRunning ? (
                  <Loader2 className="h-4 w-4 animate-spin text-white" />
                ) : (
                  <Icon className={cn('h-4 w-4', colors.icon)} />
                )}
                <span className="absolute -right-1 -top-1 flex h-3.5 w-3.5 items-center justify-center rounded-full bg-slate-700 dark:bg-slate-600 text-[7px] font-black text-white">
                  {index + 1}
                </span>
              </div>

              {/* Content */}
              <div className={cn('min-w-0 flex-1', !isLast && 'pb-5')}>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className={cn(
                      'text-xs font-black leading-tight',
                      isDone    ? 'text-emerald-700 dark:text-emerald-400' :
                      isRunning ? 'text-sky-700 dark:text-sky-400' :
                      action.status === 'ready' ? 'text-slate-900 dark:text-slate-100' :
                                  'text-slate-400 dark:text-slate-500',
                    )}>
                      {action.title}
                    </p>
                    <p className="mt-0.5 text-[10px] leading-4 text-slate-400 dark:text-slate-500 line-clamp-2">
                      {action.disabledReason
                        ? action.disabledReason.split('.')[0]
                        : isRunning ? 'Running…'
                        : isDone    ? action.subtitle
                        : action.subtitle}
                    </p>
                  </div>
                  <span className={cn(
                    'flex-shrink-0 rounded-full px-2 py-0.5 text-[9px] font-black uppercase tracking-widest',
                    STATUS_CHIP[action.status] ?? STATUS_CHIP.idle,
                  )}>
                    {STATUS_LABEL[action.status] ?? action.status}
                  </span>
                </div>

                {isReady && (
                  <button
                    onClick={action.onClick}
                    className="mt-2 rounded-lg bg-slate-900 dark:bg-slate-700 px-3 py-1.5 text-[10px] font-black uppercase tracking-widest text-white transition hover:bg-slate-800 dark:hover:bg-slate-600 active:scale-95"
                  >
                    Run
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {progress != null && progress > 0 && progress < 100 && (
        <div className="mt-4">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Overall Progress</span>
            <span className="text-[10px] font-bold text-slate-600 dark:text-slate-400">{Math.round(progress)}%</span>
          </div>
          <div className="h-1 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
            <div className="h-full rounded-full bg-gradient-to-r from-sky-400 to-emerald-400 transition-all duration-500" style={{ width: `${progress}%` }} />
          </div>
        </div>
      )}

      {notice && (
        <div className="mt-3 rounded-xl border border-amber-200 dark:border-amber-800/30 bg-amber-50 dark:bg-amber-900/20 px-3 py-2.5 text-xs font-semibold text-amber-800 dark:text-amber-400">
          {notice}
        </div>
      )}
    </div>
  );
}

// ─── Horizontal Rail ──────────────────────────────────────────────────────────

function HorizontalRail({ actions, notice, progress }: { actions: WorkflowAction[]; notice?: string | null; progress?: number }) {
  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-5 pb-5 pt-4 shadow-sm">
      <div className="mb-5">
        <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Execution Workflow</p>
        <h2 className="mt-0.5 text-sm font-black text-slate-900 dark:text-slate-100">Discovery to investment verdict</h2>
      </div>

      <div className="relative flex items-start justify-between gap-0">
        {actions.map((action, index) => {
          const Icon = STEP_META[action.key].icon;
          const colors = STATUS_COLORS[action.status] ?? STATUS_COLORS.idle;
          const isLast = index === actions.length - 1;
          const isRunning = action.status === 'running';
          const isDone = action.status === 'done';
          const disabled = Boolean(action.disabledReason) || isRunning || isDone;

          return (
            <div key={action.key} className="flex flex-1 flex-col items-center">
              <div className="flex w-full items-center">
                <button
                  onClick={action.onClick}
                  disabled={disabled}
                  title={action.disabledReason || undefined}
                  className={cn(
                    'relative z-10 flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-2xl border-2 transition-all duration-200',
                    colors.ring, colors.bg,
                    !disabled && 'hover:scale-105 hover:shadow-md active:scale-95',
                    isRunning && 'animate-pulse',
                    disabled && 'cursor-not-allowed',
                  )}
                >
                  {isDone ? (
                    <CheckCircle2 className="h-6 w-6 text-white" />
                  ) : isRunning ? (
                    <Loader2 className="h-6 w-6 animate-spin text-white" />
                  ) : (
                    <Icon className={cn('h-6 w-6', colors.icon)} />
                  )}
                  <span className="absolute -right-1.5 -top-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-slate-700 text-[8px] font-black text-white">
                    {index + 1}
                  </span>
                </button>

                {!isLast && (
                  <div className="relative mx-1 h-0.5 flex-1 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                    {(isDone || isRunning) && (
                      <div className={cn(
                        'absolute inset-y-0 left-0 rounded-full',
                        isDone ? 'w-full bg-emerald-400' : 'bg-sky-400',
                        isRunning && 'animate-[flowLine_1.5s_ease-in-out_infinite]',
                      )} style={isRunning ? { width: '60%' } : undefined} />
                    )}
                  </div>
                )}
              </div>

              <div className="mt-2.5 w-full max-w-[100px] text-center">
                <p className={cn(
                  'text-[11px] font-black leading-none',
                  isDone    ? 'text-emerald-700 dark:text-emerald-400' :
                  isRunning ? 'text-sky-700 dark:text-sky-400' :
                  action.status === 'ready' ? 'text-slate-900 dark:text-slate-100' :
                              'text-slate-400 dark:text-slate-500',
                )}>
                  {action.title}
                </p>
                <p className="mt-1 text-[10px] leading-4 text-slate-400 dark:text-slate-500">
                  {action.disabledReason
                    ? action.disabledReason.split('.')[0]
                    : isRunning ? 'Running…'
                    : isDone    ? 'Complete'
                    : action.subtitle}
                </p>
                <div className="mt-2 flex justify-center">
                  <span className={cn(
                    'h-1.5 w-1.5 rounded-full',
                    isDone    ? 'bg-emerald-400' :
                    isRunning ? 'bg-sky-400 animate-ping' :
                    action.status === 'ready'   ? 'bg-slate-900 dark:bg-slate-400' :
                    action.status === 'blocked' ? 'bg-rose-300 dark:bg-rose-600' :
                                                  'bg-slate-200 dark:bg-slate-700',
                  )} />
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {progress != null && progress > 0 && progress < 100 && (
        <div className="mt-4">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Overall Progress</span>
            <span className="text-[10px] font-bold text-slate-600 dark:text-slate-400">{Math.round(progress)}%</span>
          </div>
          <div className="h-1 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
            <div className="h-full rounded-full bg-gradient-to-r from-sky-400 to-emerald-400 transition-all duration-500" style={{ width: `${progress}%` }} />
          </div>
        </div>
      )}

      {notice && (
        <div className="mt-4 rounded-xl border border-amber-200 dark:border-amber-800/30 bg-amber-50 dark:bg-amber-900/20 px-4 py-3 text-xs font-semibold text-amber-800 dark:text-amber-400">
          {notice}
        </div>
      )}

      <style jsx>{`
        @keyframes flowLine {
          0%   { transform: translateX(-100%); width: 60%; }
          100% { transform: translateX(200%);  width: 60%; }
        }
      `}</style>
    </section>
  );
}
