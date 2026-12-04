'use client';

/**
 * INFINRG · Phase 5 — CandidatesTable
 *
 * Shows every sitescout candidate with rich detail: capacity, score,
 * provider, treatability, approval state. Per-row Approve / Reject /
 * Needs-review actions and a bulk-approve helper.
 */
import { useMemo, useState } from 'react';
import {
  Check,
  X as XIcon,
  AlertTriangle,
  ExternalLink,
  ChevronRight,
  Sparkles,
} from 'lucide-react';
import { Chip } from '@/components/ui-v2/Chip';
import { Button } from '@/components/ui-v2/Button';
import { IconButton } from '@/components/ui-v2/IconButton';
import { EmptyState } from '@/components/ui-v2/EmptyState';
import { useDiscoveryReview, type ApprovalState } from '@/lib/runs/useDiscoveryReview';
import { useSiteV2Store } from '@/lib/site/selectionStore';
import type { SiteDiscoveryCandidate } from '@/lib/siteDashboardAdapter';
import { cn } from '@/lib/utils';

export interface CandidatesTableProps {
  runRef: string | null;
  candidates: SiteDiscoveryCandidate[];
}

type FilterMode = 'all' | 'pending' | 'approved' | 'rejected';

function chipVariantFor(state?: string | null): 'proceed' | 'halt' | 'conditional' | 'neutral' {
  const s = (state ?? 'pending_review').toLowerCase();
  if (s === 'approved') return 'proceed';
  if (s === 'rejected') return 'halt';
  if (s === 'needs_review') return 'conditional';
  return 'neutral';
}

function scoreColor(score: number | null | undefined): string {
  const v = score ?? 0;
  if (v >= 0.6) return 'bg-brand-green-500';
  if (v >= 0.3) return 'bg-signal-conditional';
  return 'bg-signal-halt';
}

