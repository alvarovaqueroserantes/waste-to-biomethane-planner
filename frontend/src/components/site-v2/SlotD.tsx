'use client';

/**
 * INFINRG · Phase 5 — Slot D (floating chip cluster, pure container)
 *
 * Container only. The caller composes the chip set. This prevents the
 * double-render bug where SlotD rendered defaults AND the parent passed
 * the same chips as children.
 */
import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

export function SlotD({ children, className }: { children?: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        'pointer-events-auto absolute right-3 top-3 z-chrome flex flex-wrap items-center gap-1.5',
        className,
      )}
    >
      {children}
    </div>
  );
}
