'use client';

/**
 * INFINRG · Phase 5 — Slot A (top bar, clean)
 *
 * Light glass-on-paper. Brand wordmark · ⌘K trigger · current-run pill ·
 * "+ New run". Portfolio mode lives in ⌘K (under "Navigate") to keep
 * the chrome calm. Verdict pill renders with the brand VerdictRune.
 */
import Link from 'next/link';
import { Plus, Search } from 'lucide-react';
import { InfinrgMark } from '@/components/brand/InfinrgMark';
import { InfinrgMonogram } from '@/components/brand/InfinrgMonogram';
import { StatusPill } from '@/components/ui-v2/StatusPill';
import { Button } from '@/components/ui-v2/Button';
import { useCommandPalette } from '@/components/ui-v2/CommandPalette';
import { VerdictRune } from '@/components/brand/VerdictRune';

export type SlotAStatus = 'PROCEED' | 'HALT' | 'CONDITIONAL' | 'running' | 'idle' | null;

export interface SlotAProps {
  activeRunRef?: string | null;
  activeRunStatus?: SlotAStatus;
  onStartRun?: () => void;
}

function verdictVariant(s: SlotAStatus | undefined) {
  switch (s) {
    case 'PROCEED':     return 'verdict-proceed' as const;
    case 'HALT':        return 'verdict-halt' as const;
    case 'CONDITIONAL': return 'verdict-conditional' as const;
    case 'running':     return 'run-active' as const;
    default:            return 'run-active' as const;
  }
}

export function SlotA({ activeRunRef, activeRunStatus, onStartRun }: SlotAProps) {
  const palette = useCommandPalette();
  const hasVerdict =
    activeRunStatus === 'PROCEED' ||
    activeRunStatus === 'HALT' ||
    activeRunStatus === 'CONDITIONAL';

  return (
    <header
      className="sticky top-0 z-topbar h-14 border-b border-border-subtle bg-surface-sheet/85 backdrop-blur-xl backdrop-saturate-150"
      role="banner"
    >
      <div className="mx-auto flex h-full max-w-[1920px] items-center gap-3 px-4 sm:px-6">
        <Link
          href="/"
          aria-label="INFINRG — home"
          className="inline-flex items-center gap-2 rounded-sm focus-visible:outline-none focus-visible:shadow-focus-green"
        >
          <span className="md:hidden">
            <InfinrgMonogram size={26} />
          </span>
          <span className="hidden md:inline">
            <InfinrgMark size={22} />
          </span>
        </Link>

        <nav className="hidden gap-1 md:flex" aria-label="Primary">
          <Link
            href="/site"
            className="rounded-md px-2.5 py-1 text-body-sm font-medium text-text-primary hover:bg-stone-100"
          >
            Decision Room
          </Link>
          <Link
            href="/runs"
            className="rounded-md px-2.5 py-1 text-body-sm font-medium text-text-secondary hover:bg-stone-100 hover:text-text-primary"
          >
            Runs
          </Link>
        </nav>

        <button
          type="button"
          onClick={() => palette.setOpen(true)}
          className="ml-2 flex h-9 max-w-[520px] flex-1 items-center gap-2 rounded-md border border-border-subtle bg-stone-50 px-3 text-body-sm text-text-muted transition-colors duration-micro hover:border-border-strong hover:bg-surface-sheet hover:text-text-secondary focus-visible:outline-none focus-visible:shadow-focus-green"
          aria-label="Open command palette"
        >
          <Search size={14} strokeWidth={1.5} />
          <span className="truncate text-left">Search runs, scenarios, places…</span>
          <span className="ml-auto inline-flex h-5 items-center rounded-sm border border-border-subtle bg-surface-sheet px-1.5 font-mono text-caption-xs text-text-muted">
            ⌘K
          </span>
        </button>

        <div className="ml-auto flex items-center gap-2">
          {activeRunRef ? (
            <StatusPill
              variant={verdictVariant(activeRunStatus)}
              size="md"
              dot={!hasVerdict}
              prefix={
                hasVerdict ? (
                  <VerdictRune
                    verdict={activeRunStatus as 'PROCEED' | 'HALT' | 'CONDITIONAL'}
                    size={12}
                    tone={activeRunStatus === 'CONDITIONAL' ? '#0A0A0A' : '#FFFFFF'}
                  />
                ) : undefined
              }
              className="hidden sm:inline-flex"
            >
              <span className="font-mono text-mono-sm">{activeRunRef.split('-').pop()}</span>
            </StatusPill>
          ) : null}

          <Button
            type="button"
            size="sm"
            variant="primary"
            iconLeft={<Plus size={14} strokeWidth={2} />}
            onClick={onStartRun}
          >
            New run
          </Button>
        </div>
      </div>
    </header>
  );
}
