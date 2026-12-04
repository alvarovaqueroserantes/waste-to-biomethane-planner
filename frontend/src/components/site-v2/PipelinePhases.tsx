'use client';

/**
 * INFINRG · Phase 5 — Pipeline phases panel (bottom-dock expanded body)
 *
 * Renders the 7 backend optimisation stages with humanised labels +
 * subtitles, computed status from the run trace, and per-stage duration.
 * Replaces the bare "TDA Filtration · idle" list with something a
 * non-engineer can read.
 */
import { Check, Loader2, Circle, AlertCircle } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { RunTrace } from '@/lib/api/runs';

interface PhaseDef {
  stageId: string;
  label: string;       // user-facing label
  technical: string;   // backend stage label for the diff-aware reader
  description: string; // one-line plain-English summary
}

const PHASES: PhaseDef[] = [
  {
    stageId: 'extraction',
    label: 'Map the network',
    technical: 'Topology Extraction',
    description: 'Pull feedstock, roads, and ports inside your radius.',
  },
  {
    stageId: 'projection',
    label: 'Compress the geography',
    technical: 'Tensor Projection',
    description: 'Reduce the network to a learnable feature space.',
  },
  {
    stageId: 'topology',
    label: 'Find the structure',
    technical: 'TDA Filtration',
    description: 'Detect persistent shapes that survive at every scale.',
  },
  {
    stageId: 'gnn',
    label: 'Score candidate hubs',
    technical: 'Neural Encoder',
    description: 'GAT ranks every node as a potential master hub.',
  },
  {
    stageId: 'heuristics',
    label: 'Plan the routes',
    technical: 'ALNS Optimisation',
    description: 'Adaptive search picks hubs and assigns feedstock.',
  },
  {
    stageId: 'business_case',
    label: 'Build the business case',
    technical: 'Business Case',
    description: 'CAPEX, OPEX, revenue, payback under your assumptions.',
  },
  {
    stageId: 'monte_carlo',
    label: 'Stress-test the numbers',
    technical: 'Monte Carlo',
    description: '1,000 simulations → P10 / P50 / P90 outcomes.',
  },
];

type Status = 'idle' | 'running' | 'done' | 'error';

function statusOf(stages: RunTrace['stages'] | undefined, id: string): Status {
  const s = stages?.find((x) => x.stageId === id);
  if (!s) return 'idle';
  const v = s.status.toLowerCase();
  if (v === 'running' || v === 'in_progress') return 'running';
  if (v === 'done' || v === 'completed' || v === 'ok' || v === 'success') return 'done';
  if (v === 'error' || v === 'failed') return 'error';
  return 'idle';
}

function durationOf(stages: RunTrace['stages'] | undefined, id: string): number | null {
  const s = stages?.find((x) => x.stageId === id);
  return typeof s?.durationSeconds === 'number' ? s.durationSeconds : null;
}

export function PipelinePhases({ trace }: { trace?: RunTrace }) {
  const stages = trace?.stages;

  return (
    <div className="grid grid-cols-1 gap-2 p-3 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-7">
      {PHASES.map((p, i) => {
        const status = statusOf(stages, p.stageId);
        const dur = durationOf(stages, p.stageId);
        const isRunning = status === 'running';
        return (
          <div
            key={p.stageId}
            className={cn(
              'flex flex-col gap-1 rounded-md border bg-surface-sheet p-3 transition-colors duration-micro',
              status === 'done'    && 'border-brand-green-300 bg-signal-proceed-soft/40',
              status === 'running' && 'border-signal-info/40 bg-signal-info-soft/40',
              status === 'error'   && 'border-signal-halt/40 bg-signal-halt-soft/40',
              status === 'idle'    && 'border-border-subtle',
            )}
          >
            <div className="flex items-center gap-2">
              <span className="font-mono text-caption-xs text-text-muted tabular-nums-strict">
                {String(i + 1).padStart(2, '0')}
              </span>
              <StatusGlyph status={status} />
              <p className="flex-1 truncate font-serif text-[15px] font-medium leading-tight tracking-tight text-text-primary">
                {p.label}
              </p>
              {dur != null ? (
                <span className="font-mono text-caption-xs text-text-muted tabular-nums-strict">
                  {dur.toFixed(1)}s
                </span>
              ) : isRunning ? (
                <span className="text-caption-xs text-signal-info">running</span>
              ) : null}
            </div>
            <p className="font-humanist line-clamp-2 text-[12.5px] leading-relaxed text-text-secondary">{p.description}</p>
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-text-muted/70">
              {p.technical}
            </p>
          </div>
        );
      })}
    </div>
  );
}

function StatusGlyph({ status }: { status: Status }) {
  if (status === 'done')
    return <Check size={14} strokeWidth={2} className="text-brand-green-600" />;
  if (status === 'running')
    return <Loader2 size={14} strokeWidth={2} className="text-signal-info motion-safe:animate-spin" />;
  if (status === 'error')
    return <AlertCircle size={14} strokeWidth={2} className="text-signal-halt" />;
  return <Circle size={14} strokeWidth={1.5} className="text-stone-300" />;
}
