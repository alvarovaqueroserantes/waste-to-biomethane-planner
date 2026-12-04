'use client';

/**
 * INFINRG · Phase 5 Slice 7 — Slot C (right info card)
 *
 * Selection-driven. 420px (xl) / 380px (lg) / bottom sheet (md).
 * Opens on map-feature select; closes on Esc or X.
 *
 * Slice 8.3 wires the Tabs (Overview / Evidence / Field ops / Risk).
 */
import type { ReactNode } from 'react';
import { X } from 'lucide-react';
import { IconButton } from '@/components/ui-v2/IconButton';
import { cn } from '@/lib/utils';

export interface SlotCProps {
  open: boolean;
  onClose: () => void;
  title?: ReactNode;
  kicker?: ReactNode;
  children?: ReactNode;
}

export function SlotC({ open, onClose, title, kicker, children }: SlotCProps) {
  return (
    <aside
      role="dialog"
      aria-label="Selected site detail"
      aria-hidden={!open}
      className={cn(
        'pointer-events-auto absolute right-3 top-3 bottom-3 z-slot',
        'flex w-[380px] xl:w-[420px] flex-col overflow-hidden rounded-lg border border-border-subtle',
        'bg-overlay-sheet shadow-float backdrop-blur-xl backdrop-saturate-150',
        'transition-[transform,opacity] duration-medium ease-out-expo',
        open ? 'translate-x-0 opacity-100' : 'pointer-events-none translate-x-3 opacity-0',
      )}
    >
      <header className="flex shrink-0 items-start justify-between gap-3 border-b border-border-subtle px-5 py-4">
        <div className="min-w-0 flex-1">
          {kicker ? (
            <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
              {kicker}
            </p>
          ) : null}
          {title ? (
            <h2 className="mt-1.5 truncate font-serif text-[20px] font-medium leading-tight tracking-tight text-text-primary">
              {title}
            </h2>
          ) : null}
        </div>
        <IconButton aria-label="Close info card" size="sm" variant="ghost" onClick={onClose}>
          <X size={16} strokeWidth={1.5} />
        </IconButton>
      </header>
      <div className="flex-1 overflow-y-auto">{children}</div>
    </aside>
  );
}
