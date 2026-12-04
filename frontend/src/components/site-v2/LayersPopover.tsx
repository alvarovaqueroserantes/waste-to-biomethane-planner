'use client';

/**
 * INFINRG · Phase 5 Slice 8.4 — Layers popover for Slot D
 */
import { useState } from 'react';
import * as Popover from '@radix-ui/react-popover';
import { Layers, Check } from 'lucide-react';
import { Chip } from '@/components/ui-v2/Chip';
import { useSiteV2Store } from '@/lib/site/selectionStore';
import { cn } from '@/lib/utils';

const LAYERS: Array<{ key: 'pome' | 'poultry' | 'ports' | 'hubs' | 'arcs' | 'heatmap'; label: string; color: string }> = [
  { key: 'pome',    label: 'POME sources',  color: 'bg-brand-green-700' },
  { key: 'poultry', label: 'Poultry sites', color: 'bg-signal-conditional' },
  { key: 'ports',   label: 'Ports',         color: 'bg-signal-info' },
  { key: 'hubs',    label: 'Hub candidates', color: 'bg-brand-ink' },
  { key: 'arcs',    label: 'Supply arcs',   color: 'bg-brand-green-500' },
  { key: 'heatmap', label: 'Density heatmap', color: 'bg-brand-green-300' },
];

export function LayersPopover() {
  const [open, setOpen] = useState(false);
  const { layers, toggleLayer } = useSiteV2Store();
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Chip interactive variant="neutral" size="md" selected={open} prefix={<Layers size={12} strokeWidth={1.5} />}>
          Layers
        </Chip>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={8}
          className="z-chrome w-[240px] rounded-lg border border-border-subtle bg-overlay-card p-2 shadow-float backdrop-blur-xl"
        >
          <p className="px-2 py-1 text-caption-xs font-medium uppercase tracking-[0.16em] text-text-muted">
            Layers
          </p>
          <ul className="flex flex-col">
            {LAYERS.map((l) => {
              const active = layers[l.key];
              return (
                <li key={l.key}>
                  <button
                    type="button"
                    onClick={() => toggleLayer(l.key)}
                    aria-pressed={active}
                    className={cn(
                      'flex w-full items-center gap-2.5 rounded-sm px-2 py-1.5 text-body-sm text-text-primary transition-colors duration-micro',
                      active ? 'bg-brand-green-50' : 'hover:bg-stone-100',
                    )}
                  >
                    <span className={cn('h-2.5 w-2.5 shrink-0 rounded-full', l.color)} aria-hidden="true" />
                    <span className="flex-1 text-left">{l.label}</span>
                    {active ? <Check size={14} strokeWidth={1.5} className="text-brand-green-700" /> : null}
                  </button>
                </li>
              );
            })}
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
