'use client';

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { FileText, Sparkles, Quote } from 'lucide-react';
import { cn } from '@/lib/utils';

interface NarrativeStackProps {
  memo?: string;
  summary?: string;
  verdictReasoning?: string;
  className?: string;
}

export function NarrativeStack({ memo, summary, verdictReasoning, className }: NarrativeStackProps) {
  return (
    <div className={cn("flex flex-col h-full rounded-[32px] border border-slate-200 bg-white overflow-hidden shadow-sm", className)}>
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/50 p-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-white">
            <FileText className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-black uppercase tracking-widest text-slate-900">Executive Narrative</h2>
            <p className="text-[10px] font-bold text-slate-400">Full Investment Memo</p>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-auto p-8 prose prose-slate max-w-none prose-headings:font-black prose-headings:tracking-tight prose-p:text-slate-600 prose-p:leading-8">
        {/* Executive Summary Highlight */}
        {summary && (
          <div className="mb-8 rounded-3xl border border-slate-900 bg-slate-950 p-6 text-white">
             <div className="flex items-center gap-2 mb-3">
               <Sparkles className="h-4 w-4 text-cyan-400" />
               <span className="text-[10px] font-black uppercase tracking-widest">Oracle Summary</span>
             </div>
             <p className="text-sm leading-relaxed font-medium">
               {summary}
             </p>
          </div>
        )}

        {/* Verdict Reasoning */}
        {verdictReasoning && (
          <div className="mb-8 flex gap-4 rounded-3xl border border-amber-200 bg-amber-50/50 p-6 italic text-amber-900">
             <Quote className="h-8 w-8 text-amber-200 shrink-0" />
             <p className="text-sm leading-relaxed font-semibold">
                {verdictReasoning}
             </p>
          </div>
        )}

        {/* Main Memo Content */}
        {memo ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {memo}
          </ReactMarkdown>
        ) : (
          <div className="flex flex-col items-center justify-center py-20 text-slate-300 italic">
             <FileText className="h-10 w-10 mb-4 opacity-10" />
             <p>Awaiting full narrative generation...</p>
          </div>
        )}
      </div>
    </div>
  );
}
