'use client';

/**
 * INFINRG · Phase 5 — SiteShell
 *
 * Composes the 8 slots into the Decision Room. Wires real run data into
 * every slot via TanStack Query + the v2 selection store. Hosts the
 * StartRunSheet for net-new-run creation and the DiscoverySheet for
 * candidate review.
 */
import { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { SiteMap } from './SiteMap';
import { SlotA } from './SlotA';
import { SlotB } from './SlotB';
import { SlotC } from './SlotC';
import { SlotD } from './SlotD';
import { SlotE } from './SlotE';
import { SiteFAB } from './SiteFAB';
import { SlotBContent } from './SlotBContent';
import { SlotCContent } from './SlotCContent';
import { LayersPopover } from './LayersPopover';
import { EventStream } from './EventStream';
import { ModalSheets } from './Modals';
import { StartRunSheet } from './StartRunSheet';
import { DiscoverySheet } from './DiscoverySheet';
import { PipelineProgressStrip } from './PipelineProgressStrip';
import { PipelinePhases } from './PipelinePhases';
import { Chip } from '@/components/ui-v2/Chip';
import { StatusPill } from '@/components/ui-v2/StatusPill';
import { useRunCatalog } from '@/lib/runs/useRunCatalog';
import { useRunDashboard, useRunTrace } from '@/lib/runs/useRunDashboard';
import { useSiteV2Store } from '@/lib/site/selectionStore';
import { Boxes, Globe2 } from 'lucide-react';
import type { SlotAStatus } from './SlotA';

export function SiteShell() {
  const params = useSearchParams();
  const urlRunRef = params?.get('runRef');

  const { runs, latestRunRef } = useRunCatalog();
  const {
    selected,
    setSelected,
    openModal,
    is3D,
    toggle3D,
    activeRunRef,
    setActiveRunRef,
  } = useSiteV2Store();

  const [startSheetOpen, setStartSheetOpen] = useState(false);
  const [discoverySheetOpen, setDiscoverySheetOpen] = useState(false);

  useEffect(() => {
    const next = urlRunRef ?? latestRunRef;
    if (next !== activeRunRef) setActiveRunRef(next ?? null);
  }, [urlRunRef, latestRunRef, activeRunRef, setActiveRunRef]);

  const { data: dashboard } = useRunDashboard(activeRunRef);
  const { data: trace } = useRunTrace(activeRunRef);

  const verdictRaw = (dashboard?.tribunal?.recommendation ?? '').toString().toUpperCase();
  const live = trace?.state === 'running' || trace?.state === 'in_progress';

  const slotAStatus: SlotAStatus =
    verdictRaw === 'PROCEED' ? 'PROCEED' :
    verdictRaw === 'HALT' ? 'HALT' :
    verdictRaw === 'CONDITIONAL' ? 'CONDITIONAL' :
    live ? 'running' :
    activeRunRef ? 'idle' : null;

  const verdictVariant =
    verdictRaw === 'PROCEED'     ? 'verdict-proceed' as const :
    verdictRaw === 'HALT'        ? 'verdict-halt' as const :
    verdictRaw === 'CONDITIONAL' ? 'verdict-conditional' as const :
    'run-active' as const;

  const candidateCount = dashboard?.discovery?.candidates?.length ?? 0;
  const sourceCount = dashboard?.map?.sources?.length ?? 0;

  return (
    <div className="flex h-screen flex-col bg-surface-canvas">
      <SlotA
        activeRunRef={activeRunRef}
        activeRunStatus={slotAStatus}
        onStartRun={() => setStartSheetOpen(true)}
      />
      <main className="relative flex-1 overflow-hidden">
        <SiteMap dashboard={dashboard} />

        <SlotB>
          <SlotBContent
            runRef={activeRunRef}
            dashboard={dashboard}
            trace={trace}
            runs={runs}
            onOpenDiscovery={() => setDiscoverySheetOpen(true)}
            onStartRun={() => setStartSheetOpen(true)}
          />
        </SlotB>

        <PipelineProgressStrip trace={trace} hasRun={!!activeRunRef} />

        {/* Slot D — chip cluster, single source of truth */}
        <SlotD>
          <LayersPopover />
          <Chip
            interactive
            variant="neutral"
            size="md"
            prefix={<Boxes size={12} strokeWidth={1.5} />}
          >
            Phase 1
          </Chip>
          <Chip
            interactive
            variant="neutral"
            size="md"
            selected={is3D}
            prefix={<Globe2 size={12} strokeWidth={1.5} />}
            onClick={toggle3D}
          >
            3D
          </Chip>
        </SlotD>

        <SlotC
          open={!!selected}
          onClose={() => setSelected(null)}
          title={selected?.name ?? 'No selection'}
          kicker={selected?.category}
        >
          <SlotCContent dashboard={dashboard} />
        </SlotC>

        <SlotE
          live={live}
          lastEventAt={trace?.updatedAt ?? undefined}
          lastEventSummary={
            trace?.currentStage
              ? `${trace.currentStage}`
              : dashboard
                ? `${candidateCount} candidates · ${sourceCount} sources mapped`
                : activeRunRef
                  ? 'Loading run…'
                  : 'No run yet. Start one to begin.'
          }
          verdict={
            verdictRaw ? (
              <button
                type="button"
                onClick={() => openModal('tribunal')}
                aria-label="Open tribunal"
                className="rounded-full focus-visible:outline-none focus-visible:shadow-focus-green"
              >
                <StatusPill variant={verdictVariant} size="md">
                  {verdictRaw}
                </StatusPill>
              </button>
            ) : (
              <StatusPill variant="run-active" size="md">
                {live ? 'Live' : activeRunRef ? 'Idle' : 'No run'}
              </StatusPill>
            )
          }
          phases={<PipelinePhases trace={trace} />}
          activity={<EventStream trace={trace} />}
        />

        <SiteFAB
          onChatOpen={() => openModal('chat')}
          onHelpOpen={() => openModal('memo')}
        />

        <ModalSheets dashboard={dashboard} />
        <StartRunSheet open={startSheetOpen} onClose={() => setStartSheetOpen(false)} />
        <DiscoverySheet
          open={discoverySheetOpen}
          onClose={() => setDiscoverySheetOpen(false)}
          runRef={activeRunRef}
          candidates={dashboard?.discovery?.candidates ?? []}
        />
      </main>
    </div>
  );
}
