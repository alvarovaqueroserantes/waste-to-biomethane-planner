'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { BarChart2, CheckCircle2, ChevronDown, ChevronUp, ExternalLink, Filter, GitCompare, MapPin, ShieldCheck, Waves, XCircle } from 'lucide-react';
import type { SiteDiscoveryCandidate } from '@/lib/siteDashboardAdapter';
import { useDashboardStore } from '@/store/useDashboardStore';
import { cn } from '@/lib/utils';
import { CandidateComparisonDrawer } from './CandidateComparisonDrawer';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';

interface DiscoveryPanelProps {
  candidates: SiteDiscoveryCandidate[];
  activeRunRef: string | null;
  loading?: boolean;
  anchorLat?: number | null;
  anchorLon?: number | null;
  onReview: (candidateId: string, approvalState: 'approved' | 'rejected' | 'needs_review') => void;
  onSelectCandidate?: (candidateId: string) => void;
}

type SortMode = 'composite' | 'manual';

interface Filters {
  provider: string | null;
  treatability: string | null;
  approvalState: string | null;
  minWaste: number | null;
}

function treatabilityScore(t?: string | null): number {
  if (!t) return 0.5;
  const lower = t.toLowerCase();
  if (lower.includes('high')) return 1.0;
  if (lower.includes('medium') || lower.includes('moderate')) return 0.6;
  if (lower.includes('low')) return 0.3;
  return 0.5;
}

function compositeScore(c: SiteDiscoveryCandidate): number {
  return (c.confidence_score ?? 0) * 0.4 + (c.waste_relevance_score ?? 0) * 0.4 + treatabilityScore(c.treatability) * 0.2;
}

