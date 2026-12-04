'use client';

import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  MinusCircle,
  Sparkles,
  XCircle,
} from 'lucide-react';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { sanitizeMemo, parseAgentBlocks, extractMemoSection } from '@/lib/sanitizeMemo';
import { cn } from '@/lib/utils';

// ── Verdict config ────────────────────────────────────────────────────────────

type VerdictType = 'PROCEED' | 'HALT' | 'CONDITIONAL';

const VERDICT_CONFIG: Record<VerdictType, { bg: string; text: string; border: string; icon: React.ElementType }> = {
  PROCEED:     { bg: 'bg-emerald-500', text: 'text-emerald-700 dark:text-emerald-400', border: 'border-emerald-200 dark:border-emerald-800/40', icon: CheckCircle2 },
  HALT:        { bg: 'bg-rose-500',    text: 'text-rose-700 dark:text-rose-400',       border: 'border-rose-200 dark:border-rose-800/40',       icon: XCircle       },
  CONDITIONAL: { bg: 'bg-amber-500',   text: 'text-amber-700 dark:text-amber-400',     border: 'border-amber-200 dark:border-amber-800/40',     icon: MinusCircle   },
};

const FALLBACK_VERDICT = {
  bg: 'bg-slate-400', text: 'text-slate-600 dark:text-slate-400', border: 'border-slate-200 dark:border-slate-700', icon: MinusCircle,
};

// ── Agent status chip ─────────────────────────────────────────────────────────

const STATUS_CHIP: Record<string, string> = {
  ok:       'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800/30',
  warning:  'bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400 border border-amber-200 dark:border-amber-800/30',
  critical: 'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400 border border-rose-200 dark:border-rose-800/30',
  blocked:  'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400 border border-rose-200 dark:border-rose-800/30',
  error:    'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400 border border-rose-200 dark:border-rose-800/30',
};

function agentStatusChip(status: string): string {
  return STATUS_CHIP[status] ?? 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-700';
}

function agentDot(status: string): string {
  if (['ok'].includes(status))                     return 'bg-emerald-500';
  if (['warning'].includes(status))                return 'bg-amber-500';
  if (['critical', 'blocked', 'error'].includes(status)) return 'bg-rose-500';
  return 'bg-slate-400';
}

// ── Main component ────────────────────────────────────────────────────────────

