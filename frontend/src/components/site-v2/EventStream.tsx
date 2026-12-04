'use client';

/**
 * INFINRG · Phase 5 Slice 8.5 — Event stream
 *
 * Renders the run trace stages as a virtualized list inside Slot E's
 * expanded body. SSE updates flow in via `useEventStream` and patch the
 * TanStack cache for the run trace, so this component just reads from
 * the cache.
 */
import { useMemo, useRef } from 'react';
import { useVirtualizer } from '@tanstack/react-virtual';
import { CheckCircle2, Loader2, AlertCircle, Circle } from 'lucide-react';
import type { RunTrace } from '@/lib/api/runs';

export function EventStream({ trace }: { trace?: RunTrace }) {
  const stages = useMemo(() => [...(trace?.stages ?? [])].reverse(), [trace]);
  const parentRef = useRef<HTMLDivElement>(null);

  const virtualizer = useVirtualizer({
    count: stages.length,
    estimateSize: () => 44,
    getScrollElement: () => parentRef.current,
    overscan: 10,
  });

  if (stages.length === 0) {
    return (
      <p className="px-3 py-2 text-body-sm text-text-muted">
        Stream is quiet. Pipeline events appear here in real time.
      </p>
    );
  }

  return (
    <div ref={parentRef} className="h-full overflow-y-auto">
      <ul
        className="relative"
        style={{ height: virtualizer.getTotalSize() }}
      >
        {virtualizer.getVirtualItems().map((vi) => {
          const stage = stages[vi.index];
          return (
            <li
              key={stage.stageId + vi.index}
              style={{
                position: 'absolute',
                top: 0,
                left: 0,
                width: '100%',
                transform: `translateY(${vi.start}px)`,
                height: 44,
              }}
              className="flex items-center gap-3 border-b border-border-subtle px-3 py-2"
            >
              <StageIcon status={stage.status} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-body-sm text-text-primary">{stage.label}</p>
              </div>
              {stage.durationSeconds != null ? (
                <span className="font-mono text-caption-sm text-text-muted">
                  {stage.durationSeconds.toFixed(1)}s
                </span>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function StageIcon({ status }: { status: string }) {
  const s = status.toLowerCase();
  if (s === 'running' || s === 'in_progress') return <Loader2 size={14} strokeWidth={1.5} className="text-brand-green-700 motion-safe:animate-spin" />;
  if (s === 'done' || s === 'completed' || s === 'ok' || s === 'success') return <CheckCircle2 size={14} strokeWidth={1.5} className="text-brand-green-500" />;
  if (s === 'failed' || s === 'error') return <AlertCircle size={14} strokeWidth={1.5} className="text-signal-halt" />;
  return <Circle size={14} strokeWidth={1.5} className="text-text-muted" />;
}
