'use client';

/**
 * INFINRG · Phase 5 — Slot E (bottom dock)
 *
 * Collapsed 64px: live indicator + last event + verdict pill.
 * Expanded 320px: tabbed (Phases / Activity) — Phases shows the
 * humanised pipeline cards; Activity shows the raw event timeline.
 */
import { useState, type ReactNode } from 'react';
import { ChevronUp } from 'lucide-react';
import { IconButton } from '@/components/ui-v2/IconButton';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui-v2/Tabs';
import { cn } from '@/lib/utils';

export interface SlotEProps {
  lastEventAt?: string;
  lastEventSummary?: string;
  live?: boolean;
  verdict?: ReactNode;
  /** Phases tab content (PipelinePhases). */
  phases?: ReactNode;
  /** Activity tab content (EventStream). */
  activity?: ReactNode;
  expanded?: boolean;
  onExpandedChange?: (next: boolean) => void;
}

export function SlotE({
  lastEventAt,
  lastEventSummary,
  live,
  verdict,
  phases,
  activity,
  expanded,
  onExpandedChange,
}: SlotEProps) {
  const [internal, setInternal] = useState(false);
  const isExpanded = expanded ?? internal;
  const toggle = () => {
    const next = !isExpanded;
    if (onExpandedChange) onExpandedChange(next);
    else setInternal(next);
  };

  return (
    <section
      aria-label="Pipeline activity"
      className={cn(
        'pointer-events-auto absolute inset-x-3 bottom-3 z-slot',
        'flex flex-col overflow-hidden rounded-lg border border-border-subtle',
        'bg-overlay-sheet shadow-float backdrop-blur-xl backdrop-saturate-150',
        'transition-[height] duration-medium ease-out-expo',
        isExpanded ? 'h-[340px]' : 'h-16',
      )}
    >
      <div className="flex h-16 shrink-0 items-center gap-3 px-4">
        <span className="inline-flex items-center gap-1.5">
          <span
            className={cn(
              'h-1.5 w-1.5 rounded-full',
              live ? 'bg-signal-info motion-safe:animate-pulse' : 'bg-stone-300',
            )}
            aria-hidden="true"
          />
          <span className="text-caption-xs font-medium uppercase tracking-[0.16em] text-text-muted">
            {live ? 'Live' : 'Idle'}
          </span>
        </span>
        {lastEventAt ? (
          <span className="font-mono text-caption-sm text-text-muted">{lastEventAt}</span>
        ) : null}
        <span className="min-w-0 flex-1 truncate text-body-sm text-text-secondary">
          {lastEventSummary ?? 'No run yet — start one from the top bar.'}
        </span>
        <span className="hidden items-center gap-2 sm:inline-flex">
          {verdict}
          <IconButton
            aria-label={isExpanded ? 'Collapse pipeline panel' : 'Expand pipeline panel'}
            size="sm"
            variant="ghost"
            onClick={toggle}
            aria-expanded={isExpanded}
          >
            <ChevronUp
              size={14}
              strokeWidth={1.5}
              className={cn(
                'transition-transform duration-micro',
                isExpanded ? 'rotate-180' : 'rotate-0',
              )}
            />
          </IconButton>
        </span>
      </div>
      {isExpanded ? (
        <div className="flex-1 min-h-0 border-t border-border-subtle">
          <Tabs defaultValue="phases" className="flex h-full flex-col">
            <TabsList className="border-b border-border-subtle px-4">
              <TabsTrigger value="phases">Pipeline phases</TabsTrigger>
              <TabsTrigger value="activity">Activity</TabsTrigger>
            </TabsList>
            <TabsContent value="phases" className="flex-1 overflow-y-auto">
              {phases}
            </TabsContent>
            <TabsContent value="activity" className="flex-1 overflow-y-auto">
              {activity}
            </TabsContent>
          </Tabs>
        </div>
      ) : null}
    </section>
  );
}
