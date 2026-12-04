'use client';

import {
  Search,
  CheckCircle2,
  Play,
  Brain,
  Loader2,
  AlertCircle,
  ChevronRight,
  type LucideIcon,
} from 'lucide-react';
import { AgentVerdictBadge } from './AgentVerdictBadge';
import { cn } from '@/lib/utils';

interface DecisionHeroProps {
  scenarioLabel: string;
  verdict?: string | null;
  npv?: string;
  irr?: string;
  payback?: string;
  coordsValid: boolean;
  hasCandidates: boolean;
  hasApproval: boolean;
  isRunAligned: boolean;
  isDiscoveryLoading: boolean;
  isOptimizationLoading: boolean;
  isAuditLoading: boolean;
  isPipelineComplete: boolean;
  isAuditComplete: boolean;
  onDiscovery: () => void;
  onOptimize: () => void;
  onAudit: () => void;
  onApproveTop: () => void;
  notice?: string | null;
}

const STEPS = [
  { id: 1, label: 'Discovery', shortLabel: '1' },
  { id: 2, label: 'Approve', shortLabel: '2' },
  { id: 3, label: 'Pipeline', shortLabel: '3' },
  { id: 4, label: 'Tribunal', shortLabel: '4' },
] as const;

function currentStep(coordsValid: boolean, hasCandidates: boolean, hasApproval: boolean, isPipelineComplete: boolean, isAuditComplete: boolean): number {
  if (isAuditComplete) return 4;
  if (isPipelineComplete) return 3;
  if (hasApproval) return 2;
  if (hasCandidates) return 1;
  return 0;
}