export function DiscoveryPanel({ candidates, activeRunRef, loading, anchorLat, anchorLon, onReview, onSelectCandidate }: DiscoveryPanelProps) {
  const selectedNodeId = useDashboardStore((s) => s.selectedNodeId);
  const showToast = useDashboardStore((s) => s.showToast);

  const [sortMode, setSortMode] = useState<SortMode>('composite');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [filters, setFilters] = useState<Filters>({ provider: null, treatability: null, approvalState: null, minWaste: null });
  const [selectedForComparison, setSelectedForComparison] = useState<string[]>([]);
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Undo stack ref: tracks the last review action per candidate
  const undoRef = useRef<{ candidateId: string; previousState: string | null | undefined } | null>(null);

  const cardRefs = useRef<Record<string, HTMLElement | null>>({});

  // Sync map selection → scroll DiscoveryPanel card into view
  useEffect(() => {
    if (!selectedNodeId) return;
    const el = cardRefs.current[selectedNodeId];
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [selectedNodeId]);

  const approved = candidates.filter((c) => c.approval_state === 'approved').length;
  const rejected = candidates.filter((c) => c.approval_state === 'rejected').length;
  const pending = candidates.filter((c) => !c.approval_state || c.approval_state === 'pending_review').length;

  // Derived provider/treatability unique values for filter options
  const uniqueProviders = useMemo(() => Array.from(new Set(candidates.map((c) => c.provider).filter(Boolean))), [candidates]);
  const uniqueTreatabilities = useMemo(() => Array.from(new Set(candidates.map((c) => c.treatability).filter(Boolean))), [candidates]);

  const activeFilterCount = Object.values(filters).filter(Boolean).length;

  const filteredAndSorted = useMemo(() => {
    let list = [...candidates];
    if (filters.provider) list = list.filter((c) => c.provider === filters.provider);
    if (filters.treatability) list = list.filter((c) => c.treatability === filters.treatability);
    if (filters.approvalState) list = list.filter((c) => (c.approval_state ?? 'pending_review') === filters.approvalState);
    if (filters.minWaste != null) list = list.filter((c) => (c.estimated_waste_tons_monthly ?? 0) >= (filters.minWaste ?? 0));
    if (sortMode === 'composite') list = [...list].sort((a, b) => compositeScore(b) - compositeScore(a));
    return list;
  }, [candidates, filters, sortMode]);

  const handleApproveAll = () => {
    candidates
      .filter((c) => !c.approval_state || c.approval_state === 'pending_review')
      .forEach((c) => {
        undoRef.current = { candidateId: c.candidate_id, previousState: c.approval_state };
        onReview(c.candidate_id, 'approved');
      });
  };

  const handleBatchRejectLow = () => {
    const low = candidates.filter((c) => (c.confidence_score ?? 0) < 0.4 && (!c.approval_state || c.approval_state === 'pending_review'));
    low.forEach((c) => onReview(c.candidate_id, 'rejected'));
    if (low.length > 0) showToast({ type: 'info', message: `Rejected ${low.length} low-confidence candidate${low.length > 1 ? 's' : ''}.`, duration: 4000 });
  };

  const handleReviewWithUndo = (candidateId: string, approvalState: 'approved' | 'rejected' | 'needs_review') => {
    const prev = candidates.find((c) => c.candidate_id === candidateId)?.approval_state;
    undoRef.current = { candidateId, previousState: prev };
    onReview(candidateId, approvalState);
    showToast({
      type: 'success',
      message: `Candidate ${approvalState.replace(/_/g, ' ')}.`,
      duration: 5000,
      action: {
        label: 'Undo',
        onClick: () => {
          if (undoRef.current && undoRef.current.candidateId === candidateId) {
            onReview(candidateId, (undoRef.current.previousState as 'approved' | 'rejected' | 'needs_review') ?? 'pending_review' as 'approved' | 'rejected' | 'needs_review');
            undoRef.current = null;
          }
        },
      },
    });
  };

  const toggleComparison = (id: string) => {
    setSelectedForComparison((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 3) return prev; // max 3
      return [...prev, id];
    });
  };

  return (
    <TooltipProvider>
      <section className="flex flex-col rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-sm" style={{ minHeight: 560, maxHeight: 720 }}>
        {/* Fixed header */}
        <div className="flex-shrink-0 border-b border-slate-100 dark:border-slate-700 px-5 py-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Discovery Board</p>
              <p className="mt-1 text-xs font-semibold text-slate-700 dark:text-slate-300">
                {activeRunRef ? `${candidates.length} candidates staged` : 'Select or create a run to populate candidates'}
              </p>
            </div>
            <div className="flex flex-shrink-0 items-center gap-2">
              {selectedForComparison.length >= 2 && (
                <button
                  onClick={() => setDrawerOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-violet-200 dark:border-violet-800/30 bg-violet-50 dark:bg-violet-900/20 px-3 py-2 text-[10px] font-black uppercase tracking-widest text-violet-700 dark:text-violet-400 transition hover:bg-violet-100 dark:hover:bg-violet-900/30"
                >
                  <GitCompare className="h-3.5 w-3.5" />
                  Compare {selectedForComparison.length}
                </button>
              )}
              {pending > 0 && (
                <button
                  onClick={handleApproveAll}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-2 text-[10px] font-black uppercase tracking-widest text-white transition hover:bg-emerald-700 active:scale-95"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Approve All
                </button>
              )}
            </div>
          </div>

          {/* Stats strip */}
          {candidates.length > 0 && (
            <div className="mt-3 flex items-center gap-2">
              <div className="flex flex-1 gap-2">
                <StatChip label="Total" value={candidates.length} color="slate" />
                <StatChip label="Approved" value={approved} color="emerald" />
                <StatChip label="Pending" value={pending} color="amber" />
                <StatChip label="Rejected" value={rejected} color="rose" />
              </div>
            </div>
          )}

          {/* Sort + filter controls */}
          {candidates.length > 0 && (
            <div className="mt-3 flex items-center gap-2">
              <button
                onClick={() => setSortMode((m) => m === 'composite' ? 'manual' : 'composite')}
                className={cn(
                  'inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[10px] font-bold transition',
                  sortMode === 'composite'
                    ? 'border-sky-200 dark:border-sky-800/30 bg-sky-50 dark:bg-sky-900/20 text-sky-700 dark:text-sky-400'
                    : 'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-500 dark:text-slate-400 hover:border-slate-300 dark:hover:border-slate-600',
                )}
              >
                <BarChart2 className="h-3 w-3" />
                {sortMode === 'composite' ? 'Auto-ranked' : 'Manual order'}
              </button>
              <button
                onClick={() => setFiltersOpen((o) => !o)}
                className={cn(
                  'inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[10px] font-bold transition',
                  filtersOpen || activeFilterCount > 0
                    ? 'border-violet-200 dark:border-violet-800/30 bg-violet-50 dark:bg-violet-900/20 text-violet-700 dark:text-violet-400'
                    : 'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-500 dark:text-slate-400 hover:border-slate-300 dark:hover:border-slate-600',
                )}
              >
                <Filter className="h-3 w-3" />
                Filters
                {activeFilterCount > 0 && (
                  <span className="ml-0.5 rounded-full bg-violet-600 px-1.5 py-0 text-[9px] text-white">{activeFilterCount}</span>
                )}
                {filtersOpen ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
              </button>
              {pending > 0 && (
                <button
                  onClick={handleBatchRejectLow}
                  className="ml-auto inline-flex items-center gap-1 rounded-lg border border-rose-100 dark:border-rose-800/30 bg-rose-50 dark:bg-rose-900/20 px-2 py-1 text-[10px] font-bold text-rose-600 dark:text-rose-400 transition hover:bg-rose-100 dark:hover:bg-rose-900/30"
                >
                  <XCircle className="h-3 w-3" />
                  Reject &lt;40%
                </button>
              )}
            </div>
          )}

          {/* Filter bar */}
          {filtersOpen && candidates.length > 0 && (
            <div className="mt-3 grid gap-2 rounded-xl border border-violet-100 dark:border-violet-800/30 bg-violet-50/40 dark:bg-violet-900/20 p-3 sm:grid-cols-2">
              <FilterSelect
                label="Provider"
                value={filters.provider}
                options={uniqueProviders as string[]}
                onChange={(v) => setFilters((f) => ({ ...f, provider: v }))}
              />
              <FilterSelect
                label="Treatability"
                value={filters.treatability}
                options={uniqueTreatabilities as string[]}
                onChange={(v) => setFilters((f) => ({ ...f, treatability: v }))}
              />
              <FilterSelect
                label="Approval State"
                value={filters.approvalState}
                options={['approved', 'rejected', 'pending_review', 'needs_review']}
                onChange={(v) => setFilters((f) => ({ ...f, approvalState: v }))}
              />
              <label className="block">
                <span className="text-[9px] font-black uppercase tracking-widest text-violet-600">Min Waste (t/mo)</span>
                <input
                  type="number"
                  min={0}
                  placeholder="e.g. 100"
                  value={filters.minWaste ?? ''}
                  onChange={(e) => setFilters((f) => ({ ...f, minWaste: e.target.value ? Number(e.target.value) : null }))}
                  className="mt-1 h-8 w-full rounded-lg border border-violet-200 dark:border-violet-800/30 bg-white dark:bg-slate-900 px-2 text-xs font-semibold text-slate-900 dark:text-slate-100 outline-none focus:border-violet-400"
                />
              </label>
              {activeFilterCount > 0 && (
                <button
                  onClick={() => setFilters({ provider: null, treatability: null, approvalState: null, minWaste: null })}
                  className="col-span-full text-[10px] font-bold text-violet-600 hover:underline text-center"
                >
                  Clear all filters
                </button>
              )}
            </div>
          )}
        </div>

        {/* Scrollable body */}
        <div className="flex-1 overflow-y-auto p-4">
          {loading ? (
            <EmptyState title="Loading candidates" text="Synchronising discovery registry for the selected run." />
          ) : candidates.length === 0 ? (
            <EmptyState title="No candidates staged" text="Run AI Discovery to populate external resource points around the selected plant." />
          ) : filteredAndSorted.length === 0 ? (
            <EmptyState title="No matches" text="Adjust or clear the active filters to see candidates." />
          ) : (
            <div className="space-y-3">
              {filteredAndSorted.map((candidate) => (
                <CandidateCard
                  key={candidate.candidate_id}
                  candidate={candidate}
                  isSelected={selectedNodeId === candidate.candidate_id}
                  isChecked={selectedForComparison.includes(candidate.candidate_id)}
                  onReview={handleReviewWithUndo}
                  onSelectCandidate={onSelectCandidate}
                  onToggleComparison={toggleComparison}
                  cardRef={(el) => { cardRefs.current[candidate.candidate_id] = el; }}
                />
              ))}
            </div>
          )}
        </div>

        {/* Comparison drawer */}
        {drawerOpen && (
          <CandidateComparisonDrawer
            candidates={candidates}
            selectedIds={selectedForComparison}
            anchorLat={anchorLat}
            anchorLon={anchorLon}
            onClose={() => setDrawerOpen(false)}
          />
        )}
      </section>
    </TooltipProvider>
  );
}

function CandidateCard({
  candidate,
  isSelected,
  isChecked,
  onReview,
  onSelectCandidate,
  onToggleComparison,
  cardRef,
}: {
  candidate: SiteDiscoveryCandidate;
  isSelected: boolean;
  isChecked: boolean;
  onReview: (id: string, state: 'approved' | 'rejected' | 'needs_review') => void;
  onSelectCandidate?: (id: string) => void;
  onToggleComparison: (id: string) => void;
  cardRef: (el: HTMLElement | null) => void;
}) {
  const confidence = candidate.confidence_score ?? 0;
  const wasteRelevance = candidate.waste_relevance_score ?? 0;
  const wasteTons = candidate.estimated_waste_tons_monthly;
  // Phase 17.9-C — let operators expand the full AI reasoning inline.
  // Pre-fix the panel used `line-clamp-2` which clipped 1200+ char
  // reasonings to ~120 chars and made operators believe no reasoning
  // was generated (run 20260511T162007Z complaint).
  const [reasoningExpanded, setReasoningExpanded] = useState(false);

  const confColor =
    confidence >= 0.75 ? 'bg-emerald-500' :
    confidence >= 0.5  ? 'bg-amber-400' :
                         'bg-rose-400';

  // Scoring breakdown for tooltip
  const providerScore = candidate.provider === 'maps' ? 'High (Maps API)' : candidate.provider === 'web' ? 'Medium (Web search)' : 'Standard';
  const wasteVolumeLabel = wasteTons != null ? (wasteTons > 500 ? 'High' : wasteTons > 100 ? 'Medium' : 'Low') : 'Unknown';
  const locationBand = confidence >= 0.75 ? 'Strong match' : confidence >= 0.5 ? 'Moderate match' : 'Weak match';
  const treatLabel = candidate.treatability ?? 'Unknown';

  return (
    <article
      ref={cardRef}
      className={cn(
        'rounded-2xl border bg-slate-50/70 dark:bg-slate-800/70 p-4 transition',
        isSelected && 'ring-2 ring-sky-400',
        candidate.approval_state === 'approved' ? 'border-emerald-200 dark:border-emerald-800/30 bg-emerald-50/40 dark:bg-emerald-900/20' :
        candidate.approval_state === 'rejected' ? 'border-rose-100 dark:border-rose-800/30 bg-rose-50/30 dark:bg-rose-900/20 opacity-70' :
        'border-slate-100 dark:border-slate-700 hover:border-slate-200 dark:hover:border-slate-600',
      )}
    >
      {/* Top row: name + state pill + compare checkbox */}
      <button className="w-full text-left" onClick={() => onSelectCandidate?.(candidate.candidate_id)}>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-black text-slate-900 dark:text-slate-100">
              {candidate.company_name || candidate.location_label || candidate.candidate_id}
            </p>
            <p className="mt-0.5 flex items-center gap-1 text-[11px] text-slate-500 dark:text-slate-400">
              <MapPin className="h-3 w-3 flex-shrink-0" />
              <span className="truncate">{candidate.location_label || 'Location pending'}</span>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <StatePill state={candidate.approval_state || 'pending_review'} />
          </div>
        </div>

        {/* Confidence bar with scoring breakdown tooltip */}
        <div className="mt-3">
          <Tooltip>
            <TooltipTrigger asChild>
              <div className="cursor-help">
                <div className="mb-1 flex items-center justify-between">
                  <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Confidence</span>
                  <span className="text-[11px] font-bold text-slate-700 dark:text-slate-300">{Math.round(confidence * 100)}%</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                  <div className={cn('h-full rounded-full transition-all', confColor)} style={{ width: `${confidence * 100}%` }} />
                </div>
              </div>
            </TooltipTrigger>
            <TooltipContent side="top" className="max-w-[240px] rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3 shadow-lg">
              <p className="mb-2 text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Score Breakdown</p>
              <div className="space-y-1">
                <ScoreRow label="Evidence Quality" value={providerScore} />
                <ScoreRow label="Waste Volume" value={wasteVolumeLabel} />
                <ScoreRow label="Location Match" value={locationBand} />
                <ScoreRow label="Regulatory Fit" value={treatLabel} />
              </div>
            </TooltipContent>
          </Tooltip>
        </div>

        {/* Metrics grid */}
        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <MiniMetric label="Provider" value={candidate.provider || 'unknown'} />
          <MiniMetric label="Role" value={candidate.thermo_role || candidate.category || 'source'} />
          <MiniMetric
            label="Waste / mo"
            value={wasteTons != null ? `${wasteTons.toLocaleString()} t` : 'n/a'}
            highlight={wasteTons != null && wasteTons > 500}
          />
          <MiniMetric
            label="Relevance"
            value={`${Math.round(wasteRelevance * 100)}%`}
            highlight={wasteRelevance >= 0.75}
          />
        </div>

        {/* Secondary metrics */}
        {(candidate.treatability || candidate.handling_difficulty) && (
          <div className="mt-2 grid grid-cols-2 gap-2">
            {candidate.treatability && <MiniMetric label="Treatability" value={candidate.treatability} />}
            {candidate.handling_difficulty && <MiniMetric label="Handling" value={candidate.handling_difficulty} />}
          </div>
        )}

        {/* Matched queries */}
        {candidate.matched_queries && candidate.matched_queries.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {candidate.matched_queries.slice(0, 4).map((q, i) => (
              <span key={i} className="inline-flex items-center gap-1 rounded-lg bg-sky-50 dark:bg-sky-900/20 px-2 py-0.5 text-[10px] font-semibold text-sky-700 dark:text-sky-400">
                <Waves className="h-2.5 w-2.5" />
                {q}
              </span>
            ))}
            {candidate.matched_queries.length > 4 && (
              <span className="rounded-lg bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[10px] text-slate-500 dark:text-slate-400">
                +{candidate.matched_queries.length - 4} more
              </span>
            )}
          </div>
        )}

      </button>

      {/* AI Reasoning — Phase 17.9-C: expandable. Backend now writes
          a ~1200-char Executive Brief per candidate, so we render a
          short preview by default and let operators tap to expand. */}
      {candidate.reasoning && (
        <div className="mt-3 rounded-xl border border-slate-200/60 dark:border-slate-700/60 bg-white/60 dark:bg-slate-900/40 p-3">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">
              AI Reasoning
            </p>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setReasoningExpanded((prev) => !prev);
              }}
              className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-sky-600 dark:text-sky-400 hover:text-sky-700 dark:hover:text-sky-300"
            >
              {reasoningExpanded ? (
                <>
                  <ChevronUp className="h-3 w-3" /> Collapse
                </>
              ) : (
                <>
                  <ChevronDown className="h-3 w-3" /> Show full
                </>
              )}
            </button>
          </div>
          <p
            className={cn(
              'mt-2 whitespace-pre-line text-[11px] leading-5 text-slate-600 dark:text-slate-300',
              !reasoningExpanded && 'line-clamp-3',
            )}
          >
            {candidate.reasoning}
          </p>
        </div>
      )}

      {/* Action row */}
      <div className="mt-3 flex items-center gap-2">
        <button
          onClick={() => onReview(candidate.candidate_id, 'approved')}
          disabled={candidate.approval_state === 'approved'}
          className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-2 text-[10px] font-black uppercase tracking-widest text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <ShieldCheck className="h-3.5 w-3.5" />
          Approve
        </button>
        <button
          onClick={() => onReview(candidate.candidate_id, 'rejected')}
          disabled={candidate.approval_state === 'rejected'}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-400 transition hover:border-rose-200 dark:hover:border-rose-800/30 hover:text-rose-600 dark:hover:text-rose-400 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <XCircle className="h-3.5 w-3.5" />
          Reject
        </button>
        {/* Compare toggle */}
        <button
          onClick={() => onToggleComparison(candidate.candidate_id)}
          title={isChecked ? 'Remove from comparison' : 'Add to comparison'}
          className={cn(
            'inline-flex items-center justify-center rounded-xl border px-3 py-2 text-[10px] font-black uppercase tracking-widest transition',
            isChecked
              ? 'border-violet-200 dark:border-violet-800/30 bg-violet-50 dark:bg-violet-900/20 text-violet-700 dark:text-violet-400 hover:bg-violet-100 dark:hover:bg-violet-900/30'
              : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-400 dark:text-slate-500 hover:border-violet-200 dark:hover:border-violet-800/30 hover:text-violet-600 dark:hover:text-violet-400',
          )}
        >
          <GitCompare className="h-3.5 w-3.5" />
        </button>
        {candidate.evidence_link && (
          <a
            href={candidate.evidence_link}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center justify-center rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-slate-500 dark:text-slate-400 transition hover:border-slate-300 dark:hover:border-slate-600 hover:text-slate-900 dark:hover:text-slate-100"
            title="Open evidence source"
          >
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
    </article>
  );
}

function FilterSelect({ label, value, options, onChange }: { label: string; value: string | null; options: string[]; onChange: (v: string | null) => void }) {
  return (
    <label className="block">
      <span className="text-[9px] font-black uppercase tracking-widest text-violet-600">{label}</span>
      <select
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value || null)}
        className="mt-1 h-8 w-full rounded-lg border border-violet-200 dark:border-violet-800/30 bg-white dark:bg-slate-900 px-2 text-xs font-semibold text-slate-900 dark:text-slate-100 outline-none focus:border-violet-400"
      >
        <option value="">All</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );
}

