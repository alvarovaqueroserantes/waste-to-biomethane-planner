'use client';

/**
 * GraphLegend — the read-only key for the Graph tab: the four edge-predicate
 * colors (flowing relations) and, when grouping by a non-feedstock dimension,
 * a note that node fill still encodes feedstock. Feedstock node colors remain
 * legible via the interactive feedstock chips in the control rail (which double
 * as that legend), so we don't duplicate them here.
 */
import { PREDICATE_ORDER, predicateColor, predicateLabel } from '@/lib/swarm/predicates';
import { cn } from '@/lib/utils';

export interface GraphLegendProps {
  className?: string;
}

export function GraphLegend({ className }: GraphLegendProps) {
  return (
    <div className={cn('space-y-1', className)}>
      <p className="text-caption-xs font-medium uppercase tracking-[0.14em] text-text-muted">
        Relations
      </p>
      <ul className="space-y-1">
        {PREDICATE_ORDER.map((p) => (
          <li key={p} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="inline-block h-1 w-4 shrink-0 rounded-full"
              style={{ backgroundColor: predicateColor(p) }}
            />
            <span className="truncate text-caption-xs text-text-secondary">{predicateLabel(p)}</span>
          </li>
        ))}
      </ul>
      <p className="pt-0.5 text-caption-xs text-text-muted">Node fill = feedstock</p>
    </div>
  );
}
