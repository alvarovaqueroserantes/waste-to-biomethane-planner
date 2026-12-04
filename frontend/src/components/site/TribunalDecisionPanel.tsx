'use client';

import { Brain, CheckCircle2, MinusCircle, Shield, XCircle } from 'lucide-react';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { cn } from '@/lib/utils';
import dynamic from 'next/dynamic';
import { FieldOperationsChecklist } from './FieldOperationsChecklist';
import type { FieldOperationsTask, MarketGraph } from '@/types/dashboard';

// D-048: lazy-load the ReactFlow-based market graph so its ~280KB chunk stays
// out of the initial bundle — loaded only when this panel renders the graph.
const CompetitorKnowledgeGraph = dynamic(
  () => import('./CompetitorKnowledgeGraph').then((m) => m.CompetitorKnowledgeGraph),
  { ssr: false, loading: () => <div className="p-4 text-xs text-slate-400">Loading market graph…</div> },
);

type VerdictType = 'PROCEED' | 'HALT' | 'CONDITIONAL';

const VERDICT_CONFIG: Record<VerdictType, {
  bg: string; border: string; bannerBg: string; bannerBorder: string;
  icon: React.ElementType; label: string; description: string;
}> = {
  PROCEED: {
    bg: 'bg-emerald-500', border: 'border-emerald-400',
    bannerBg: 'bg-emerald-50 dark:bg-emerald-900/20',
    bannerBorder: 'border-emerald-200 dark:border-emerald-800/30',
    icon: CheckCircle2, label: 'PROCEED', description: 'Investment recommended by the AI tribunal',
  },
  HALT: {
    bg: 'bg-rose-500', border: 'border-rose-400',
    bannerBg: 'bg-rose-50 dark:bg-rose-900/20',
    bannerBorder: 'border-rose-200 dark:border-rose-800/30',
    icon: XCircle, label: 'HALT', description: 'Investment not recommended at this time',
  },
  CONDITIONAL: {
    bg: 'bg-amber-500', border: 'border-amber-400',
    bannerBg: 'bg-amber-50 dark:bg-amber-900/20',
    bannerBorder: 'border-amber-200 dark:border-amber-800/30',
    icon: MinusCircle, label: 'CONDITIONAL', description: 'Investment approved with conditions',
  },
};

const FALLBACK_CONFIG = {
  bg: 'bg-slate-500', border: 'border-slate-400',
  bannerBg: 'bg-slate-50 dark:bg-slate-800',
  bannerBorder: 'border-slate-200 dark:border-slate-700',
  icon: MinusCircle, label: 'PENDING', description: 'Awaiting tribunal execution',
};

