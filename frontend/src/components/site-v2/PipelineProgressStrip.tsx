'use client';

/**
 * INFINRG · Phase 5 — PipelineProgressStrip
 *
 * Slim 2px gradient progress bar across the top of the canvas during
 * active runs, with a centered chip showing the current stage label and
 * a compact dot-stepper for the 4 macro phases.
 */
import { Loader2 } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { RunTrace } from '@/lib/api/runs';

const MACRO_PHASES = ['Source', 'Verify', 'Debate', 'Sign'] as const;

function macroIndexFromStage(label?: string | null): number {
  if (!label) return -1;
  const l = label.toLowerCase();
  if (l.includes('source') || l.includes('discover') || l.includes('sitescout') || l.includes('inventory')) return 0;
  if (l.includes('verify') || l.includes('sentinel') || l.includes('osrm') || l.includes('osm') || l.includes('field')) return 1;
  if (l.includes('debate') || l.includes('tribunal') || l.includes('specialist') || l.includes('cfo') || l.includes('risk')) return 2;
  if (l.includes('memo') || l.includes('sign') || l.includes('report') || l.includes('artifact')) return 3;
  return -1;
}

export interface PipelineProgressStripProps {
  trace?: RunTrace;
  hasRun: boolean;
}

export function PipelineProgressStrip({ trace, hasRun }: PipelineProgressStripProps) {
  const live = trace?.state === 'running' || trace?.state === 'in_progress';
  if (!hasRun) return null;

  const macroIdx = macroIndexFromStage(trace?.currentStage ?? null);
  const totalStages = trace?.stages?.length ?? 0;
  const doneStages = trace?.stages?.filter(
    (s) => s.status === 'done' || s.status === 'completed' || s.status === 'ok' || s.status === 'success',
  ).length ?? 0;
  const progressPct =
    typeof trace?.progress === 'number'
      ? trace.progress * 100
      : totalStages > 0
        ? (doneStages / totalStages) * 100
        : 0;

  return (
    <div className="pointer-events-none absolute inset-x-0 top-0 z-chrome">
      {/* Slim 2px progress bar */}
      <div className="h-0.5 w-full bg-stone-200/70">
        <div
          className={cn(
            'h-0.5 transition-[width] duration-medium ease-out-expo bg-brand-gradient',
            !live && progressPct >= 99 ? 'opacity-60' : '',
          )}
          style={{ width: `${Math.min(100, Math.max(0, progressPct))}%` }}
        />
      </div>

      {/* Centered stage callout */}
      <div className="flex justify-center pt-2">
        <div className="pointer-events-auto inline-flex items-center gap-2.5 rounded-full border border-border-subtle bg-overlay-card px-4 py-1.5 shadow-float backdrop-blur-md">
          {live ? (
            <Loader2 size={12} strokeWidth={1.5} className="text-brand-green-700 motion-safe:animate-spin" />
          ) : (
            <span className="h-1.5 w-1.5 rounded-full bg-brand-green-500" aria-hidden="true" />
          )}
          <span className="font-humanist text-[12.5px] font-medium text-text-primary">
            {trace?.currentStage ?? (live ? 'Starting…' : 'Idle')}
          </span>
          <span aria-hidden="true" className="text-text-muted">·</span>
          <div className="inline-flex items-center gap-1">
            {MACRO_PHASES.map((phase, i) => {
              const active = i === macroIdx;
              const passed = macroIdx >= 0 && i < macroIdx;
              return (
                <span
                  key={phase}
                  title={phase}
                  className={cn(
                    'h-1.5 w-1.5 rounded-full transition-colors duration-micro',
                    passed
                      ? 'bg-brand-green-500'
                      : active
                        ? 'bg-brand-green-700 motion-safe:animate-pulse'
                        : 'bg-stone-300',
                  )}
                />
              );
            })}
          </div>
          <span aria-hidden="true" className="text-text-muted">·</span>
          <span className="font-mono text-caption-xs text-text-muted tabular-nums-strict">
            {progressPct.toFixed(0)}%
          </span>
        </div>
      </div>
    </div>
  );
}
