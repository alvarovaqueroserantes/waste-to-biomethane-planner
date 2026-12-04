'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { useDashboardStore } from '@/store/useDashboardStore';
import { usePolling } from '@/hooks/usePolling';
import { usePipelineStatusStream } from '@/hooks/usePipelineStatusStream';
import type { DashboardPayload } from '@/types/dashboard';

interface RunInfo {
  runRef: string;
  status: string;
  createdAt: string;
  isLatest: boolean;
}

export function PipelineControls() {
  const setPayload      = useDashboardStore((s) => s.setPayload);
  const setStoreLoading = useDashboardStore((s) => s.setLoading);
  const showToast       = useDashboardStore((s) => s.showToast);
  const currentRunRef   = useDashboardStore((s) => s.payload?.meta.runRef ?? '');

  const [runs, setRuns]               = useState<RunInfo[]>([]);
  const [loading, setLoading]         = useState(false);
  const [selectedRun, setSelectedRun] = useState('');
  const [currentStage, setCurrentStage]         = useState<string | null>(null);
  const [pipelineProgress, setPipelineProgress] = useState<number | null>(null);
  const [runMode, setRunMode] = useState<'discovery' | 'anchored'>('discovery');

  const fetchRuns = useCallback(async () => {
    try {
      const res  = await fetch('/api/runs');
      const data = await res.json();
      setRuns(data.runs ?? []);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => { fetchRuns(); }, [fetchRuns]);

  useEffect(() => {
    if (currentRunRef && !selectedRun) setSelectedRun(currentRunRef);
  }, [currentRunRef, selectedRun]);

  const switchRun = async (runRef: string) => {
    if (!runRef || runRef === currentRunRef) return;
    setLoading(true);
    setStoreLoading(true);
    try {
      const res = await fetch(`/api/dashboard?runRef=${runRef}`);
      if (res.ok) {
        const payload: DashboardPayload = await res.json();
        setPayload(payload);
        setSelectedRun(runRef);
      }
    } finally {
      setLoading(false);
      setStoreLoading(false);
    }
  };

  const { running: pipelineRunning, start: startPolling } = usePolling<{ runs: RunInfo[] }>({
    intervalMs: 6000,
    onData: (data) => {
      const latestRuns = data.runs ?? [];
      setRuns(latestRuns);
      const completed = latestRuns.find(r => r.status === 'completed' && r.runRef !== currentRunRef);
      if (completed) {
        switchRun(completed.runRef);
        showToast({ message: 'Pipeline complete — new run loaded.', type: 'success' });
        return true;
      }
      return false;
    },
  });

  // Roadmap 5.1 (Step 16) — SSE-based live pipeline status with
  // automatic polling fallback. The hook is dormant when the pipeline
  // is not running so we don't keep an open EventSource on idle screens.
  const { status: pipelineStatus } = usePipelineStatusStream({
    enabled: pipelineRunning,
  });

  useEffect(() => {
    if (!pipelineRunning) {
      setCurrentStage(null);
      setPipelineProgress(null);
      return;
    }
    setCurrentStage(pipelineStatus.stage ?? null);
    setPipelineProgress(pipelineStatus.progress ?? null);
  }, [pipelineRunning, pipelineStatus.stage, pipelineStatus.progress]);

  const triggerPipeline = async () => {
    if (pipelineRunning) return;
    try {
      await fetch('/api/pipeline', { 
        method: 'POST', 
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: runMode }) 
      });
      startPolling('/api/runs');
    } catch { /* no-op */ }
  };


  const formatDate = (iso: string) => {
    try {
      return new Date(iso).toLocaleString('en-GB', { month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' });
    } catch { return iso.slice(0, 16); }
  };

  const completedRuns = runs.filter(r => r.status === 'completed');

  return (
    <div className="absolute top-3 left-3 z-20 flex items-center gap-2">
      {/* Home link */}
      <Link
        href="/"
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold shadow-lg backdrop-blur-md border bg-white/70 border-white/30 text-slate-700 hover:bg-white/90 transition-all"
        title="Back to Executive Home"
      >
        ← Home
      </Link>

      {/* Run selector */}
      {completedRuns.length > 0 && (
        <div className="flex items-center gap-1.5 bg-white/70 backdrop-blur-md border border-white/30 rounded-lg px-3 py-1.5 shadow-lg">
          <span className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider whitespace-nowrap">Run</span>
          <select
            value={selectedRun}
            onChange={(e) => switchRun(e.target.value)}
            disabled={loading}
            className="bg-transparent text-xs text-slate-700 border-none outline-none cursor-pointer min-w-[130px]"
          >
            {completedRuns.map(r => (
              <option key={r.runRef} value={r.runRef} className="bg-white text-slate-800">
                {formatDate(r.createdAt)}{r.isLatest ? ' (latest)' : ''}
              </option>
            ))}
          </select>
          {loading && <span className="text-[10px] text-slate-400 animate-pulse">…</span>}
        </div>
      )}

      {/* Pipeline mode selector */}
      <div className="flex items-center gap-1.5 bg-white/70 backdrop-blur-md border border-white/30 rounded-lg px-2 py-1 shadow-lg">
        <span className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider whitespace-nowrap ml-1">Mode</span>
        <select
          value={runMode}
          onChange={(e) => setRunMode(e.target.value as 'discovery' | 'anchored')}
          disabled={pipelineRunning}
          className="bg-transparent text-xs text-slate-700 font-medium border-none outline-none cursor-pointer py-1"
        >
          <option value="discovery" className="bg-white">Discovery (Full Region)</option>
          <option value="anchored" className="bg-white">Anchored (Example Site Mas)</option>
        </select>
      </div>

      {/* Pipeline trigger button */}
      <button
        onClick={triggerPipeline}
        disabled={pipelineRunning}
        title={pipelineRunning ? 'Pipeline running…' : 'Run full pipeline'}
        className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold shadow-xl backdrop-blur-md border transition-all
          ${pipelineRunning
            ? 'bg-amber-500/20 border-amber-500/40 text-amber-300 cursor-not-allowed'
            : 'bg-emerald-600/90 border-emerald-500/60 text-white hover:bg-emerald-500/90 active:scale-95'
          }`}
      >
        {pipelineRunning ? (
          <>
            <span className="animate-spin inline-block">&times;</span>
            {currentStage ?? 'Running…'}
            {pipelineProgress != null && (
              <span className="ml-1 text-amber-200">{Math.round(pipelineProgress)}%</span>
            )}
          </>
        ) : (
          <><span>&#9654;</span> Run Pipeline</>
        )}
      </button>
    </div>
  );
}
