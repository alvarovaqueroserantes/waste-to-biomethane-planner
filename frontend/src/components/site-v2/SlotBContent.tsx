'use client';

/**
 * INFINRG · Phase 5 — Slot B contents
 *
 * Stepper + Readiness + context-aware CTAs (Review N candidates / Open
 * tribunal / Read memo). The CTAs surface as the workflow progresses so
 * the operator always knows the next step.
 */
import { useMemo } from 'react';
import {
  Eye,
  Sparkles,
  Gavel,
  FileText,
  PlayCircle,
} from 'lucide-react';
import { Stepper, type StepperStep, type StepStatus } from '@/components/ui-v2/Stepper';
import { Chip } from '@/components/ui-v2/Chip';
import { Button } from '@/components/ui-v2/Button';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import type { RunTrace, RunSummary } from '@/lib/api/runs';
import { useSiteV2Store } from '@/lib/site/selectionStore';
import { useRunFullPipeline, useRunTribunal } from '@/lib/runs/usePipelineActions';

export interface SlotBContentProps {
  runRef: string | null;
  dashboard?: SiteDashboardResponse;
  trace?: RunTrace;
  runs?: RunSummary[];
  onOpenDiscovery?: () => void;
  onStartRun?: () => void;
}

function deriveSteps(
  runRef: string | null,
  dashboard?: SiteDashboardResponse,
  trace?: RunTrace,
): StepperStep[] {
  const stages = trace?.stages ?? [];
  const stageStatus = (id: string): StepStatus => {
    const stage = stages.find((s) => s.stageId === id || s.label?.toLowerCase().includes(id));
    if (!stage) return 'idle';
    const s = stage.status?.toLowerCase();
    if (s === 'running' || s === 'in_progress') return 'running';
    if (s === 'done' || s === 'completed' || s === 'ok' || s === 'success') return 'done';
    if (s === 'error' || s === 'failed') return 'error';
    if (s === 'blocked') return 'blocked';
    return 'idle';
  };

  const sourceStatus: StepStatus = runRef
    ? (dashboard?.discovery?.candidates?.length ? 'done' : (stageStatus('source') === 'idle' ? 'running' : stageStatus('source')))
    : 'ready';

  const candidates = dashboard?.discovery?.candidates ?? [];
  const approved = candidates.filter((c) => c.approval_state === 'approved').length;
  const pending = candidates.filter((c) => !c.approval_state || c.approval_state === 'pending_review').length;

  const verifyStatus: StepStatus = runRef
    ? approved > 0 && pending === 0
      ? 'done'
      : stageStatus('verify')
    : 'idle';

  const debateStatus: StepStatus = runRef
    ? dashboard?.tribunal?.recommendation
      ? 'done'
      : stageStatus('debate')
    : 'idle';

  const signStatus: StepStatus = runRef
    ? dashboard?.tribunal?.memo
      ? 'done'
      : stageStatus('sign')
    : 'idle';

  return [
    { id: 'source', title: 'Source',
      description: candidates.length ? `${candidates.length} candidates emitted` : 'Maps URL or scenario',
      status: sourceStatus },
    { id: 'verify', title: 'Verify',
      description: candidates.length
        ? `${approved} approved · ${pending} pending`
        : 'Sentinel-2 · OSRM · OSM',
      status: verifyStatus },
    { id: 'debate', title: 'Debate',
      description: dashboard?.tribunal?.recommendation
        ? `Verdict: ${dashboard.tribunal.recommendation}`
        : 'Specialists + tribunal',
      status: debateStatus },
    { id: 'sign',   title: 'Sign',
      description: dashboard?.tribunal?.memo ? 'Memo signed' : 'Memo + allocation',
      status: signStatus },
  ];
}

function readinessChips(
  runRef: string | null,
  dashboard?: SiteDashboardResponse,
): Array<{ label: string; variant: 'proceed' | 'conditional' | 'halt' | 'neutral' }> {
  const providers = dashboard?.providers ?? [];
  const providersOk = providers.length > 0 && providers.every((p) => p.status === 'ok' || p.status === 'ready');
  return [
    { label: 'Coords',     variant: dashboard?.site ? 'proceed' : 'neutral' },
    { label: 'Alignment',  variant: runRef ? 'proceed' : 'neutral' },
    { label: 'Discovery',  variant: (dashboard?.discovery?.candidates?.length ?? 0) > 0 ? 'proceed' : 'neutral' },
    { label: 'Provider',   variant: providersOk ? 'proceed' : runRef ? 'conditional' : 'neutral' },
  ];
}