export function TribunalDecisionPanel({ dashboard }: { dashboard: SiteDashboardResponse | null }) {
  const tribunal = dashboard?.tribunal;
  if (!tribunal) return null;

  const recommendation = tribunal.recommendation as VerdictType | string | null | undefined;
  const cfg = (recommendation ? VERDICT_CONFIG[recommendation as VerdictType] : undefined) ?? FALLBACK_CONFIG;
  const VerdictIcon = cfg.icon;

  const consensusReached = tribunal.consensusReached;
  const memo = tribunal.memo;
  const policies = (tribunal.policyDecisions ?? []) as Record<string, unknown>[];

  const raw = tribunal as Record<string, unknown>;
  const debateTranscript = raw.debateTranscript as Array<{
    round: number; role: 'cfo' | 'risk'; argument: string; recommendation: string;
  }> | null | undefined;
  const cfoPosition      = raw.cfoFinalPosition  as string | undefined;
  const riskPosition     = raw.riskFinalPosition as string | undefined;
  const roundsCompleted  = raw.roundsCompleted   as number | undefined;
  const fieldOpsTasks    = (raw.fieldOperationsTasks ?? []) as FieldOperationsTask[];
  const marketGraph      = raw.marketGraph as MarketGraph | null | undefined;

  const hasDebate = Boolean(debateTranscript?.length || cfoPosition || riskPosition);

  return (
    <div className="space-y-4">
      {/* ── Verdict banner ─────────────────────────────────────────── */}
      <div className={cn('rounded-2xl border p-5', cfg.bannerBg, cfg.bannerBorder)}>
        <div className="flex items-center gap-4">
          <div className={cn('flex h-16 w-16 flex-shrink-0 items-center justify-center rounded-2xl shadow-lg', cfg.bg)}>
            <VerdictIcon className="h-8 w-8 text-white" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className={cn('rounded-full px-3 py-1 text-sm font-black uppercase tracking-widest text-white', cfg.bg)}>
                {cfg.label}
              </span>
              {consensusReached != null && (
                <span className={cn(
                  'rounded-full px-2 py-0.5 text-[10px] font-bold',
                  consensusReached
                    ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400',
                )}>
                  {consensusReached ? 'Consensus reached' : 'No consensus'}
                </span>
              )}
              {roundsCompleted != null && (
                <span className="text-[10px] text-slate-400 dark:text-slate-500">
                  {roundsCompleted} round{roundsCompleted !== 1 ? 's' : ''}
                </span>
              )}
            </div>
            <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">{cfg.description}</p>
          </div>
        </div>

        {memo && (
          <div className="mt-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4">
            <p className="mb-2 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Investment Memo Excerpt</p>
            <p className="line-clamp-3 text-xs leading-5 text-slate-600 dark:text-slate-400">{memo}</p>
          </div>
        )}
      </div>

      {/* ── Field Operations Checklist ─────────────────────────────── */}
      {fieldOpsTasks.length > 0 && (
        <FieldOperationsChecklist tasks={fieldOpsTasks} runRef={dashboard?.runRef} />
      )}

      {/* ── Competitor Knowledge Graph ─────────────────────────────── */}
      {marketGraph && (
        <CompetitorKnowledgeGraph graph={marketGraph} />
      )}

      {/* ── Debate + Policies grid ──────────────────────────────────── */}
      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">

        {/* Agent Debate */}
        <div className="overflow-hidden rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900">
          <div className="border-b border-slate-100 dark:border-slate-700 px-4 py-3">
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Agent Debate</p>
            <p className="mt-0.5 text-xs font-semibold text-slate-700 dark:text-slate-300">CFO Agent vs. Risk Agent</p>
          </div>

          <div className="max-h-72 divide-y divide-slate-100 dark:divide-slate-700/50 overflow-y-auto">
            {hasDebate ? (
              debateTranscript && debateTranscript.length > 0 ? (
                debateTranscript.map((entry, i) => (
                  <div key={i} className={cn(
                    'px-4 py-3',
                    entry.role === 'cfo'
                      ? 'bg-emerald-50/60 dark:bg-emerald-900/10'
                      : 'bg-rose-50/60 dark:bg-rose-900/10',
                  )}>
                    <div className="mb-1.5 flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        {entry.role === 'cfo'
                          ? <Brain className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                          : <Shield className="h-3.5 w-3.5 text-rose-600 dark:text-rose-400" />}
                        <span className={cn(
                          'text-[10px] font-black uppercase tracking-widest',
                          entry.role === 'cfo' ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-700 dark:text-rose-400',
                        )}>
                          {entry.role === 'cfo' ? 'CFO Agent' : 'Risk Agent'} · Round {entry.round}
                        </span>
                      </div>
                      <VerdictChip verdict={entry.recommendation} />
                    </div>
                    <p className="text-[11px] leading-5 text-slate-600 dark:text-slate-400">{entry.argument}</p>
                  </div>
                ))
              ) : (
                <div className="divide-y divide-slate-100 dark:divide-slate-700/50">
                  {cfoPosition && (
                    <div className="bg-emerald-50/60 dark:bg-emerald-900/10 px-4 py-3">
                      <div className="mb-1.5 flex items-center gap-1.5">
                        <Brain className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                        <span className="text-[10px] font-black uppercase tracking-widest text-emerald-700 dark:text-emerald-400">CFO Final Position</span>
                      </div>
                      <p className="text-[11px] leading-5 text-slate-600 dark:text-slate-400">{cfoPosition}</p>
                    </div>
                  )}
                  {riskPosition && (
                    <div className="bg-rose-50/60 dark:bg-rose-900/10 px-4 py-3">
                      <div className="mb-1.5 flex items-center gap-1.5">
                        <Shield className="h-3.5 w-3.5 text-rose-600 dark:text-rose-400" />
                        <span className="text-[10px] font-black uppercase tracking-widest text-rose-700 dark:text-rose-400">Risk Agent Final Position</span>
                      </div>
                      <p className="text-[11px] leading-5 text-slate-600 dark:text-slate-400">{riskPosition}</p>
                    </div>
                  )}
                </div>
              )
            ) : (
              <div className="px-4 py-10 text-center text-xs text-slate-400 dark:text-slate-500">
                Debate transcript will appear after the tribunal runs.
              </div>
            )}
          </div>
        </div>

        {/* Policy Decisions */}
        <div className="overflow-hidden rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900">
          <div className="border-b border-slate-100 dark:border-slate-700 px-4 py-3">
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Policy Decisions</p>
            <p className="mt-0.5 text-xs font-semibold text-slate-700 dark:text-slate-300">{policies.length} rule{policies.length !== 1 ? 's' : ''} evaluated</p>
          </div>
          <div className="max-h-72 overflow-y-auto">
            {policies.length > 0 ? (
              <div className="divide-y divide-slate-100 dark:divide-slate-700/50">
                {policies.map((policy, i) => {
                  const status = String(policy.status ?? policy.decision ?? 'recorded');
                  return (
                    <div key={i} className="flex items-center justify-between gap-3 px-4 py-2.5">
                      <p className="min-w-0 truncate text-[11px] font-semibold text-slate-700 dark:text-slate-300">
                        {String(policy.ruleId ?? policy.rule ?? `Policy ${i + 1}`)}
                      </p>
                      <span className={cn(
                        'flex-shrink-0 rounded-full px-2 py-0.5 text-[9px] font-black uppercase',
                        status === 'pass' || status === 'ok'         ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400' :
                        status === 'fail' || status === 'block'      ? 'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400' :
                                                                       'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400',
                      )}>
                        {status}
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="px-4 py-10 text-center text-xs text-slate-400 dark:text-slate-500">
                No policy decisions recorded for this run.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function VerdictChip({ verdict }: { verdict: string }) {
  const colors: Record<string, string> = {
    PROCEED:     'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400',
    CONDITIONAL: 'bg-amber-50  dark:bg-amber-900/20  text-amber-700  dark:text-amber-400',
    HALT:        'bg-rose-50   dark:bg-rose-900/20   text-rose-700   dark:text-rose-400',
  };
  return (
    <span className={cn(
      'rounded-full px-2 py-0.5 text-[9px] font-black uppercase tracking-widest',
      colors[verdict] ?? 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400',
    )}>
      {verdict}
    </span>
  );
}
