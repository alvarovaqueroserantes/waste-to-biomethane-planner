'use client';

/**
 * INFINRG · Phase 5 Slice 6 — LandingTopBar
 *
 * Thin top bar for `/`. Per Phase 3 §E.1: brand-only thin top, no Slot A.
 * Carries ⌘K trigger, quick access to the autonomous Swarm, and the
 * Decision Room CTA.
 */
import Link from 'next/link';
import { Bot, Search } from 'lucide-react';
import { InfinrgMark } from '@/components/brand/InfinrgMark';
import { Button } from '@/components/ui-v2/Button';
import { useCommandPalette } from '@/components/ui-v2/CommandPalette';

export function LandingTopBar() {
  const palette = useCommandPalette();
  return (
    <header className="sticky top-0 z-topbar border-b border-border-subtle bg-surface-canvas/80 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-[1280px] items-center justify-between gap-4 px-6">
        <Link href="/" aria-label="INFINRG — home" className="inline-flex items-center">
          <InfinrgMark size={20} />
        </Link>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => palette.setOpen(true)}
            className="inline-flex items-center gap-2 rounded-md border border-border-subtle bg-surface-sheet px-3 py-1.5 text-body-sm text-text-muted transition-colors duration-micro hover:border-border-strong hover:text-text-secondary focus-visible:outline-none focus-visible:shadow-focus-green disabled:opacity-40"
            aria-label="Open command palette"
          >
            <Search size={14} strokeWidth={1.5} />
            <span className="hidden sm:inline">Search</span>
            <span className="hidden font-mono text-caption-xs text-text-muted md:inline">
              ⌘K
            </span>
          </button>
          <Button asChild size="sm" variant="tonal">
            <Link href="/swarm" aria-label="Open the autonomous Swarm">
              <Bot size={14} strokeWidth={1.75} aria-hidden="true" />
              <span className="hidden sm:inline">Swarm</span>
            </Link>
          </Button>
          <Button asChild size="sm" variant="primary">
            <Link href="/site">Open Decision Room</Link>
          </Button>
        </div>
      </div>
    </header>
  );
}