export function DecisionHero({
  scenarioLabel, verdict, npv, irr, payback,
  coordsValid, hasCandidates, hasApproval, isRunAligned,
  isDiscoveryLoading, isOptimizationLoading, isAuditLoading,
  isPipelineComplete, isAuditComplete,
  onDiscovery, onOptimize, onAudit, onApproveTop,
  notice,
}: DecisionHeroProps) {
  const anyLoading = isDiscoveryLoading || isOptimizationLoading || isAuditLoading;
  const step = currentStep(coordsValid, hasCandidates, hasApproval, isPipelineComplete, isAuditComplete);

  return (
    <section className="relative overflow-hidden rounded-[32px] border border-slate-200 bg-white p-7 shadow-sm">
      {/* Subtle background gradient */}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-br from-slate-50 via-white to-indigo-50/30" />

      <div className="relative flex flex-col gap-6">
        {/* Header row */}
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div className="space-y-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="rounded-full bg-slate-900 px-3 py-1 text-[10px] font-black uppercase tracking-[0.2em] text-white">
                Decision Room
              </span>
              <AgentVerdictBadge verdict={verdict} />
            </div>
            <h1 className="text-2xl font-black tracking-tight text-slate-900 leading-tight">
              {scenarioLabel}
            </h1>
          </div>

          {/* KPI strip — only show when data exists */}
          {(npv || irr || payback) && (
            <div className="flex gap-6">
              {npv && <KpiItem label="NPV" value={npv} highlight />}
              {irr && <KpiItem label="IRR" value={irr} />}
              {payback && <KpiItem label="Payback" value={payback} />}
            </div>
          )}
        </div>

        {/* Step progress bar */}
        <StepProgress step={step} isAuditComplete={isAuditComplete} />

        {/* Action row */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <ActionButton
            stepNum={1}
            onClick={onDiscovery}
            disabled={!coordsValid || anyLoading}
            isLoading={isDiscoveryLoading}
            icon={Search}
            label={hasCandidates ? 'Re-discover' : 'AI Discovery'}
            active={coordsValid && !hasCandidates}
            done={hasCandidates}
            tooltip={!coordsValid ? 'Enter valid coordinates first' : undefined}
          />
          <ActionButton
            stepNum={2}
            onClick={onApproveTop}
            disabled={!hasCandidates || hasApproval || anyLoading}
            icon={CheckCircle2}
            label={hasApproval ? 'Approved ✓' : 'Approve Best'}
            variant="emerald"
            active={hasCandidates && !hasApproval}
            done={hasApproval}
            tooltip={!hasCandidates ? 'Run discovery first' : undefined}
          />
          <ActionButton
            stepNum={3}
            onClick={onOptimize}
            disabled={!hasApproval || !isRunAligned || anyLoading}
            isLoading={isOptimizationLoading}
            icon={Play}
            label="Run Pipeline"
            variant="black"
            active={hasApproval && isRunAligned && !isPipelineComplete}
            done={isPipelineComplete}
            tooltip={!hasApproval ? 'Approve a candidate first' : !isRunAligned ? 'Coordinates must match run' : undefined}
          />
          <ActionButton
            stepNum={4}
            onClick={onAudit}
            disabled={!isPipelineComplete || !isRunAligned || anyLoading}
            isLoading={isAuditLoading}
            icon={Brain}
            label={isAuditComplete ? 'Audit Done ✓' : 'AI Tribunal'}
            variant="black"
            active={isPipelineComplete && isRunAligned && !isAuditComplete}
            done={isAuditComplete}
            tooltip={!isPipelineComplete ? 'Complete pipeline first' : !isRunAligned ? 'Tribunal must match coordinates' : undefined}
          />
        </div>
      </div>

      {notice && (
        <div className="mt-5 relative flex items-center gap-3 rounded-xl bg-amber-50 px-4 py-3 text-sm font-medium text-amber-800 border border-amber-100">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {notice}
        </div>
      )}
    </section>
  );
}

// ─── Step Progress ─────────────────────────────────────────────────────────────

function StepProgress({ step, isAuditComplete }: { step: number; isAuditComplete: boolean }) {
  return (
    <div className="flex items-center gap-1">
      {STEPS.map((s, i) => {
        const isDone = s.id <= step;
        const isCurrent = s.id === step + 1 && !isAuditComplete;
        return (
          <div key={s.id} className="flex items-center gap-1 flex-1">
            <div className="flex flex-col items-center gap-1 flex-1">
              <div className={cn(
                'flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-black transition-all duration-300',
                isDone ? 'bg-slate-900 text-white' : isCurrent ? 'bg-indigo-50 border-2 border-indigo-400 text-indigo-600' : 'bg-slate-100 text-slate-400'
              )}>
                {isDone ? <CheckCircle2 className="h-3 w-3" /> : s.shortLabel}
              </div>
              <span className={cn(
                'text-[9px] font-bold uppercase tracking-widest whitespace-nowrap',
                isDone ? 'text-slate-700' : isCurrent ? 'text-indigo-600' : 'text-slate-300'
              )}>{s.label}</span>
            </div>
            {i < STEPS.length - 1 && (
              <ChevronRight className={cn('h-3 w-3 mb-3 shrink-0', isDone && step > s.id ? 'text-slate-500' : 'text-slate-200')} />
            )}
          </div>
        );
      })}
    </div>
  );
}

// ─── KPI item ──────────────────────────────────────────────────────────────────

function KpiItem({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className="text-right">
      <p className="text-[9px] font-black uppercase tracking-widest text-slate-400">{label}</p>
      <p className={cn('mt-0.5 text-xl font-black tracking-tight', highlight ? 'text-slate-900' : 'text-slate-700')}>{value}</p>
    </div>
  );
}

// ─── Action Button ─────────────────────────────────────────────────────────────

function ActionButton({
  onClick, disabled, isLoading, icon: Icon, label,
  variant = 'default', active = false, done = false, tooltip,
}: {
  stepNum?: number; onClick: () => void; disabled: boolean; isLoading?: boolean;
  icon: LucideIcon; label: string; variant?: 'default' | 'emerald' | 'black';
  active?: boolean; done?: boolean; tooltip?: string;
}) {
  const base = 'relative flex flex-col items-center justify-center gap-1.5 rounded-xl px-3 py-3.5 text-[10px] font-black uppercase tracking-widest transition-all duration-200 border w-full';

  const styles = done
    ? 'bg-slate-50 border-slate-200 text-slate-400'
    : active
      ? variant === 'emerald'
        ? 'bg-emerald-500 text-white border-emerald-600 shadow-sm hover:bg-emerald-600'
        : variant === 'black'
          ? 'bg-slate-900 text-white border-slate-900 shadow-sm hover:bg-slate-800'
          : 'bg-white text-slate-900 border-slate-900 shadow-sm hover:bg-slate-50'
      : 'bg-slate-50 text-slate-400 border-slate-200';

  return (
    <button onClick={onClick} disabled={disabled} title={tooltip} className={cn(base, styles, disabled && !done && 'opacity-50 cursor-not-allowed')}>
      {isLoading
        ? <Loader2 className="h-4 w-4 animate-spin" />
        : <Icon className="h-4 w-4" />
      }
      <span className="leading-tight text-center">{label}</span>
      {active && !done && (
        <span className="absolute -right-0.5 -top-0.5 flex h-2.5 w-2.5">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-current opacity-50" />
          <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-current opacity-70" />
        </span>
      )}
    </button>
  );
}
