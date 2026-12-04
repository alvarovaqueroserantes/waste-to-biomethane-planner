'use client';

/**
 * INFINRG · Phase 5 Slice 7 — Slot B (left sheet)
 *
 * 380px (xl) / 360px (lg) / 56px rail (md). Collapsible via chevron.
 * z-slot. Backdrop-blur sheet over the map.
 *
 * Slice 7 ships the container + collapse mechanism. Slice 8.2 wires the
 * Stepper, ReadinessChips, and WhatIfPanel inside.
 */
import { useState, type ReactNode } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { IconButton } from '@/components/ui-v2/IconButton';
import { cn } from '@/lib/utils';

export interface SlotBProps {
  children?: ReactNode;
  /** Optional controlled-collapse flag. */
  collapsed?: boolean;
  onCollapseChange?: (next: boolean) => void;
}

export function SlotB({ children, collapsed, onCollapseChange }: SlotBProps) {
  const [internal, setInternal] = useState(false);
  const isCollapsed = collapsed ?? internal;
  const toggle = () => {
    const next = !isCollapsed;
    if (onCollapseChange) onCollapseChange(next);
    else setInternal(next);
  };
  return (
    <aside
      role="complementary"
      aria-label="Workflow & configuration"
      data-expanded={!isCollapsed}
      className={cn(
        'pointer-events-auto absolute left-3 top-3 bottom-3 z-slot',
        'flex flex-col overflow-hidden rounded-lg border border-border-subtle',
        'bg-overlay-sheet shadow-float backdrop-blur-xl backdrop-saturate-150',
        'transition-[width] duration-medium ease-out-expo',
        isCollapsed ? 'w-14' : 'w-[360px] xl:w-[380px]',
      )}
    >
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-border-subtle px-3">
        {!isCollapsed ? (
          <p className="font-display text-caption-xs uppercase tracking-[0.18em] text-text-muted">
            Workflow
          </p>
        ) : null}
        <IconButton
          aria-label={isCollapsed ? 'Expand workflow' : 'Collapse workflow'}
          size="sm"
          variant="ghost"
          onClick={toggle}
        >
          {isCollapsed ? (
            <ChevronRight size={16} strokeWidth={1.5} />
          ) : (
            <ChevronLeft size={16} strokeWidth={1.5} />
          )}
        </IconButton>
      </header>
      <div className={cn('flex-1 overflow-y-auto', isCollapsed ? 'opacity-0' : 'opacity-100')}>
        {!isCollapsed ? children : null}
      </div>
    </aside>
  );
}
