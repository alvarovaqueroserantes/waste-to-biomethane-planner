'use client';

/**
 * INFINRG · Phase 5 — DiscoverySheet
 *
 * Modal sheet hosting the full CandidatesTable for bulk review. Opens
 * from Slot B "Review candidates" CTA. Closes on Esc or X.
 */
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetBody,
} from '@/components/ui-v2/Sheet';
import { CandidatesTable } from './CandidatesTable';
import type { SiteDiscoveryCandidate } from '@/lib/siteDashboardAdapter';

export interface DiscoverySheetProps {
  open: boolean;
  onClose: () => void;
  runRef: string | null;
  candidates: SiteDiscoveryCandidate[];
}

export function DiscoverySheet({ open, onClose, runRef, candidates }: DiscoverySheetProps) {
  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent position="right" size="xl" className="flex flex-col">
        <SheetHeader className="border-b-0 pb-2">
          <div>
            <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
              Discovery
            </p>
            <SheetTitle>Review candidates.</SheetTitle>
            <p className="mt-2 font-humanist text-[14px] leading-relaxed text-text-secondary">
              Approve the sites the platform should consider. Reject the rest.
              The optimisation pipeline runs on your approvals.
            </p>
          </div>
        </SheetHeader>
        <SheetBody>
          <CandidatesTable runRef={runRef} candidates={candidates} />
        </SheetBody>
      </SheetContent>
    </Sheet>
  );
}
