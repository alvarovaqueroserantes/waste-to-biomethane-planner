'use client';

/**
 * INFINRG · Phase 5 Slice 7 / 8.8 — Floating FAB cluster
 *
 * Bottom-right: ⌘K · Chat · Help. On hover/focus the cluster fans
 * radially. Each FAB opens the corresponding modal sheet (Chat & ⌘K
 * wired by Slices 9 & 10).
 */
import { useState } from 'react';
import { MessageSquare, Keyboard, Search } from 'lucide-react';
import { IconButton } from '@/components/ui-v2/IconButton';
import { useCommandPalette } from '@/components/ui-v2/CommandPalette';
import { cn } from '@/lib/utils';

export interface SiteFABProps {
  onChatOpen?: () => void;
  onHelpOpen?: () => void;
}

export function SiteFAB({ onChatOpen, onHelpOpen }: SiteFABProps) {
  const [open, setOpen] = useState(false);
  const palette = useCommandPalette();

  return (
    <div
      className="pointer-events-auto absolute bottom-24 right-3 z-chrome flex flex-col items-end gap-2"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      <div
        className={cn(
          'flex flex-col items-end gap-2 transition-[transform,opacity] duration-medium ease-out-expo',
          open ? 'translate-y-0 opacity-100' : 'pointer-events-none translate-y-2 opacity-0',
        )}
      >
        <IconButton
          aria-label="Open help / keyboard shortcuts"
          size="lg"
          variant="floating"
          tooltip="Keyboard shortcuts"
          tooltipSide="left"
          onClick={onHelpOpen}
        >
          <Keyboard size={18} strokeWidth={1.5} />
        </IconButton>
        <IconButton
          aria-label="Open chat"
          size="lg"
          variant="floating"
          tooltip="Ask the platform"
          tooltipSide="left"
          onClick={onChatOpen}
        >
          <MessageSquare size={18} strokeWidth={1.5} />
        </IconButton>
      </div>
      <IconButton
        aria-label="Open command palette"
        size="lg"
        variant="floating"
        tooltip="Command palette · ⌘K"
        tooltipSide="left"
        onClick={() => palette.setOpen(true)}
      >
        <Search size={18} strokeWidth={1.5} />
      </IconButton>
    </div>
  );
}