export function SlotBContent({
  runRef,
  dashboard,
  trace,
  runs,
  onOpenDiscovery,
  onStartRun,
}: SlotBContentProps) {
  const { openModal } = useSiteV2Store();
  const fullPipeline = useRunFullPipeline();
  const runTribunal = useRunTribunal();

  const steps = useMemo(() => deriveSteps(runRef, dashboard, trace), [runRef, dashboard, trace]);
  const chips = useMemo(() => readinessChips(runRef, dashboard), [runRef, dashboard]);

  const activeStepId =
    steps.find((s) => s.status === 'running')?.id ??
    [...steps].reverse().find((s) => s.status === 'done')?.id ??
    steps[0].id;

  const candidates = dashboard?.discovery?.candidates ?? [];
  const approved = candidates.filter((c) => c.approval_state === 'approved').length;
  const pending = candidates.filter((c) => !c.approval_state || c.approval_state === 'pending_review').length;
  const hasBusinessCase = !!dashboard?.businessCase?.summary;
  const hasVerdict = !!dashboard?.tribunal?.recommendation;
  const hasMemo = !!dashboard?.tribunal?.memo;
  const live = trace?.state === 'running' || trace?.state === 'in_progress';

  const onRunPipeline = () => {
    if (!runRef || !dashboard) return;
    fullPipeline.mutate({
      sourceRunRef: runRef,
      scenarioId: dashboard.scenarioId ?? null,
      searchRadiusKm: dashboard.site.searchRadiusKm,
      site: {
        label: dashboard.site.label,
        lat: dashboard.site.lat,
        lon: dashboard.site.lon,
        source_type: dashboard.site.sourceType,
        source_value: dashboard.site.sourceValue,
      },
    });
  };

  const onRunTribunal = () => {
    if (!runRef) return;
    runTribunal.mutate({ runRef });
  };

  const stepNumber =
    !runRef ? 0 :
    candidates.length > 0 && pending > 0 ? 2 :
    candidates.length > 0 && approved > 0 && !hasBusinessCase ? 3 :
    hasBusinessCase && !hasVerdict ? 4 :
    hasMemo ? 5 : 1;

  return (
    <div className="flex flex-col gap-6 p-4 font-humanist">
      <div>
        <EditorialKicker>The workflow</EditorialKicker>
        <p className="mt-2 font-serif text-[19px] font-medium leading-tight tracking-tight text-text-primary">
          {stepNumber === 0 ? 'Anchor a corridor to begin.' :
           stepNumber === 1 ? 'Sourcing candidates.' :
           stepNumber === 2 ? 'Review the candidates.' :
           stepNumber === 3 ? 'Run the pipeline.' :
           stepNumber === 4 ? 'Hand it to the Tribunal.' :
           'Sign the memo.'}
        </p>
        <div className="mt-4">
          <Stepper steps={steps} activeStepId={activeStepId} />
        </div>
      </div>

      <div>
        <EditorialKicker>Readiness</EditorialKicker>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {chips.map((c) => (
            <Chip key={c.label} variant={c.variant} size="sm">
              {c.label}
            </Chip>
          ))}
        </div>
      </div>

      {/* Context-aware CTA — the single clearest next step */}
      {!runRef ? (
        <EditorialCTA
          kicker="Step 1"
          title="Anchor a corridor."
          body="Drop a Google Maps URL or pick a scenario to start. The platform sources, verifies, debates, signs."
          tone="brand"
        >
          <Button size="sm" variant="primary" onClick={onStartRun}>
            Start a run
          </Button>
        </EditorialCTA>
      ) : candidates.length > 0 && pending > 0 ? (
        <EditorialCTA
          kicker="Step 2"
          title={`Review ${pending} candidate${pending === 1 ? '' : 's'}.`}
          body="Approve the sites the platform should consider. Reject the rest. The pipeline runs on your approvals."
          tone="warn"
        >
          <Button size="sm" variant="primary" onClick={onOpenDiscovery} iconLeft={<Eye size={14} />}>
            Open review
          </Button>
        </EditorialCTA>
      ) : candidates.length > 0 && approved > 0 && !hasBusinessCase ? (
        <EditorialCTA
          kicker="Step 3"
          title="Run the pipeline."
          body={`${approved} approved candidate${approved === 1 ? '' : 's'}. Optimise routes, build the business case, stress-test the numbers.`}
          tone="brand"
        >
          <Button
            size="sm"
            variant="primary"
            onClick={onRunPipeline}
            loading={fullPipeline.isPending || live}
            iconLeft={<PlayCircle size={14} />}
          >
            {live ? 'Pipeline running…' : 'Run pipeline'}
          </Button>
        </EditorialCTA>
      ) : hasBusinessCase && !hasVerdict ? (
        <EditorialCTA
          kicker="Step 4"
          title="Open the Tribunal."
          body="Four specialists argue the case from four perspectives. The Tribunal signs the verdict."
          tone="brand"
        >
          <Button
            size="sm"
            variant="primary"
            onClick={onRunTribunal}
            loading={runTribunal.isPending}
            iconLeft={<Gavel size={14} />}
          >
            Run tribunal
          </Button>
          <Button size="sm" variant="tonal" onClick={() => openModal('exec')}>
            Executive view
          </Button>
        </EditorialCTA>
      ) : hasMemo ? (
        <EditorialCTA
          kicker="Step 5"
          title="Sign the memo."
          body="Verdict signed. The investment memo is ready for the partnership."
          tone="brand"
        >
          <Button size="sm" variant="primary" onClick={() => openModal('memo')} iconLeft={<FileText size={14} />}>
            Open Memo
          </Button>
          <Button size="sm" variant="tonal" onClick={() => openModal('exec')}>
            Executive view
          </Button>
        </EditorialCTA>
      ) : null}

      {/* Discovery quick-look */}
      {candidates.length > 0 ? (
        <div>
          <div className="flex items-center justify-between">
            <EditorialKicker>Candidates</EditorialKicker>
            <button
              type="button"
              onClick={onOpenDiscovery}
              className="text-caption-sm text-brand-green-700 underline-offset-2 hover:underline"
            >
              View all
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Chip variant="neutral" size="sm">{candidates.length} total</Chip>
            <Chip variant="proceed" size="sm">{approved} approved</Chip>
            {pending > 0 ? <Chip variant="conditional" size="sm">{pending} pending</Chip> : null}
          </div>
        </div>
      ) : null}

      {/* Recent runs */}
      {runs && runs.length > 0 ? (
        <div>
          <EditorialKicker>Recent runs</EditorialKicker>
          <ul className="mt-2 flex flex-col gap-0.5">
            {runs.slice(0, 4).map((r) => (
              <li key={r.runRef}>
                <a
                  href={`/site?runRef=${encodeURIComponent(r.runRef)}`}
                  className={
                    'flex items-center justify-between gap-2 rounded-sm px-2 py-1 font-mono text-mono-sm text-text-secondary transition-colors duration-micro hover:bg-stone-100 ' +
                    (r.runRef === runRef ? 'bg-brand-green-50 text-brand-green-700' : '')
                  }
                >
                  <span className="truncate">{r.runRef}</span>
                  <span className="text-caption-xs text-text-muted">
                    {(r.status ?? '').toUpperCase()}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {/* Open-via-modals shortcuts */}
      <div className="mt-1 flex flex-wrap gap-1.5">
        <Button size="xs" variant="ghost" iconLeft={<Sparkles size={12} />} onClick={() => openModal('exec')} disabled={!dashboard}>
          Executive
        </Button>
        <Button size="xs" variant="ghost" iconLeft={<Gavel size={12} />} onClick={() => openModal('tribunal')} disabled={!hasVerdict}>
          Tribunal
        </Button>
        <Button size="xs" variant="ghost" iconLeft={<FileText size={12} />} onClick={() => openModal('memo')} disabled={!hasMemo}>
          Memo
        </Button>
      </div>
    </div>
  );
}

/* ─────────────────────────────────────────────────────────────────
   Editorial helpers — match the landing-page typography rhythm
   ───────────────────────────────────────────────────────────────── */
function EditorialKicker({ children }: { children: React.ReactNode }) {
  return (
    <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
      {children}
    </p>
  );
}

function EditorialCTA({
  kicker,
  title,
  body,
  tone = 'brand',
  children,
}: {
  kicker: string;
  title: string;
  body: string;
  tone?: 'brand' | 'warn';
  children: React.ReactNode;
}) {
  const styles =
    tone === 'warn'
      ? 'border-signal-conditional/40 bg-signal-conditional-soft/40'
      : 'border-brand-green-300 bg-brand-green-50';
  return (
    <div
      className={
        'rounded-xl border p-4 shadow-[0_2px_12px_rgba(56,142,60,0.06)] ' +
        styles
      }
    >
      <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
        {kicker}
      </p>
      <p className="mt-2 font-serif text-[20px] font-medium leading-tight tracking-tight text-text-primary">
        {title}
      </p>
      <p className="mt-2 font-humanist text-[13.5px] leading-relaxed text-text-secondary">
        {body}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">{children}</div>
    </div>
  );
}
