'use client';

import { useState } from 'react';
import { COLORS_CSS } from '@/lib/colorConstants';
import type { DebateRound } from '@/types/dashboard';

interface DebateRoundSummaryProps {
  rounds: DebateRound[];
}

export function DebateRoundSummary({ rounds }: DebateRoundSummaryProps) {
  const [sectionExpanded, setSectionExpanded] = useState(false);
  const [expandedRounds, setExpandedRounds]   = useState<Set<number>>(new Set());

  const toggleRound = (idx: number) => {
    setExpandedRounds((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  return (
    <div>
      <button
        onClick={() => setSectionExpanded((v) => !v)}
        className="w-full flex items-center justify-between text-xs text-slate-400 hover:text-slate-600 transition-colors py-1"
      >
        <span>Debate transcript ({rounds.length} rounds)</span>
        <span>{sectionExpanded ? '▲' : '▼'}</span>
      </button>

      {sectionExpanded && (
        <div className="mt-2 space-y-1.5 max-h-64 overflow-y-auto">
          {rounds.map((r, i) => {
            const isExpanded = expandedRounds.has(i);
            return (
              <div key={i} className="bg-slate-50 rounded-lg border border-slate-100 overflow-hidden">
                {/* Round header — click to expand/collapse */}
                <button
                  onClick={() => toggleRound(i)}
                  className="w-full flex items-center justify-between gap-2 px-2.5 py-2 text-left hover:bg-slate-100 transition-colors"
                >
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-slate-500 uppercase">
                      Round {r.round} · {r.role === 'cfo' ? 'CFO' : 'Risk'}
                    </span>
                    <span className={`text-xs font-bold px-1.5 py-0.5 rounded border ${COLORS_CSS[r.recommendation] ?? ''}`}>
                      {r.recommendation}
                    </span>
                  </div>
                  <span className="text-slate-300 text-[10px] shrink-0">{isExpanded ? '▲' : '▼'}</span>
                </button>

                {/* Expanded argument — full text, no line clamp */}
                {isExpanded && (
                  <div className="px-2.5 pb-2.5 space-y-1.5">
                    <p className="text-xs text-slate-600 leading-relaxed">
                      {r.argumentSnippet}
                    </p>
                    {r.dataCitations.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {r.dataCitations.slice(0, 3).map((c, j) => (
                          <span key={j} className="text-xs bg-white border border-slate-200 text-slate-500 px-1.5 py-0.5 rounded">
                            {c}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