function StatChip({ label, value, color }: { label: string; value: number; color: 'slate' | 'emerald' | 'amber' | 'rose' }) {
  const colors = { slate: 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400', emerald: 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400', amber: 'bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400', rose: 'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400' };
  return (
    <div className={cn('rounded-lg px-2.5 py-1 text-center', colors[color])}>
      <p className="text-[10px] font-black uppercase tracking-widest opacity-70">{label}</p>
      <p className="text-sm font-black leading-none">{value}</p>
    </div>
  );
}

function MiniMetric({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className="rounded-xl bg-white dark:bg-slate-800 px-2.5 py-2">
      <p className="text-[8px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</p>
      <p className={cn('mt-1 truncate text-[11px] font-bold', highlight ? 'text-emerald-700 dark:text-emerald-400' : 'text-slate-900 dark:text-slate-100')}>{value}</p>
    </div>
  );
}

function StatePill({ state }: { state: string }) {
  return (
    <span className={cn(
      'flex-shrink-0 rounded-full px-2 py-1 text-[9px] font-black uppercase tracking-widest',
      state === 'approved'     ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400' :
      state === 'rejected'     ? 'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400' :
      state === 'needs_review' ? 'bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400' :
                                 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400',
    )}>
      {state.replace(/_/g, ' ')}
    </span>
  );
}

function ScoreRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-[10px] text-slate-500 dark:text-slate-400">{label}</span>
      <span className="text-[10px] font-bold text-slate-800 dark:text-slate-200">{value}</span>
    </div>
  );
}

function EmptyState({ title, text }: { title: string; text: string }) {
  return (
    <div className="flex h-full min-h-[300px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-6 text-center">
      <p className="text-sm font-black text-slate-800 dark:text-slate-200">{title}</p>
      <p className="mt-2 max-w-xs text-xs leading-5 text-slate-500 dark:text-slate-400">{text}</p>
    </div>
  );
}