function fmtCapacity(value: unknown): string {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return '—';
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k t/mo`;
  return `${n.toFixed(0)} t/mo`;
}

export function CandidatesTable({ runRef, candidates }: CandidatesTableProps) {
  const review = useDiscoveryReview(runRef);
  const { setSelected, selected } = useSiteV2Store();
  const [filter, setFilter] = useState<FilterMode>('all');

  const filtered = useMemo(() => {
    let list = candidates;
    if (filter === 'pending') list = list.filter((c) => !c.approval_state || c.approval_state === 'pending_review');
    else if (filter === 'approved') list = list.filter((c) => c.approval_state === 'approved');
    else if (filter === 'rejected') list = list.filter((c) => c.approval_state === 'rejected');
    return [...list].sort((a, b) => (b.confidence_score ?? 0) - (a.confidence_score ?? 0));
  }, [candidates, filter]);

  const counts = useMemo(
    () => ({
      total: candidates.length,
      approved: candidates.filter((c) => c.approval_state === 'approved').length,
      pending: candidates.filter((c) => !c.approval_state || c.approval_state === 'pending_review').length,
      rejected: candidates.filter((c) => c.approval_state === 'rejected').length,
    }),
    [candidates],
  );

  const setApproval = (id: string, state: ApprovalState) =>
    review.mutate([{ candidateId: id, approvalState: state }]);

  const bulkApproveHighConfidence = () => {
    const targets = candidates
      .filter((c) => (c.confidence_score ?? 0) >= 0.6)
      .filter((c) => !c.approval_state || c.approval_state === 'pending_review')
      .map((c) => ({ candidateId: c.candidate_id, approvalState: 'approved' as const }));
    if (targets.length === 0) return;
    review.mutate(targets);
  };

  const bulkApproveAll = () => {
    const targets = candidates
      .filter((c) => !c.approval_state || c.approval_state === 'pending_review')
      .map((c) => ({ candidateId: c.candidate_id, approvalState: 'approved' as const }));
    if (targets.length === 0) return;
    review.mutate(targets);
  };

  const bulkRejectLow = () => {
    const targets = candidates
      .filter((c) => (c.confidence_score ?? 0) < 0.3)
      .filter((c) => !c.approval_state || c.approval_state === 'pending_review')
      .map((c) => ({ candidateId: c.candidate_id, approvalState: 'rejected' as const }));
    if (targets.length === 0) return;
    review.mutate(targets);
  };

  if (candidates.length === 0) {
    return (
      <EmptyState
        icon={<Sparkles size={32} strokeWidth={1.25} />}
        title="No candidates yet."
        description="The SiteScout pipeline emits candidates as it runs. They will appear here for approval before optimisation."
      />
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <header className="flex flex-wrap items-center gap-2">
        <Chip variant="neutral" size="md">{counts.total} total</Chip>
        <Chip variant="proceed" size="md" prefix={<Check size={12} strokeWidth={1.5} />}>{counts.approved} approved</Chip>
        <Chip variant="conditional" size="md">{counts.pending} pending</Chip>
        {counts.rejected > 0 ? (
          <Chip variant="halt" size="md" prefix={<XIcon size={12} strokeWidth={1.5} />}>{counts.rejected} rejected</Chip>
        ) : null}
        <div className="ml-auto flex flex-wrap items-center gap-1.5">
          <Button
            size="xs"
            variant="ghost"
            onClick={bulkRejectLow}
            loading={review.isPending}
          >
            Reject &lt; 0.3
          </Button>
          <Button
            size="xs"
            variant="tonal"
            onClick={bulkApproveHighConfidence}
            loading={review.isPending}
          >
            Approve ≥ 0.6
          </Button>
          <Button
            size="xs"
            variant="primary"
            onClick={bulkApproveAll}
            loading={review.isPending}
            disabled={counts.pending === 0}
          >
            Approve all pending
          </Button>
        </div>
      </header>

      <div className="-mx-1 flex flex-wrap gap-1.5 px-1">
        {(['all', 'pending', 'approved', 'rejected'] as const).map((f) => (
          <Chip
            key={f}
            interactive
            selected={filter === f}
            variant="neutral"
            size="sm"
            onClick={() => setFilter(f)}
          >
            {f === 'all' ? 'All' : f === 'pending' ? 'Pending' : f === 'approved' ? 'Approved' : 'Rejected'}
          </Chip>
        ))}
      </div>

      <ul role="list" className="-mx-1 flex flex-col gap-1.5 px-1">
        {filtered.map((c) => {
          const isSelected = selected?.id === c.candidate_id;
          const score = c.confidence_score ?? 0;
          return (
            <li
              key={c.candidate_id}
              className={cn(
                'group relative rounded-md border border-border-subtle bg-surface-sheet p-3 transition-colors duration-micro',
                isSelected && 'border-brand-green-500 ring-1 ring-brand-green-300',
                'hover:border-border-strong',
              )}
            >
              <button
                type="button"
                onClick={() =>
                  setSelected({
                    id: c.candidate_id,
                    category:
                      c.category === 'poultry' ? 'poultry' :
                      c.category === 'port' ? 'port' : 'pome',
                    name: c.company_name || c.location_label || c.candidate_id,
                    lat: c.lat ?? undefined,
                    lon: c.lon ?? undefined,
                    payload: c as unknown as Record<string, unknown>,
                  })
                }
                className="block w-full text-left focus-visible:outline-none focus-visible:shadow-focus-green rounded-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-body-sm font-medium text-text-primary">
                      {c.company_name || c.location_label}
                    </p>
                    <p className="truncate text-caption-sm text-text-muted">
                      {c.location_label}
                    </p>
                  </div>
                  <Chip variant={chipVariantFor(c.approval_state)} size="sm">
                    {(c.approval_state ?? 'pending_review').replace('_', ' ')}
                  </Chip>
                </div>
                <div className="mt-2 grid grid-cols-3 gap-2 text-caption-sm">
                  <span className="text-text-muted">
                    Capacity <span className="font-mono text-text-primary tabular-nums-strict">{fmtCapacity(c.estimated_waste_tons_monthly)}</span>
                  </span>
                  <span className="text-text-muted">
                    Score
                  </span>
                  <span className="text-text-muted">
                    Provider <span className="text-text-primary">{c.provider ?? '—'}</span>
                  </span>
                </div>
                <div className="mt-1 grid grid-cols-3 items-center gap-2">
                  <span aria-hidden="true" />
                  <div className="flex items-center gap-1.5">
                    <div className="h-1 flex-1 rounded-full bg-stone-200">
                      <div
                        className={cn('h-1 rounded-full', scoreColor(score))}
                        style={{ width: `${Math.min(100, Math.max(0, score * 100))}%` }}
                      />
                    </div>
                    <span className="font-mono text-caption-xs text-text-muted tabular-nums-strict">
                      {(score * 100).toFixed(0)}
                    </span>
                  </div>
                  <span aria-hidden="true" />
                </div>
              </button>

              <div className="mt-2 flex items-center gap-1.5">
                <IconButton
                  aria-label="Approve"
                  size="sm"
                  variant="ghost"
                  onClick={() => setApproval(c.candidate_id, 'approved')}
                  tooltip="Approve"
                  className={cn(
                    c.approval_state === 'approved'
                      ? 'bg-signal-proceed-soft text-brand-green-700'
                      : 'text-text-muted hover:text-brand-green-700',
                  )}
                >
                  <Check size={14} strokeWidth={1.75} />
                </IconButton>
                <IconButton
                  aria-label="Needs review"
                  size="sm"
                  variant="ghost"
                  onClick={() => setApproval(c.candidate_id, 'needs_review')}
                  tooltip="Needs review"
                  className={cn(
                    c.approval_state === 'needs_review'
                      ? 'bg-signal-conditional-soft text-stone-900'
                      : 'text-text-muted hover:text-signal-conditional',
                  )}
                >
                  <AlertTriangle size={14} strokeWidth={1.75} />
                </IconButton>
                <IconButton
                  aria-label="Reject"
                  size="sm"
                  variant="ghost"
                  onClick={() => setApproval(c.candidate_id, 'rejected')}
                  tooltip="Reject"
                  className={cn(
                    c.approval_state === 'rejected'
                      ? 'bg-signal-halt-soft text-signal-halt'
                      : 'text-text-muted hover:text-signal-halt',
                  )}
                >
                  <XIcon size={14} strokeWidth={1.75} />
                </IconButton>
                {c.evidence_link ? (
                  <a
                    href={c.evidence_link}
                    target="_blank"
                    rel="noreferrer noopener"
                    onClick={(e) => e.stopPropagation()}
                    className="ml-auto inline-flex items-center gap-1 rounded-sm px-2 py-1 text-caption-sm text-text-muted hover:text-text-primary"
                  >
                    Evidence <ExternalLink size={12} strokeWidth={1.5} />
                  </a>
                ) : (
                  <ChevronRight
                    size={14}
                    strokeWidth={1.5}
                    className="ml-auto text-text-muted opacity-0 group-hover:opacity-100"
                  />
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
