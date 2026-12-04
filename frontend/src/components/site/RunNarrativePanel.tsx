'use client';

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { ArrowRight, FileText, Sparkles } from 'lucide-react';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';

export function RunNarrativePanel({ dashboard }: { dashboard: SiteDashboardResponse | null }) {
  const summary     = dashboard?.explainability?.executiveSummary;
  const headline    = dashboard?.explainability?.whyThisNetwork?.headline;
  const bullets     = dashboard?.explainability?.whyThisNetwork?.bullets ?? [];
  const nextActions = dashboard?.explainability?.nextBestActions ?? [];
  const memo        = dashboard?.tribunal.memo;

  if (!summary && !headline && !memo) {
    return (
      <div className="flex min-h-48 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-6 text-center">
        <FileText className="mb-3 h-8 w-8 text-slate-300 dark:text-slate-600" />
        <p className="text-sm font-black text-slate-800 dark:text-slate-200">Narrative pending</p>
        <p className="mt-2 max-w-xs text-xs leading-5 text-slate-500 dark:text-slate-400">
          Discovery, optimization, and tribunal outputs will generate this investment narrative.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Dark headline card */}
      {headline && (
        <div className="rounded-2xl bg-slate-950 p-6 text-white">
          <div className="mb-3 flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-cyan-400" />
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Why This Network</p>
          </div>
          <p className="text-lg font-black leading-7 text-white">{headline}</p>
        </div>
      )}

      {/* Executive summary + next actions */}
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
              <ul className="space-y-2">
                {nextActions.map((action, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <ArrowRight className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-indigo-500" />
                    <span className="text-xs leading-5 text-slate-600 dark:text-slate-400">{action}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Bullet points grid */}
      {bullets.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {bullets.map((bullet, i) => (
            <div key={i} className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-3 text-xs leading-5 text-slate-600 dark:text-slate-400">
              {bullet}
            </div>
          ))}
        </div>
      )}

      {/* Tribunal memo full text */}
      {memo && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5">
          <p className="mb-3 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Full Investment Memo</p>
          <div className="prose prose-sm prose-slate dark:prose-invert max-w-none prose-p:leading-7 prose-p:text-slate-600 dark:prose-p:text-slate-400">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{memo}</ReactMarkdown>
          </div>
        </div>
      )}
    </div>
  );
}
