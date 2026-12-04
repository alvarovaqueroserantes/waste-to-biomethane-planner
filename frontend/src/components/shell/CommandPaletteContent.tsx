'use client';

/**
 * INFINRG · Phase 5 Slice 9 — CommandPalette sectioned content
 *
 * Navigate / Run / Map / Open / Help. Mounted by AppProviders inside
 * the palette shell. Reads the current run catalog via TanStack.
 */
import { useRouter } from 'next/navigation';
import {
  Home,
  Layers,
  History,
  LayoutGrid,
  Compass,
  Sparkles,
  MessageSquare,
  Keyboard,
  HelpCircle,
} from 'lucide-react';
import { CommandGroup, CommandItem, useCommandPalette } from '@/components/ui-v2/CommandPalette';
import { useRunCatalog } from '@/lib/runs/useRunCatalog';
import { useSiteV2Store } from '@/lib/site/selectionStore';

export function CommandPaletteContent() {
  const router = useRouter();
  const palette = useCommandPalette();
  const { runs } = useRunCatalog();
  const { openModal, setPortfolioMode, toggle3D, toggleLayer } = useSiteV2Store();

  const go = (path: string) => {
    palette.setOpen(false);
    router.push(path);
  };

  const fire = (fn: () => void) => () => {
    palette.setOpen(false);
    fn();
  };

  return (
    <>
      <CommandGroup heading="Navigate">
        <CommandItem icon={<Home size={14} />} shortcut="G L" onSelect={() => go('/')}>
          Landing
        </CommandItem>
        <CommandItem icon={<Compass size={14} />} shortcut="G S" onSelect={() => go('/site')}>
          Decision Room
        </CommandItem>
        <CommandItem icon={<History size={14} />} shortcut="G R" onSelect={() => go('/runs')}>
          Runs
        </CommandItem>
        <CommandItem
          icon={<LayoutGrid size={14} />}
          shortcut="G P"
          onSelect={fire(() => {
            setPortfolioMode(true);
            router.push('/site?mode=portfolio');
          })}
        >
          Portfolio mode
        </CommandItem>
      </CommandGroup>

      {runs.length > 0 ? (
        <CommandGroup heading="Open run">
          {runs.slice(0, 6).map((r) => (
            <CommandItem
              key={r.runRef}
              value={r.runRef}
              icon={<Sparkles size={14} />}
              onSelect={() => go(`/site?runRef=${encodeURIComponent(r.runRef)}`)}
            >
              <span className="font-mono">{r.runRef}</span>
              <span className="ml-2 text-caption-xs text-text-muted">
                {(r.status ?? '').toUpperCase()}
              </span>
            </CommandItem>
          ))}
        </CommandGroup>
      ) : null}

      <CommandGroup heading="Map">
        <CommandItem icon={<Layers size={14} />} onSelect={fire(() => toggleLayer('pome'))}>
          Toggle POME layer
        </CommandItem>
        <CommandItem icon={<Layers size={14} />} onSelect={fire(() => toggleLayer('heatmap'))}>
          Toggle heatmap
        </CommandItem>
        <CommandItem icon={<Layers size={14} />} onSelect={fire(toggle3D)}>
          Toggle 3D terrain
        </CommandItem>
      </CommandGroup>

      <CommandGroup heading="Open">
        <CommandItem icon={<Sparkles size={14} />} shortcut="M" onSelect={fire(() => openModal('memo'))}>
          Investment Memo
        </CommandItem>
        <CommandItem icon={<LayoutGrid size={14} />} shortcut="E" onSelect={fire(() => openModal('exec'))}>
          Executive view
        </CommandItem>
        <CommandItem icon={<Sparkles size={14} />} shortcut="T" onSelect={fire(() => openModal('tribunal'))}>
          Tribunal Theater
        </CommandItem>
        <CommandItem icon={<MessageSquare size={14} />} shortcut="C" onSelect={fire(() => openModal('chat'))}>
          Chat
        </CommandItem>
      </CommandGroup>

      <CommandGroup heading="Help">
        <CommandItem icon={<Keyboard size={14} />} shortcut="?" onSelect={fire(() => openModal('memo'))}>
          Keyboard shortcuts
        </CommandItem>
        <CommandItem icon={<HelpCircle size={14} />}>
          About INFINRG
        </CommandItem>
      </CommandGroup>
    </>
  );
}
