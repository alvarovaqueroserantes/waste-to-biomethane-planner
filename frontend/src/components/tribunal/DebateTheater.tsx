'use client';

import { useState } from 'react';
import { TrendingUp, ShieldAlert, ChevronDown, ChevronUp } from 'lucide-react';
import type { DebateRound, VerdictType } from '@/types/dashboard';

const VERDICT_PILL: Record<VerdictType, string> = {
  PROCEED:     'bg-emerald-100 text-emerald-700 border border-emerald-200',
  CONDITIONAL: 'bg-amber-100 text-amber-700 border border-amber-200',
  HALT:        'bg-red-100 text-red-700 border border-red-200',
};

function RoundCard({ item, side }: { item: DebateRound; side: 'cfo' | 'risk' }) {
  const [expanded, setExpanded] = useState(false);
  const text = item.argumentSnippet ?? '';
  const truncated = text.length > 380;

  return (
    <div className={`bg-white rounded-xl border shadow-sm p-4 ${
      side === 'cfo' ? 'border-indigo-100' : 'border-rose-100'
    }`}>
      <div className="flex items-center justify-between mb-2 gap-2">
        <div className="flex items-center gap-1.5">
          {side === 'cfo'
            ? <TrendingUp className="w-3.5 h-3.5 text-indigo-600" />
            : <ShieldAlert className="w-3.5 h-3.5 text-rose-600" />
          }
          <span className={`text-[10px] font-black uppercase tracking-widest ${
            side === 'cfo' ? 'text-indigo-600' : 'text-rose-600'
          }`}>
            {side === 'cfo' ? 'CFO Agent' : 'Risk Agent'}
          </span>
        </div>
        <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
          VERDICT_PILL[item.recommendation as VerdictType] ?? VERDICT_PILL.CONDITIONAL
        }`}>
          {item.recommendation}
        </span>
      </div>
      <p className="text-xs text-slate-600 leading-relaxed">
        {expanded || !truncated ? text : text.slice(0, 380) + '…'}
      </p>
      {truncated && (
        <button
          onClick={() => setExpanded(v => !v)}
          className="mt-2 flex items-center gap-1 text-[10px] font-semibold text-indigo-500 hover:text-indigo-700 transition-colors"
        >
          {expanded
            ? <><ChevronUp className="w-3 h-3" /> Show less</>
            : <><ChevronDown className="w-3 h-3" /> Read full argument</>
          }
        </button>
      )}
      {item.dataCitations && item.dataCitations.length > 0 && (
        <div className="mt-2.5 flex flex-wrap gap-1">
          {item.dataCitations.slice(0, 3).map((c, i) => (
            <span key={i} className="text-[9px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded font-mono">
              {c}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

interface Props { transcript: DebateRound[] }

export function DebateTheater({ transcript }: Props) {
  if (!transcript || transcript.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center">
        <p className="text-slate-400 text-sm">No debate transcript yet. Run the tribunal to generate the CFO vs Risk debate.</p>
      </div>
    );
  }

  const rounds = new Map<number, { cfo?: DebateRound; risk?: DebateRound }>();
  for (const item of transcript) {
    const r = rounds.get(item.round) ?? {};
    if (item.role === 'cfo') r.cfo = item;
    else if (item.role === 'risk') r.risk = item;
    rounds.set(item.round, r);
  }

  return (
    <div className="space-y-6">
      {/* Column headers */}
      <div className="grid grid-cols-[1fr_48px_1fr] gap-4 items-center">
        <div className="bg-indigo-50 border border-indigo-200 rounded-xl px-4 py-2.5 text-center">
          <div className="flex items-center justify-center gap-1.5 mb-0.5">
            <TrendingUp className="w-3.5 h-3.5 text-indigo-600" />
            <p className="text-xs font-black text-indigo-700 uppercase tracking-wider">CFO Agent</p>
          </div>
          <p className="text-[10px] text-indigo-500">Growth case · CAPEX validation</p>
        </div>
        <div />
        <div className="bg-rose-50 border border-rose-200 rounded-xl px-4 py-2.5 text-center">
          <div className="flex items-center justify-center gap-1.5 mb-0.5">
            <ShieldAlert className="w-3.5 h-3.5 text-rose-600" />
            <p className="text-xs font-black text-rose-700 uppercase tracking-wider">Risk Agent</p>
          </div>
          <p className="text-[10px] text-rose-500">Adversarial stress-test</p>
        </div>
      </div>

      {/* Rounds */}
      {Array.from(rounds.entries()).sort(([a], [b]) => a - b).map(([round, { cfo, risk }]) => (
        <div key={round} className="grid grid-cols-[1fr_48px_1fr] gap-4 items-start">
          <div>{cfo && <RoundCard item={cfo} side="cfo" />}</div>
          <div className="flex items-start justify-center pt-3">
            <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-200 flex items-center justify-center">
              <span className="text-xs font-black text-slate-500">{round}</span>
            </div>
          </div>
          <div>{risk && <RoundCard item={risk} side="risk" />}</div>
        </div>
      ))}
    </div>
  );
}
