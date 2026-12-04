'use client';

import { useRef, useState } from 'react';
import { useDashboardStore } from '@/store/useDashboardStore';
import type { FinancialProjection } from '@/types/dashboard';

const DELTA_RE = /__SCENARIO_DELTA__([\s\S]*?)__END__/g;
const TOOL_RUNNING_RE = /__TOOL_RUNNING__:?(\w*)/;

interface ScenarioDelta {
  original: FinancialProjection;
  revised: FinancialProjection;
  params: Record<string, number>;
}

interface HistoryEntry {
  role: 'user' | 'assistant';
  content: string;
}

function pct(val: number, ref: number): string {
  const p = ((val - ref) / Math.abs(ref)) * 100;
  return (p >= 0 ? '+' : '') + p.toFixed(1) + '%';
}

function DeltaTable({ delta }: { delta: ScenarioDelta }) {
  const setVariant  = useDashboardStore((s) => s.setVariant);
  const clearVariant = useDashboardStore((s) => s.clearVariant);
  const variantActive = useDashboardStore((s) => s.variantActive);
  const { original: o, revised: r, params } = delta;

  const roiDelta    = r.postTaxRoiPct - o.postTaxRoiPct;
  const revDelta    = pct(r.projectedRevenueEur, o.projectedRevenueEur);
  const opexDelta   = pct(r.projectedOpexEur, o.projectedOpexEur);

  return (
    <div className="mt-2 bg-white rounded-xl border border-indigo-100 overflow-hidden">
      <div className="px-3 py-2 bg-indigo-50 border-b border-indigo-100">
        <p className="text-[10px] font-semibold text-indigo-700 uppercase tracking-wider">
          Simulation Result
        </p>
        <p className="text-[10px] text-indigo-500 mt-0.5">
          {Object.entries(params).map(([k, v]) => `${k}: ${v}`).join(' · ')}
        </p>
      </div>
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-slate-100">
            <th className="text-left px-3 py-1.5 text-slate-400 font-normal">Metric</th>
            <th className="text-right px-3 py-1.5 text-slate-400 font-normal">Baseline</th>
            <th className="text-right px-3 py-1.5 text-slate-400 font-normal">Revised</th>
            <th className="text-right px-3 py-1.5 text-slate-400 font-normal">Δ</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-50">
          <tr>
            <td className="px-3 py-1.5 text-slate-600">Post-Tax ROI</td>
            <td className="px-3 py-1.5 text-right text-slate-700">{o.postTaxRoiPct.toFixed(1)}%</td>
            <td className="px-3 py-1.5 text-right font-semibold text-slate-800">{r.postTaxRoiPct.toFixed(1)}%</td>
            <td className={`px-3 py-1.5 text-right font-semibold ${roiDelta >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
              {roiDelta >= 0 ? '+' : ''}{roiDelta.toFixed(1)} pp
            </td>
          </tr>
          <tr>
            <td className="px-3 py-1.5 text-slate-600">Revenue</td>
            <td className="px-3 py-1.5 text-right text-slate-700">€{(o.projectedRevenueEur / 1e6).toFixed(1)}M</td>
            <td className="px-3 py-1.5 text-right font-semibold text-slate-800">€{(r.projectedRevenueEur / 1e6).toFixed(1)}M</td>
            <td className={`px-3 py-1.5 text-right font-semibold ${r.projectedRevenueEur >= o.projectedRevenueEur ? 'text-emerald-600' : 'text-rose-600'}`}>
              {revDelta}
            </td>
          </tr>
          <tr>
            <td className="px-3 py-1.5 text-slate-600">OPEX</td>
            <td className="px-3 py-1.5 text-right text-slate-700">€{(o.projectedOpexEur / 1e6).toFixed(1)}M</td>
            <td className="px-3 py-1.5 text-right font-semibold text-slate-800">€{(r.projectedOpexEur / 1e6).toFixed(1)}M</td>
            <td className={`px-3 py-1.5 text-right font-semibold ${r.projectedOpexEur <= o.projectedOpexEur ? 'text-emerald-600' : 'text-rose-600'}`}>
              {opexDelta}
            </td>
          </tr>
        </tbody>
      </table>
      <div className="px-3 py-2 border-t border-slate-100 flex gap-2">
        <button
          onClick={() => setVariant(r, params)}
          className="flex-1 py-1 rounded-lg text-[10px] font-semibold bg-indigo-500 hover:bg-indigo-600 text-white transition-colors"
        >
          Apply to Dashboard
        </button>
        {variantActive && (
          <button
            onClick={clearVariant}
            className="flex-1 py-1 rounded-lg text-[10px] font-semibold bg-slate-100 hover:bg-slate-200 text-slate-600 transition-colors"
          >
            Reset
          </button>
        )}
      </div>
    </div>
  );
}

export function WhatIfPanel() {
  const [open, setOpen]           = useState(false);
  const [question, setQuestion]   = useState('');
  const [displayText, setDisplayText] = useState('');
  const [toolRunning, setToolRunning] = useState<string | null>(null);
  const [delta, setDelta]         = useState<ScenarioDelta | null>(null);
  const [loading, setLoading]     = useState(false);
  const [history, setHistory]     = useState<HistoryEntry[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  const bufRef   = useRef('');

  function parseDelta(raw: string): [string, ScenarioDelta | null] {
    let parsed: ScenarioDelta | null = null;
    const cleaned = raw.replace(DELTA_RE, (_, json: string) => {
      try { parsed = JSON.parse(json) as ScenarioDelta; } catch { /* ignore */ }
      return '';
    }).replace(/__TOOL_RUNNING__:?\w*/g, '');
    return [cleaned, parsed];
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim() || loading) return;

    const submittedQuestion = question.trim();
    abortRef.current?.abort();
    abortRef.current = new AbortController();
    setLoading(true);
    setDisplayText('');
    setToolRunning(null);
    setDelta(null);
    bufRef.current = '';

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: submittedQuestion, history }),
        signal: abortRef.current.signal,
      });

      if (!res.ok || !res.body) {
        setDisplayText('Error: Could not reach the analysis engine.');
        return;
      }

      const reader  = res.body.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        bufRef.current += decoder.decode(value, { stream: true });

        // Detect tool running marker and extract tool name
        const toolMatch = TOOL_RUNNING_RE.exec(bufRef.current);
        if (toolMatch) setToolRunning(toolMatch[1] || 'simulation');

        const [cleaned, foundDelta] = parseDelta(bufRef.current);
        if (foundDelta) {
          setDelta(foundDelta);
          setToolRunning(null);
        }
        setDisplayText(cleaned.trim());
      }

      // Append exchange to history (max 3 pairs = 6 items)
      const [finalCleaned] = parseDelta(bufRef.current);
      const assistantText = finalCleaned.replace(/__TOOL_RUNNING__:?\w*/g, '').trim();
      if (assistantText) {
        setHistory((prev) =>
          [
            ...prev,
            { role: 'user' as const, content: submittedQuestion },
            { role: 'assistant' as const, content: assistantText },
          ].slice(-6) as HistoryEntry[]
        );
      }
      setQuestion('');
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        setDisplayText('Error: Analysis request failed.');
      }
    } finally {
      setLoading(false);
      setToolRunning(null);
    }
  }

  return (
    <div className="mt-3 border-t border-slate-100 pt-3">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between text-xs font-semibold
          text-slate-600 hover:text-slate-800 transition-colors"
      >
        <span className="flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-violet-500" />
          What-If Analysis
          {history.length > 0 && (
            <span className="text-[10px] text-violet-400 font-normal">
              ({history.length / 2} {history.length / 2 === 1 ? 'exchange' : 'exchanges'})
            </span>
          )}
        </span>
        <span className="text-slate-300 text-[10px]">{open ? '▲' : '▼'}</span>
      </button>

      {open && (
        <div className="mt-2.5 space-y-2">
          {/* Conversation history */}
          {history.length > 0 && (
            <div className="space-y-1.5 max-h-32 overflow-y-auto">
              {history.map((entry, i) => (
                <div key={i} className={`text-[11px] leading-relaxed px-2 py-1 rounded-lg ${
                  entry.role === 'user'
                    ? 'bg-violet-50 text-violet-700 font-medium'
                    : 'bg-slate-50 text-slate-600'
                }`}>
                  {entry.content}
                </div>
              ))}
            </div>
          )}

          <form onSubmit={handleSubmit} className="flex gap-1.5">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={history.length > 0 ? 'Follow-up question…' : 'What if electricity drops to €100/MWh?'}
              className="flex-1 text-xs bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5
                text-slate-700 placeholder-slate-400
                focus:outline-none focus:ring-1 focus:ring-violet-400"
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !question.trim()}
              className="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors
                bg-violet-500 hover:bg-violet-600 disabled:bg-slate-200
                text-white disabled:text-slate-400"
            >
              {loading ? '…' : 'Ask'}
            </button>
          </form>

          {toolRunning && (
            <div className="flex items-center gap-1.5 px-2.5 py-1.5 bg-indigo-50 border border-indigo-100 rounded-lg">
              <span className="w-2 h-2 rounded-full bg-indigo-400 animate-pulse" />
              <span className="text-xs text-indigo-600 font-medium">Running: {toolRunning}…</span>
            </div>
          )}

          {delta && <DeltaTable delta={delta} />}

          {(displayText || loading) && (
            <div className="bg-slate-50 rounded-lg p-2.5 border border-slate-100 max-h-48 overflow-y-auto">
              {displayText ? (
                <p className="text-xs text-slate-600 leading-relaxed whitespace-pre-wrap">
                  {displayText}
                  {loading && (
                    <span className="inline-block w-1.5 h-3 bg-violet-400 animate-pulse ml-0.5 align-middle" />
                  )}
                </p>
              ) : (
                <p className="text-xs text-slate-400 animate-pulse">Analyzing scenario…</p>
              )}
            </div>
          )}

          {history.length > 0 && (
            <button
              onClick={() => setHistory([])}
              className="text-[10px] text-slate-400 hover:text-slate-600 underline"
            >
              Clear history
            </button>
          )}
        </div>
      )}
    </div>
  );
}
