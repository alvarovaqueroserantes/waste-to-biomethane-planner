'use client';

/**
 * INFINRG · Phase 5 — Slot C info-card body
 *
 * Four tabs (Overview / Evidence / Field ops / Risk). When a discovery
 * candidate is selected, Overview exposes every field sitescout
 * recorded: capacity, scores, provider, treatability, contact priority,
 * reasoning, matched queries, evidence link, plus inline approval
 * actions wired to /api/site_scout.
 */
import {
  Eye,
  MapPin,
  ClipboardCheck,
  AlertTriangle,
  ExternalLink,
  Check,
  X as XIcon,
  AlertCircle,
} from 'lucide-react';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui-v2/Tabs';
import { Button } from '@/components/ui-v2/Button';
import { EmptyState } from '@/components/ui-v2/EmptyState';
import { Chip } from '@/components/ui-v2/Chip';
import { IconButton } from '@/components/ui-v2/IconButton';
import { useSiteV2Store } from '@/lib/site/selectionStore';
import { useDiscoveryReview, type ApprovalState } from '@/lib/runs/useDiscoveryReview';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { cn } from '@/lib/utils';

function fmtCapacity(value: unknown): string {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return '—';
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k t/mo`;
  return `${n.toFixed(0)} t/mo`;
}

function approvalVariant(state?: string | null): 'proceed' | 'halt' | 'conditional' | 'neutral' {
  const s = (state ?? 'pending_review').toLowerCase();
  if (s === 'approved') return 'proceed';
  if (s === 'rejected') return 'halt';
  if (s === 'needs_review') return 'conditional';
  return 'neutral';
}

function ScoreBar({ label, value }: { label: string; value: number }) {
  const pct = Math.min(100, Math.max(0, value * 100));
  const tone =
    value >= 0.6 ? 'bg-brand-green-500' :
    value >= 0.3 ? 'bg-signal-conditional' :
    'bg-signal-halt';
  return (
    <div>
      <div className="flex items-center justify-between">
        <span className="text-caption-xs font-medium uppercase tracking-[0.12em] text-text-muted">{label}</span>
        <span className="font-mono text-caption-sm text-text-primary tabular-nums-strict">{pct.toFixed(0)}</span>
      </div>
      <div className="mt-1 h-1.5 rounded-full bg-stone-200">
        <div className={cn('h-1.5 rounded-full transition-[width] duration-medium', tone)} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function KV({ label, value, mono = false }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-border-subtle py-2 last:border-b-0">
      <span className="text-caption-sm text-text-muted">{label}</span>
      <span className={cn('text-body-sm text-text-primary text-right', mono && 'font-mono tabular-nums-strict')}>
        {value ?? '—'}
      </span>
    </div>
  );
}

export function SlotCContent({ dashboard }: { dashboard?: SiteDashboardResponse }) {
  const { selected, openModal } = useSiteV2Store();
  const review = useDiscoveryReview(dashboard?.runRef ?? null);

  if (!selected) {
    return (
      <div className="p-4">
        <EmptyState
          icon={<MapPin size={32} strokeWidth={1.25} />}
          title="Select a site on the map."
          description="The card populates with capacity, scoring, evidence, field ops, and risk."
        />
      </div>
    );
  }

  const candidate = dashboard?.discovery?.candidates?.find(
    (c) => c.candidate_id === selected.id,
  );
  const mapSource = dashboard?.map?.sources?.find((s) => s.id === selected.id);
  const facility = dashboard?.map?.facilities?.find((f) => f.nodeId === selected.id);
  const tribunal = dashboard?.tribunal;

  const isCandidate = !!candidate;
  const isFacility = !!facility;

  const setApproval = (state: ApprovalState) => {
    if (!candidate) return;
    review.mutate([{ candidateId: candidate.candidate_id, approvalState: state }]);
  };

  return (
    <Tabs defaultValue="overview" className="flex h-full flex-col">
      <TabsList className="border-b border-border-subtle px-4 pt-2">
        <TabsTrigger value="overview">
          <span className="inline-flex items-center gap-1.5">
            <Eye size={12} strokeWidth={1.5} /> Overview
          </span>
        </TabsTrigger>
        <TabsTrigger value="evidence">Evidence</TabsTrigger>
        <TabsTrigger value="fieldops">
          <span className="inline-flex items-center gap-1.5">
            <ClipboardCheck size={12} strokeWidth={1.5} /> Field ops
          </span>
        </TabsTrigger>
        <TabsTrigger value="risk">
          <span className="inline-flex items-center gap-1.5">
            <AlertTriangle size={12} strokeWidth={1.5} /> Risk
          </span>
        </TabsTrigger>
      </TabsList>

      <TabsContent value="overview" className="flex-1 overflow-y-auto p-4">
        <div className="space-y-4">
          <div className="flex flex-wrap gap-1.5">
            <Chip variant="brand" size="sm">{selected.category.toUpperCase()}</Chip>
            {candidate?.treatability ? (
              <Chip variant="neutral" size="sm">treatability · {candidate.treatability}</Chip>
            ) : null}
            {candidate?.handling_difficulty ? (
              <Chip variant="neutral" size="sm">handling · {candidate.handling_difficulty}</Chip>
            ) : null}
            {candidate?.contact_priority ? (
              <Chip variant="conditional" size="sm">priority · {candidate.contact_priority}</Chip>
            ) : null}
            {candidate?.approval_state ? (
              <Chip variant={approvalVariant(candidate.approval_state)} size="sm">
                {candidate.approval_state.replace('_', ' ')}
              </Chip>
            ) : null}
          </div>

          {selected.lat != null && selected.lon != null ? (
            <p className="font-mono text-caption-sm text-text-muted">
              {selected.lat.toFixed(4)}, {selected.lon.toFixed(4)}
            </p>
          ) : null}

          {/* Scoring */}
          {isCandidate ? (
            <div className="grid grid-cols-1 gap-3 rounded-md border border-border-subtle bg-stone-50 p-3">
              {candidate.confidence_score != null ? (
                <ScoreBar label="Confidence" value={candidate.confidence_score} />
              ) : null}
              {candidate.waste_relevance_score != null ? (
                <ScoreBar label="Waste relevance" value={candidate.waste_relevance_score} />
              ) : null}
            </div>
          ) : null}

          {/* Numbers */}
          <div>
            {isCandidate ? (
              <>
                <KV label="Capacity" value={fmtCapacity(candidate.estimated_waste_tons_monthly)} mono />
                <KV label="Provider" value={candidate.provider ?? '—'} />
                <KV label="Source type" value={candidate.source_type ?? '—'} />
                <KV label="Scoring mode" value={candidate.scoring_mode ?? '—'} />
                {candidate.thermo_role ? <KV label="Thermo role" value={candidate.thermo_role} /> : null}
                {candidate.optimizer_category ? <KV label="Optimizer cat." value={candidate.optimizer_category} /> : null}
                {candidate.matched_target_id ? <KV label="Matched target" value={candidate.matched_target_id} mono /> : null}
              </>
            ) : isFacility ? (
              <>
                <KV label="Role" value={facility.role} />
                {facility.rank != null ? <KV label="Rank" value={`#${facility.rank}`} mono /> : null}
                <KV label="Type" value={selected.category} />
              </>
            ) : mapSource ? (
              <>
                <KV label="Capacity" value={fmtCapacity(mapSource.capacityTons)} mono />
                <KV label="Provider" value={mapSource.provider ?? '—'} />
                <KV label="SiteScout" value={mapSource.siteScoutDiscovered ? 'Yes' : 'No'} />
                <KV label="Promoted" value={mapSource.mapsCandidatePromoted ? 'Yes' : 'No'} />
              </>
            ) : (
              <KV label="Type" value={selected.category} />
            )}
          </div>

          {/* Reasoning */}
          {candidate?.reasoning ? (
            <div>
              <p className="mb-1 text-caption-xs font-medium uppercase tracking-[0.12em] text-text-muted">
                Reasoning
              </p>
              <p className="text-body-sm text-text-secondary">{candidate.reasoning}</p>
            </div>
          ) : null}

          {/* Matched queries */}
          {candidate?.matched_queries && candidate.matched_queries.length > 0 ? (
            <div>
              <p className="mb-1 text-caption-xs font-medium uppercase tracking-[0.12em] text-text-muted">
                Matched queries
              </p>
              <div className="flex flex-wrap gap-1">
                {candidate.matched_queries.slice(0, 6).map((q, i) => (
                  <Chip key={i} variant="neutral" size="sm">
                    {q}
                  </Chip>
                ))}
                {candidate.matched_queries.length > 6 ? (
                  <Chip variant="neutral" size="sm">+{candidate.matched_queries.length - 6}</Chip>
                ) : null}
              </div>
            </div>
          ) : null}

          {/* Inline approval actions for candidates */}
          {isCandidate ? (
            <div className="rounded-md border border-border-subtle bg-surface-sheet p-2">
              <p className="px-1 pb-1 text-caption-xs font-medium uppercase tracking-[0.12em] text-text-muted">
                Approve this candidate
              </p>
              <div className="flex items-center gap-1.5">
                <IconButton
                  aria-label="Approve"
                  tooltip="Approve"
                  size="md"
                  variant="ghost"
                  onClick={() => setApproval('approved')}
                  className={cn(
                    candidate.approval_state === 'approved'
                      ? 'bg-signal-proceed-soft text-brand-green-700'
                      : 'text-text-muted hover:text-brand-green-700',
                  )}
                >
                  <Check size={16} strokeWidth={1.75} />
                </IconButton>
                <IconButton
                  aria-label="Needs review"
                  tooltip="Needs review"
                  size="md"
                  variant="ghost"
                  onClick={() => setApproval('needs_review')}
                  className={cn(
                    candidate.approval_state === 'needs_review'
                      ? 'bg-signal-conditional-soft text-stone-900'
                      : 'text-text-muted hover:text-signal-conditional',
                  )}
                >
                  <AlertCircle size={16} strokeWidth={1.75} />
                </IconButton>
                <IconButton
                  aria-label="Reject"
                  tooltip="Reject"
                  size="md"
                  variant="ghost"
                  onClick={() => setApproval('rejected')}
                  className={cn(
                    candidate.approval_state === 'rejected'
                      ? 'bg-signal-halt-soft text-signal-halt'
                      : 'text-text-muted hover:text-signal-halt',
                  )}
                >
                  <XIcon size={16} strokeWidth={1.75} />
                </IconButton>
                {candidate.evidence_link ? (
                  <a
                    href={candidate.evidence_link}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="ml-auto inline-flex items-center gap-1 rounded-sm px-2 py-1 text-caption-sm text-text-muted hover:text-text-primary"
                  >
                    Evidence <ExternalLink size={12} strokeWidth={1.5} />
                  </a>
                ) : null}
              </div>
            </div>
          ) : null}

          {tribunal?.memo ? (
            <Button variant="tonal" size="sm" onClick={() => openModal('memo')}>
              Open Memo
            </Button>
          ) : null}
        </div>
      </TabsContent>

      <TabsContent value="evidence" className="flex-1 overflow-y-auto p-4">
        {candidate?.evidence_link ? (
          <div className="space-y-3">
            <a
              href={candidate.evidence_link}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex items-center gap-1.5 text-body-sm text-brand-green-700 underline-offset-2 hover:underline"
            >
              Open evidence source <ExternalLink size={14} strokeWidth={1.5} />
            </a>
            {candidate.reasoning ? (
              <p className="text-body-sm text-text-secondary">{candidate.reasoning}</p>
            ) : null}
          </div>
        ) : (
          <EmptyState
            icon={<Eye size={32} strokeWidth={1.25} />}
            title="No evidence link recorded."
            description="SiteScout did not surface a source URL for this candidate."
          />
        )}
      </TabsContent>

      <TabsContent value="fieldops" className="flex-1 overflow-y-auto p-4">
        <EmptyState
          icon={<ClipboardCheck size={32} strokeWidth={1.25} />}
          title={isCandidate ? `Field-ops checklist for ${candidate.company_name}` : 'Field-ops checklist'}
          description="Pre-visit checklist, contacts, and access notes generate after the Tribunal signs the verdict."
        />
      </TabsContent>

      <TabsContent value="risk" className="flex-1 overflow-y-auto p-4">
        {tribunal?.recommendation ? (
          <div className="space-y-3">
            <Chip variant={tribunal.recommendation === 'PROCEED' ? 'proceed' : tribunal.recommendation === 'HALT' ? 'halt' : 'conditional'} size="sm">
              Tribunal · {tribunal.recommendation}
            </Chip>
            <p className="text-body-sm text-text-secondary">
              Open the Tribunal Theater for the full verdict, dissents, and policy decisions.
            </p>
            <Button variant="tonal" size="sm" onClick={() => openModal('tribunal')}>
              Open Tribunal
            </Button>
          </div>
        ) : (
          <EmptyState
            icon={<AlertTriangle size={32} strokeWidth={1.25} />}
            title="No risk flags."
            description="Tribunal hasn't deliberated yet."
          />
        )}
      </TabsContent>
    </Tabs>
  );
}