export function InvestmentMemoPanel({ dashboard }: { dashboard: SiteDashboardResponse | null }) {
  const [fullOpen, setFullOpen] = useState(false);

  if (!dashboard) return null;

  const tribunal    = dashboard.tribunal;
  const explainability = dashboard.explainability;
  const rawMemo     = tribunal?.memo ?? '';
  const sanitized   = sanitizeMemo(rawMemo);
  const agentBlocks = parseAgentBlocks(rawMemo);

  const headline    = explainability?.whyThisNetwork?.headline;
  const bullets     = explainability?.whyThisNetwork?.bullets ?? [];
  const summary     = explainability?.executiveSummary ?? extractMemoSection(sanitized, 'Executive Summary');
  const nextActions = explainability?.nextBestActions ?? [];

  const recommendation = tribunal?.recommendation as VerdictType | string | null | undefined;
  const vcfg = (recommendation ? VERDICT_CONFIG[recommendation as VerdictType] : undefined) ?? FALLBACK_VERDICT;
  const VIcon = vcfg.icon;

  const hasContent = Boolean(headline || summary || bullets.length || rawMemo);
  if (!hasContent) return null;

  const siteLabel = dashboard.site?.label || `${dashboard.site?.lat?.toFixed(4)}, ${dashboard.site?.lon?.toFixed(4)}`;
  const generatedAt = dashboard.generatedAt
    ? new Date(dashboard.generatedAt).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
    : null;

  return (
    <div className="space-y-4">

      {/* ── Memo header ─────────────────────────────────────────────── */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Investment Memorandum</p>
            <p className="mt-1 text-lg font-black text-slate-900 dark:text-slate-100">{siteLabel}</p>
            {dashboard.site?.searchRadiusKm && (
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                {dashboard.site.lat?.toFixed(5)}°N, {dashboard.site.lon?.toFixed(5)}°E · {dashboard.site.searchRadiusKm} km radius
              </p>
            )}
          </div>
          <div className="text-right shrink-0">
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Run Reference</p>
            <p className="mt-1 font-mono text-xs font-bold text-slate-700 dark:text-slate-300">{dashboard.runRef}</p>
            {generatedAt && <p className="mt-0.5 text-[10px] text-slate-400 dark:text-slate-500">{generatedAt}</p>}
          </div>
        </div>

        {/* Verdict inline strip */}
        {recommendation && (
          <div className={cn('mt-4 flex items-center gap-3 rounded-xl border px-4 py-2.5', vcfg.border,
            recommendation === 'PROCEED'     ? 'bg-emerald-50 dark:bg-emerald-900/10' :
            recommendation === 'HALT'        ? 'bg-rose-50 dark:bg-rose-900/10' :
            recommendation === 'CONDITIONAL' ? 'bg-amber-50 dark:bg-amber-900/10' : 'bg-slate-50 dark:bg-slate-800',
          )}>
            <div className={cn('flex h-7 w-7 shrink-0 items-center justify-center rounded-lg', vcfg.bg)}>
              <VIcon className="h-4 w-4 text-white" />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={cn('text-sm font-black uppercase tracking-wider', vcfg.text)}>{recommendation}</span>
              {tribunal?.consensusReached != null && (
                <span className={cn('rounded-full px-2 py-0.5 text-[9px] font-black uppercase',
                  tribunal.consensusReached
                    ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400',
                )}>
                  {tribunal.consensusReached ? 'Consensus reached' : 'No consensus'}
                </span>
              )}
              {tribunal?.roundsCompleted != null && (
                <span className="text-[10px] text-slate-400 dark:text-slate-500">
                  {tribunal.roundsCompleted} debate round{tribunal.roundsCompleted !== 1 ? 's' : ''}
                </span>
              )}
            </div>
          </div>
        )}
      </div>

      {/* ── Agent status grid ────────────────────────────────────────── */}
      {agentBlocks.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {agentBlocks.map((agent) => (
            <div key={agent.name} className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 min-w-0">
                  <span className={cn('h-2 w-2 shrink-0 rounded-full', agentDot(agent.status))} />
                  <p className="truncate text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-400">{agent.name}</p>
                </div>
                <span className={cn('shrink-0 rounded-full px-2 py-0.5 text-[9px] font-black uppercase', agentStatusChip(agent.status))}>
                  {agent.status}
                </span>
              </div>
              {agent.summary && (
                <p className="line-clamp-3 text-[11px] leading-5 text-slate-600 dark:text-slate-400">{agent.summary}</p>
              )}
            </div>
          ))}
        </div>
      )}

      {/* ── Why this network (dark headline) ─────────────────────────── */}
      {headline && (
        <div className="rounded-2xl bg-slate-950 p-6 text-white">
          <div className="mb-3 flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-cyan-400" />
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Why This Network</p>
          </div>
          <p className="text-lg font-black leading-7 text-white">{headline}</p>
        </div>
      )}

      {/* ── Summary + next actions ───────────────────────────────────── */}
      {(summary || nextActions.length > 0) && (
        <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
          {summary && (
            <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5">
              <p className="mb-3 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Executive Summary</p>
              <div className="prose prose-sm prose-slate dark:prose-invert max-w-none prose-p:leading-7 prose-p:text-slate-600 dark:prose-p:text-slate-400">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{summary}</ReactMarkdown>
              </div>
            </div>
          )}
          {nextActions.length > 0 && (
            <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5">
              <p className="mb-3 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Next Actions</p>
              <ol className="space-y-2.5">
                {nextActions.map((action, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-indigo-100 dark:bg-indigo-900/30 text-[9px] font-black text-indigo-600 dark:text-indigo-400">
                      {i + 1}
                    </span>
                    <span className="text-xs leading-5 text-slate-600 dark:text-slate-400">{action}</span>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
      )}

      {/* ── Key insight bullets ──────────────────────────────────────── */}
      {bullets.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {bullets.map((bullet, i) => (
            <div key={i} className="flex items-start gap-2 rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-3">
              <ArrowRight className="mt-0.5 h-3 w-3 shrink-0 text-indigo-400" />
              <p className="text-xs leading-5 text-slate-600 dark:text-slate-400">{bullet}</p>
            </div>
          ))}
        </div>
      )}

      {/* ── Full analysis toggle ─────────────────────────────────────── */}
      {sanitized && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden">
          <button
            onClick={() => setFullOpen((o) => !o)}
            className="flex w-full items-center justify-between px-5 py-4 text-left hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
          >
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Full Analysis</p>
              <p className="mt-0.5 text-xs font-semibold text-slate-600 dark:text-slate-400">
                {fullOpen ? 'Collapse detailed memo' : 'View detailed memo from all agents'}
              </p>
            </div>
            {fullOpen
              ? <ChevronUp className="h-4 w-4 text-slate-400" />
              : <ChevronDown className="h-4 w-4 text-slate-400" />
            }
          </button>

          {fullOpen && (
            <div className="border-t border-slate-100 dark:border-slate-700 px-5 py-5">
              <div className="prose prose-sm prose-slate dark:prose-invert max-w-none
                prose-headings:font-black prose-headings:tracking-tight
                prose-h2:text-sm prose-h2:uppercase prose-h2:tracking-widest prose-h2:text-slate-400 prose-h2:mt-6 prose-h2:mb-2
                prose-h3:text-xs prose-h3:font-bold prose-h3:text-slate-600
                prose-p:leading-7 prose-p:text-slate-600 dark:prose-p:text-slate-400
                prose-li:text-slate-600 dark:prose-li:text-slate-400
                prose-strong:text-slate-800 dark:prose-strong:text-slate-200
                prose-table:text-xs prose-th:text-slate-700 prose-td:text-slate-600
                dark:prose-th:text-slate-300 dark:prose-td:text-slate-400">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{sanitized}</ReactMarkdown>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
