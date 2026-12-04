'use client';

import { useRef } from 'react';
import { useDashboardStore } from '@/store/useDashboardStore';
import { AgentVerdictBadge } from './AgentVerdictBadge';
import { AgentOrganigram } from './AgentOrganigram';
import { DebateRoundSummary } from './DebateRoundSummary';
import { WhatIfPanel } from './WhatIfPanel';
import { COLORS_CSS } from '@/lib/colorConstants';
import { usePolling } from '@/hooks/usePolling';
import type { DashboardPayload } from '@/types/dashboard';

const POLL_INTERVAL_MS = 7000;
const POLL_TIMEOUT_MS  = 5 * 60 * 1000;

export function CognitiveBoard() {
  const payload              = useDashboardStore((s) => s.payload);
  const setPayload           = useDashboardStore((s) => s.setPayload);
  const cognitiveBoardOpen   = useDashboardStore((s) => s.cognitiveBoardOpen);
  const toggleCognitiveBoard = useDashboardStore((s) => s.toggleCognitiveBoard);
  const showToast            = useDashboardStore((s) => s.showToast);

  const prevTranscriptRef = useRef<string>('');

  const { running: agenticRunning, start: startPolling } = usePolling<DashboardPayload>({
    intervalMs: POLL_INTERVAL_MS,
    timeoutMs:  POLL_TIMEOUT_MS,
    onData: (fresh) => {
      const freshTranscript = JSON.stringify(fresh.cognitive?.debateTranscript ?? []);
      if (freshTranscript !== prevTranscriptRef.current) {
        setPayload(fresh);
        showToast({ message: 'Tribunal complete — results updated.', type: 'success' });
        return true;
      }
      return false;
    },
  });

  if (!payload) return null;

  const { cognitive } = payload;
  const { investmentVerdict } = cognitive;
  const verdictColor = COLORS_CSS[investmentVerdict.consensus] ?? 'text-slate-700 bg-slate-50 border-slate-200';
  const runRef = payload.meta.runRef;

  const runTribunal = async () => {
    if (agenticRunning) return;
    prevTranscriptRef.current = JSON.stringify(cognitive.debateTranscript);
    try {
      await fetch('/api/agentic', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ runRef }),
      });
      startPolling(`/api/dashboard?runRef=${runRef}`);
    } catch { /* no-op */ }
  };

  return (
    <div className="absolute bottom-6 left-4 z-20 w-80">
      {/* Header bar — always visible */}
      <button
        onClick={toggleCognitiveBoard}
        className={`w-full flex items-center justify-between px-4 py-2.5
          bg-white/85 backdrop-blur-xl border border-white/60 shadow-lg
          transition-all duration-200 hover:bg-white/95
          ${cognitiveBoardOpen ? 'rounded-t-xl border-b-white/10' : 'rounded-xl'}`}
      >
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-indigo-500 animate-pulse" />
          <span className="text-xs font-semibold text-slate-700 tracking-wide">Cognitive Board</span>
          <span className="text-xs text-slate-400">V6</span>
        </div>
        <div className="flex items-center gap-2">
          <span className={`text-xs font-bold px-2 py-0.5 rounded border ${verdictColor}`}>
            {investmentVerdict.consensus}
          </span>
          <span className="text-slate-300 text-xs">{cognitiveBoardOpen ? '▼' : '▲'}</span>
        </div>
      </button>

      {/* Expanded body */}
      {cognitiveBoardOpen && (
        <div className="bg-white/85 backdrop-blur-xl border border-t-0 border-white/60
          rounded-b-xl shadow-lg p-4 space-y-3">

          {/* Agent Topology Organigram */}
          <section>
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                Agent Topology
              </span>
              <span className="text-[9px] text-slate-300">LangGraph · 9 nodes</span>
            </div>
            <AgentOrganigram cognitive={cognitive} />
          </section>

          <div className="border-t border-slate-100" />

          {/* Agent verdicts — 2×2 grid including chemistry agent */}
          <div className="grid grid-cols-2 gap-2">
            <AgentVerdictBadge
              label="CFO Agent"
              recommendation={cognitive.cfoAgent.recommendation}
              status={cognitive.cfoAgent.status}
            />
            <AgentVerdictBadge
              label="Risk Agent"
              recommendation={cognitive.riskAgent.recommendation}
              status={cognitive.riskAgent.status}
            />
            <AgentVerdictBadge
              label="Chemistry Agent"
              recommendation={cognitive.chemistryAgent.recommendation}
              status={cognitive.chemistryAgent.status}
            />
            <AgentVerdictBadge
              label="Logistics Agent"
              recommendation={cognitive.logisticsAgent.recommendation}
              status={cognitive.logisticsAgent.status}
            />
          </div>

          {/* Tribunal summary */}
          <div className="bg-slate-50 rounded-lg px-3 py-2.5 border border-slate-100 space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400">Debate rounds</span>
              <span className="font-semibold text-slate-700">{investmentVerdict.roundsCompleted}</span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400">Consensus</span>
              <span className={`font-semibold ${investmentVerdict.consensusReached ? 'text-emerald-600' : 'text-amber-600'}`}>
                {investmentVerdict.consensusReached ? 'Reached' : 'Not reached'}
              </span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400">CFO &rarr; Risk</span>
              <span className="font-mono text-slate-600">
                {investmentVerdict.cfoFinalPosition} &rarr; {investmentVerdict.riskFinalPosition}
              </span>
            </div>
          </div>

          {/* Run Tribunal button */}
          <button
            onClick={runTribunal}
            disabled={agenticRunning}
            title={agenticRunning ? 'Tribunal running — polling for results…' : 'Re-run the AI investment tribunal for this run'}
            className={`w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg
              text-xs font-semibold border transition-all duration-200
              ${agenticRunning
                ? 'bg-indigo-50 border-indigo-200 text-indigo-400 cursor-not-allowed'
                : 'bg-indigo-600 border-indigo-500 text-white hover:bg-indigo-500 active:scale-95 shadow-sm'
              }`}
          >
            {agenticRunning ? (
              <>
                <span className="w-3 h-3 rounded-full border-2 border-indigo-300 border-t-indigo-500 animate-spin" />
                Tribunal running&hellip;
              </>
            ) : (
              <>
                <span className="text-[10px]">&#9670;</span>
                Run Tribunal
              </>
            )}
          </button>

          {/* Debate transcript */}
          {cognitive.debateTranscript.length > 0 && (
            <DebateRoundSummary rounds={cognitive.debateTranscript} />
          )}

          <WhatIfPanel />

          <p className="text-xs text-slate-300 text-center pt-1">
            LangGraph &middot; Claude &middot; WTB Tribunal
          </p>
        </div>
      )}
    </div>
  );
}
