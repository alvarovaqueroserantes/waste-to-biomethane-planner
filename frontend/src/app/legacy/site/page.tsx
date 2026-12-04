'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle, CheckCircle2, ChevronDown, ChevronUp,
  Cpu, Database, Download, FileJson, FileText,
  Layers3, MapPinned, Network, RefreshCw,
  Shield, TrendingUp, WifiOff, Zap,
} from 'lucide-react';
import { AppNav } from '@/components/nav/AppNav';
import { LayerToggle } from '@/components/map/LayerToggle';
import { SafeCockpitMap } from '@/components/map/SafeCockpitMap';
import { RunSwitcher } from '@/components/site/RunSwitcher';
import { WorkflowRail, type WorkflowAction } from '@/components/site/WorkflowRail';
import { DiscoveryPanel } from '@/components/site/DiscoveryPanel';
import { OptimizationPanel } from '@/components/site/OptimizationPanel';
import { TribunalDecisionPanel } from '@/components/site/TribunalDecisionPanel';
import { AgenticTracePanel } from '@/components/site/AgenticTracePanel';
import { ArtifactInspector } from '@/components/site/ArtifactInspector';
import { WhatIfPanel, type WhatIfFormValues } from '@/components/site/WhatIfPanel';
import { InvestmentMemoPanel } from '@/components/site/InvestmentMemoPanel';
import { OnboardingGuide } from '@/components/site/OnboardingGuide';
import { DEFAULT_SITE_SCENARIO, type ScenarioCatalogResponse } from '@/lib/defaultScenario';
import { createEmptyDashboardPayload } from '@/lib/dashboardEmpty';
import { siteDashboardToDashboardPayload } from '@/lib/siteDashboardAdapter';
import { getScenarios, runSiteScout, runWhatIf, startSiteRun, startTribunal, updateSiteScoutReviews } from '@/lib/api/site';
import { toErrorMessage } from '@/lib/api/errors';
import { useDashboardStore } from '@/store/useDashboardStore';
import { useRunCatalog } from '@/hooks/useRunCatalog';
import { useActiveRunDashboard } from '@/hooks/useActiveRunDashboard';
import { useRunTrace } from '@/hooks/useRunTrace';
import { useRunArtifacts } from '@/hooks/useRunArtifacts';
import { useRunSemanticAudit } from '@/hooks/useRunSemanticAudit';
import { useJobStream } from '@/hooks/useJobStream';
import { useCollapseState } from '@/hooks/useCollapseState';
import { cn } from '@/lib/utils';

// ─── Helpers ──────────────────────────────────────────────────────────────────

function parseCoordinates(input: string): { lat: string; lon: string } | null {
  const text = input.trim();
  const match = text.match(/@(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)/) || text.match(/^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/);
  return match ? { lat: match[1], lon: match[2] } : null;
}

function numberFrom(value: string): number { return Number(value); }

function isTerminal(status?: string | null): boolean {
  return ['completed', 'failed', 'error', 'degraded'].includes(String(status ?? '').toLowerCase());
}

function formatAgo(date: Date | null): string | null {
  if (!date) return null;
  const secs = Math.floor((Date.now() - date.getTime()) / 1000);
  if (secs < 60) return 'just now';
  return `${Math.floor(secs / 60)}m ago`;
}

function fmtKPI(value: unknown): string {
  if (typeof value === 'string' && value.trim()) return value;
  const n = Number(value);
  if (!Number.isFinite(n)) return 'Pending';
  if (Math.abs(n) >= 1_000_000) return `€${(n / 1_000_000).toFixed(1)}M`;
  if (Math.abs(n) >= 1_000)     return `€${(n / 1_000).toFixed(0)}K`;
  return `€${n.toFixed(0)}`;
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function SiteDecisionRoomPage() {
  const activeRunRef  = useDashboardStore((s) => s.activeRunRef);
  const setActiveRunRef = useDashboardStore((s) => s.setActiveRunRef);
  const phase         = useDashboardStore((s) => s.runPhase);
  const setPhase      = useDashboardStore((s) => s.setRunPhase);
  const setMapPayload = useDashboardStore((s) => s.setPayload);
  const setMapLoading = useDashboardStore((s) => s.setLoading);
  const setMapError   = useDashboardStore((s) => s.setError);
  const selectNode    = useDashboardStore((s) => s.selectNode);
  const showToast     = useDashboardStore((s) => s.showToast);

  const { runs, loading: runsLoading, refresh: refreshRuns } = useRunCatalog();
  const { dashboard, loading: dashboardLoading, error: dashboardError, refresh: refreshDashboard, setDashboard, lastUpdatedAt } = useActiveRunDashboard(activeRunRef);
  const { trace, loading: traceLoading, refresh: refreshTrace } = useRunTrace(activeRunRef);
  const { artifacts, loading: artifactsLoading, refresh: refreshArtifacts } = useRunArtifacts(activeRunRef);
  const { audit, loading: auditLoading, refresh: refreshAudit } = useRunSemanticAudit(activeRunRef);

  const [scenarioCatalog, setScenarioCatalog] = useState<ScenarioCatalogResponse | null>(null);
  const [scenarioId, setScenarioId]           = useState(DEFAULT_SITE_SCENARIO.scenarioId);
  const [siteLat, setSiteLat]                 = useState(String(DEFAULT_SITE_SCENARIO.defaultAnchorSite?.lat ?? ''));
  const [siteLon, setSiteLon]                 = useState(String(DEFAULT_SITE_SCENARIO.defaultAnchorSite?.lon ?? ''));
  const [searchRadiusKm, setSearchRadiusKm]   = useState(String(DEFAULT_SITE_SCENARIO.defaultSearchRadiusKm));
  const [mapsInput, setMapsInput]             = useState('');
  const [testingMode, setTestingMode]         = useState(false);
  const [notice, setNotice]                   = useState<string | null>(null);
  const [whatIfLoading, setWhatIfLoading]     = useState(false);
  const [whatIfResult, setWhatIfResult]       = useState<Record<string, unknown> | null>(null);
  const [isOnline, setIsOnline]               = useState(true);
  const [exportMenuOpen, setExportMenuOpen]   = useState(false);
  const [exporting, setExporting]             = useState(false);
  const [artifactsOpen, toggleArtifacts]      = useCollapseState('artifacts', false);
  const [mobileConfigOpen, setMobileConfigOpen] = useState(false);

  const exportMenuRef = useRef<HTMLDivElement>(null);

  // Online/offline
  useEffect(() => {
    const onOnline  = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    setIsOnline(navigator.onLine);
    window.addEventListener('online',  onOnline);
    window.addEventListener('offline', onOffline);
    return () => { window.removeEventListener('online', onOnline); window.removeEventListener('offline', onOffline); };
  }, []);

  // Export menu click-outside
  useEffect(() => {
    if (!exportMenuOpen) return;
    const onClickOutside = (e: MouseEvent) => {
      if (exportMenuRef.current && !exportMenuRef.current.contains(e.target as Node)) setExportMenuOpen(false);
    };
    document.addEventListener('mousedown', onClickOutside);
    return () => document.removeEventListener('mousedown', onClickOutside);
  }, [exportMenuOpen]);

  // Coordinate parsing
  const numericLat  = numberFrom(siteLat);
  const numericLon  = numberFrom(siteLon);
  const radiusKm    = Number(searchRadiusKm);
  const coordsValid = siteLat.trim() !== '' && siteLon.trim() !== '' &&
    Number.isFinite(numericLat) && Number.isFinite(numericLon) &&
    numericLat >= -90 && numericLat <= 90 && numericLon >= -180 && numericLon <= 180;
  const radiusValid = Number.isFinite(radiusKm) && radiusKm > 0 && radiusKm <= 250;

  const selectedScenario = useMemo(
    () => scenarioCatalog?.scenarios.find((s) => s.scenarioId === scenarioId) ?? DEFAULT_SITE_SCENARIO,
    [scenarioCatalog, scenarioId],
  );

  const anchorLabel = useMemo(() => {
    const def = selectedScenario.defaultAnchorSite;
    if (def && Math.abs(def.lat - numericLat) < 0.000001 && Math.abs(def.lon - numericLon) < 0.000001)
      return selectedScenario.defaultAnchorLabel ?? selectedScenario.label;
    return coordsValid ? `Custom ${numericLat.toFixed(5)}, ${numericLon.toFixed(5)}` : selectedScenario.label;
  }, [coordsValid, numericLat, numericLon, selectedScenario]);

  const runAligned = Boolean(activeRunRef && dashboard?.site) &&
    Math.abs(Number(dashboard?.site.lat) - numericLat) < 0.000001 &&
    Math.abs(Number(dashboard?.site.lon) - numericLon) < 0.000001;

  const candidates      = useMemo(() => dashboard?.discovery.candidates ?? [], [dashboard]);
  const hasCandidates   = candidates.length > 0;
  const hasApproval     = candidates.some((c) => c.approval_state === 'approved');
  const hasBusinessCase = Boolean(dashboard?.businessCase.summary?.npv_eur || dashboard?.businessCase.summary?.npv_eur_fmt);
  const hasTribunal     = Boolean(dashboard?.tribunal.recommendation || dashboard?.tribunal.memo);
  const hasMemo         = Boolean(dashboard?.explainability?.executiveSummary || dashboard?.explainability?.whyThisNetwork?.headline || dashboard?.tribunal.memo);
  const providerStatus  = dashboard?.providers?.find((p) => p.status === 'ready')?.provider || dashboard?.provenance.externalMapsProvider;

  // KPI data from summary
  const bizSummary = dashboard?.businessCase?.summary as Record<string, unknown> | undefined;

  useEffect(() => {
    getScenarios().then(setScenarioCatalog).catch(() => undefined);
    setMapPayload(createEmptyDashboardPayload());
  }, [setMapPayload]);

  useEffect(() => {
    if (!dashboard) return;
    setMapPayload(siteDashboardToDashboardPayload(dashboard));
    setMapError(null);
    if (dashboard.site) {
      setSiteLat(String(dashboard.site.lat));
      setSiteLon(String(dashboard.site.lon));
      setSearchRadiusKm(String(dashboard.site.searchRadiusKm || radiusKm || DEFAULT_SITE_SCENARIO.defaultSearchRadiusKm));
    }
  }, [dashboard, radiusKm, setMapError, setMapPayload]);

  const refreshSelectedRun = useCallback(async (targetRunRef = activeRunRef) => {
    if (!targetRunRef) return;
    setMapLoading(true);
    const [nextDashboard] = await Promise.all([
      refreshDashboard(targetRunRef),
      refreshTrace(targetRunRef),
      refreshArtifacts(targetRunRef),
      refreshAudit(targetRunRef),
      refreshRuns(),
    ]);
    if (nextDashboard) { setMapPayload(siteDashboardToDashboardPayload(nextDashboard)); setMapError(null); }
    setMapLoading(false);
  }, [activeRunRef, refreshArtifacts, refreshAudit, refreshDashboard, refreshRuns, refreshTrace, setMapError, setMapLoading, setMapPayload]);

  const { events: jobEvents, activeJobId, start: startJobPolling, stop: stopJobPolling, clear: clearJobEvents } = useJobStream(async () => {
    setPhase('idle');
    await refreshSelectedRun();
  });

  // Resume detection on run select
  const phaseRef = useRef(phase);
  phaseRef.current = phase;
  useEffect(() => {
    if (!activeRunRef) return;
    let cancelled = false;
    (async () => {
      try {
        const [nextDashboard, nextTrace] = await Promise.all([refreshDashboard(activeRunRef), refreshTrace(activeRunRef)]);
        if (cancelled || phaseRef.current !== 'idle') return;
        const traceState = String(nextTrace?.state || nextTrace?.status || '').toLowerCase();
        const discoveryStatus = String(nextDashboard?.discovery?.status || '').toLowerCase();
        if (['running', 'draft_discovery'].some((s) => discoveryStatus.includes(s))) {
          setPhase('discovery');
        } else if (!isTerminal(traceState) && traceState !== '' && traceState !== 'idle' && traceState !== 'draft') {
          setPhase(Boolean(nextDashboard?.businessCase?.summary?.npv_eur) ? 'tribunal' : 'optimization');
        }
        if (nextDashboard) setMapPayload(siteDashboardToDashboardPayload(nextDashboard));
      } catch { /* best-effort */ }
    })();
    return () => { cancelled = true; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeRunRef]);

  // Polling loop while a phase is active (no SSE job)
  const prevPhaseRef = useRef<string>('idle');
  useEffect(() => {
    if (phase === 'idle' || activeJobId) return undefined;
    const interval = setInterval(async () => {
      if (!activeRunRef) return;
      const [nextDashboard, nextTrace] = await Promise.all([
        refreshDashboard(activeRunRef), refreshTrace(activeRunRef), refreshRuns(),
      ]);
      if (nextDashboard) setMapPayload(siteDashboardToDashboardPayload(nextDashboard));
      const traceState      = String(nextTrace?.state || nextTrace?.status || '').toLowerCase();
      const discoveryStatus = String(nextDashboard?.discovery.status || '').toLowerCase();
      const failed   = ['failed', 'error'].includes(traceState) || ['failed', 'error'].includes(discoveryStatus);
      const complete = failed ||
        (phase === 'discovery'    && ['completed', 'degraded'].includes(discoveryStatus)) ||
        (phase === 'optimization' && Boolean(nextDashboard?.businessCase.summary?.npv_eur || traceState === 'completed')) ||
        (phase === 'tribunal'     && Boolean(nextDashboard?.tribunal.recommendation || nextDashboard?.tribunal.memo));
      if (complete || isTerminal(traceState)) {
        const completedPhase = phase;
        setPhase('idle');
        await refreshSelectedRun(activeRunRef);
        if (failed) {
          setNotice('The active phase failed. Inspect the run trace and logs on the Runs page.');
        } else if (completedPhase === 'discovery') {
          const count = nextDashboard?.discovery.counts
            ? Number((nextDashboard.discovery.counts as Record<string, unknown>).total_candidates ?? 0) : 0;
          if (count > 0) {
            showToast({
              type: 'info',
              message: `${count} candidate${count !== 1 ? 's' : ''} found — advance to Review?`,
              action: { label: 'Approve Best', onClick: handleApproveBest },
              duration: 8000,
            });
          }
        }
        prevPhaseRef.current = completedPhase;
      }
    }, 3000);
    return () => clearInterval(interval);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeJobId, activeRunRef, phase, refreshDashboard, refreshRuns, refreshSelectedRun, refreshTrace, setMapPayload]);

  // ── Handlers ────────────────────────────────────────────────────────────────

  const handleSelectRun = useCallback((runRef: string | null) => {
    setNotice(null); setWhatIfResult(null); setPhase('idle');
    stopJobPolling(); clearJobEvents(); selectNode(null);
    setDashboard(null); setMapPayload(createEmptyDashboardPayload());
    setActiveRunRef(runRef);
  }, [clearJobEvents, selectNode, setActiveRunRef, setDashboard, setMapPayload, stopJobPolling]);

  const handleApplyCoordinates = useCallback(() => {
    const parsed = parseCoordinates(mapsInput);
    if (!parsed) { setNotice('Invalid coordinate input. Paste a Google Maps URL containing @lat,lon or enter lat,lon.'); return; }
    setSiteLat(parsed.lat); setSiteLon(parsed.lon);
    handleSelectRun(null); setNotice(null);
  }, [handleSelectRun, mapsInput]);

  const sitePayload = useMemo(() => ({
    mode: 'anchored_single_site' as const, scenarioId,
    site: { label: anchorLabel, lat: numericLat, lon: numericLon, source_type: 'manual_coordinates', source_value: `${numericLat},${numericLon}` },
    searchRadiusKm: radiusKm,
    providers: { maps: true, web: true, rag: !testingMode, llm: !testingMode },
    testingMode,
  }), [anchorLabel, numericLat, numericLon, radiusKm, scenarioId, testingMode]);

  const handleDiscovery = useCallback(async () => {
    if (!coordsValid || !radiusValid) { setNotice('Enter valid coordinates and a radius between 0 and 250 km.'); return; }
    setPhase('discovery'); setNotice(null);
    try {
      let targetRunRef = activeRunRef && runAligned ? activeRunRef : null;
      if (!targetRunRef) {
        const response = await startSiteRun({ ...sitePayload, options: { runSiteScout: true, runThermo: false, runTribunal: false, runMonteCarlo: false } });
        if (!response.runRef) throw new Error('Discovery run did not return a run reference.');
        targetRunRef = response.runRef;
        setActiveRunRef(targetRunRef);
        if (response.jobId) startJobPolling(response.jobId);
      } else {
        const response = await runSiteScout(targetRunRef, testingMode);
        if (response.jobId) startJobPolling(response.jobId);
      }
      await refreshRuns();
    } catch (err) { setPhase('idle'); setNotice(toErrorMessage(err, 'Discovery failed')); }
  }, [activeRunRef, coordsValid, radiusValid, refreshRuns, runAligned, setActiveRunRef, sitePayload, startJobPolling, testingMode]);

  const handleReview = useCallback(async (candidateId: string, approvalState: 'approved' | 'rejected' | 'needs_review') => {
    if (!activeRunRef) return;
    setNotice(null);
    const original = dashboard;
    setDashboard((prev) => {
      if (!prev) return prev;
      return { ...prev, discovery: { ...prev.discovery, candidates: (prev.discovery.candidates ?? []).map((c) => c.candidate_id === candidateId ? { ...c, approval_state: approvalState } : c) } };
    });
    try {
      await updateSiteScoutReviews(activeRunRef, [{ candidateId, approvalState }]);
      await refreshSelectedRun(activeRunRef);
    } catch (err) {
      setDashboard(original);
      setNotice(toErrorMessage(err, 'Candidate review failed'));
      showToast({ type: 'error', message: 'Review update failed — reverted.', duration: 4000 });
    }
  }, [activeRunRef, dashboard, refreshSelectedRun, setDashboard, showToast]);

  const handleApproveBest = useCallback(() => {
    const candidate = candidates.find((c) => c.approval_state === 'pending_review') ?? candidates[0];
    if (candidate) handleReview(candidate.candidate_id, 'approved');
  }, [candidates, handleReview]);

  const handleOptimize = useCallback(async () => {
    if (!activeRunRef || !hasApproval || !runAligned) {
      setNotice(!activeRunRef ? 'Select or create a discovery run first.' : !hasApproval ? 'Approve at least one candidate before optimization.' : 'The active run coordinates must match the current configuration.'); return;
    }
    setPhase('optimization'); setNotice(null);
    try {
      const response = await startSiteRun({ ...sitePayload, sourceRunRef: activeRunRef, options: { runSiteScout: false, runThermo: true, runTribunal: true, runMonteCarlo: true } });
      if (response.runRef) setActiveRunRef(response.runRef);
      if (response.jobId) startJobPolling(response.jobId);
      await refreshRuns();
    } catch (err) { setPhase('idle'); setNotice(toErrorMessage(err, 'Optimization failed')); }
  }, [activeRunRef, hasApproval, refreshRuns, runAligned, setActiveRunRef, sitePayload, startJobPolling]);

  const handleTribunal = useCallback(async () => {
    if (!activeRunRef || !hasBusinessCase || !runAligned) {
      setNotice(!activeRunRef ? 'Select a run first.' : !hasBusinessCase ? 'Complete optimization before launching the tribunal.' : 'The active run coordinates must match the current configuration.'); return;
    }
    setPhase('tribunal'); setNotice(null);
    try {
      const response = await startTribunal(activeRunRef, testingMode);
      if (response.jobId) startJobPolling(response.jobId);
      await refreshRuns();
    } catch (err) { setPhase('idle'); setNotice(toErrorMessage(err, 'Tribunal failed')); }
  }, [activeRunRef, hasBusinessCase, refreshRuns, runAligned, startJobPolling, testingMode]);

  const handleWhatIf = useCallback(async (values: WhatIfFormValues) => {
    if (!activeRunRef || !hasBusinessCase) return;
    setWhatIfLoading(true); setNotice(null);
    try { setWhatIfResult(await runWhatIf(activeRunRef, values)); }
    catch (err) { setNotice(toErrorMessage(err, 'What-if failed')); }
    finally { setWhatIfLoading(false); }
  }, [activeRunRef, hasBusinessCase]);

  const handleExportJson = useCallback(async () => {
    if (!dashboard || !activeRunRef) return;
    setExporting(true);
    try { const { exportRunJson } = await import('@/lib/exportRunPdf'); await exportRunJson(dashboard, activeRunRef); }
    catch { showToast({ type: 'error', message: 'JSON export failed.', duration: 4000 }); }
    finally { setExporting(false); setExportMenuOpen(false); }
  }, [activeRunRef, dashboard, showToast]);

  const handleExportPdf = useCallback(async () => {
    if (!dashboard || !activeRunRef) return;
    setExporting(true);
    try { const { exportRunPdf } = await import('@/lib/exportRunPdf'); await exportRunPdf(dashboard, activeRunRef); }
    catch { showToast({ type: 'error', message: 'PDF export failed.', duration: 4000 }); }
    finally { setExporting(false); setExportMenuOpen(false); }
  }, [activeRunRef, dashboard, showToast]);

  // ── Workflow actions ─────────────────────────────────────────────────────────

  const workflowActions: WorkflowAction[] = [
    {
      key: 'discovery',
      title: hasCandidates ? 'Refresh Discovery' : 'AI Discovery',
      subtitle: 'Find nearby waste sources with AI agents.',
      status: phase === 'discovery' ? 'running' : hasCandidates ? 'done' : coordsValid && radiusValid ? 'ready' : 'blocked',
      disabledReason: !coordsValid || !radiusValid ? 'Valid coordinates and radius are required.' : null,
      onClick: handleDiscovery,
    },
    {
      key: 'review',
      title: hasApproval ? 'Candidate Approved' : 'Approve Best',
      subtitle: 'Promote a source candidate into optimizer input.',
      status: hasApproval ? 'done' : hasCandidates ? 'ready' : 'blocked',
      disabledReason: hasCandidates ? null : 'Run discovery first.',
      onClick: handleApproveBest,
    },
    {
      key: 'optimization',
      title: hasBusinessCase ? 'Optimization Complete' : 'Run Pipeline',
      subtitle: 'Model network economics and financial projections.',
      status: phase === 'optimization' ? 'running' : hasBusinessCase ? 'done' : hasApproval && runAligned ? 'ready' : 'blocked',
      disabledReason: !activeRunRef ? 'Select or create a run first.' : !hasApproval ? 'Approve at least one candidate.' : !runAligned ? 'Run coordinates must match this configuration.' : null,
      onClick: handleOptimize,
    },
    {
      key: 'tribunal',
      title: hasTribunal ? 'Tribunal Complete' : 'AI Tribunal',
      subtitle: 'CFO vs. Risk agent debate and investment verdict.',
      status: phase === 'tribunal' ? 'running' : hasTribunal ? 'done' : hasBusinessCase && runAligned ? 'ready' : 'blocked',
      disabledReason: !hasBusinessCase ? 'Complete optimization first.' : !runAligned ? 'Run coordinates must match this configuration.' : null,
      onClick: handleTribunal,
    },
  ];

  const showOnboarding = !runsLoading && runs.length === 0 && !activeRunRef;

  // ─── Render ────────────────────────────────────────────────────────────────

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-950 dark:text-slate-100">
      <AppNav activePage="site" />

      {/* Offline banner */}
      {!isOnline && (
        <div className="flex items-center justify-center gap-2 bg-amber-500 px-4 py-2 text-xs font-bold text-white">
          <WifiOff className="h-3.5 w-3.5" />
          You are offline — showing cached data
        </div>
      )}

      {/* ── Sticky context bar ──────────────────────────────────────────────── */}
      <div className="sticky top-14 z-40 border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur-sm">
        <div className="mx-auto flex w-full max-w-[1920px] items-center gap-3 px-4 py-2 sm:px-6">

          {/* Run selector */}
          <RunSwitcher
            runs={runs}
            activeRunRef={activeRunRef}
            onSelectRun={handleSelectRun}
            onRefresh={() => refreshSelectedRun()}
            loading={runsLoading || dashboardLoading || traceLoading || artifactsLoading || auditLoading}
          />

          {/* Inline readiness chips */}
          <div className="hidden items-center gap-1.5 lg:flex">
            <ReadinessChip label="Coordinates" ok={coordsValid}                   value={coordsValid ? 'Valid' : 'Required'}                                            icon="network" />
            <ReadinessChip label="Alignment"   ok={Boolean(dashboard && runAligned)} value={!dashboard ? 'No run' : runAligned ? 'Matched' : 'Different site'}        icon="shield" />
            <ReadinessChip
              label="Discovery"
              ok={Boolean(dashboard?.qualitySignals ? dashboard.qualitySignals.discoveryConfidence >= 0.5 : dashboard?.discovery.status)}
              value={dashboard?.qualitySignals ? `${Math.round(dashboard.qualitySignals.discoveryConfidence * 100)}%` : dashboard?.discovery.status || 'Pending'}
              icon="database"
            />
            <ReadinessChip label="Provider" ok={!String(providerStatus || '').toLowerCase().includes('error')} value={providerStatus || 'Checking'} icon="cpu" />
          </div>

          {/* Right: freshness + export */}
          <div className="ml-auto flex flex-shrink-0 items-center gap-2">
            {lastUpdatedAt && (
              <div className="hidden items-center gap-1.5 text-[10px] text-slate-400 dark:text-slate-500 sm:flex">
                <span>Updated {formatAgo(lastUpdatedAt)}</span>
                <button onClick={() => refreshSelectedRun()} className="rounded-md p-1 transition hover:text-slate-700 dark:hover:text-slate-300" title="Refresh">
                  <RefreshCw className="h-3 w-3" />
                </button>
              </div>
            )}
            {dashboard && activeRunRef && (
              <div className="relative" ref={exportMenuRef}>
                <button
                  onClick={() => setExportMenuOpen((o) => !o)}
                  disabled={exporting}
                  className="flex items-center gap-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-[10px] font-bold text-slate-600 dark:text-slate-400 shadow-sm transition hover:border-slate-300 dark:hover:border-slate-600 hover:text-slate-900 dark:hover:text-slate-200 disabled:opacity-50"
                >
                  <Download className="h-3 w-3" />
                  Export
                </button>
                {exportMenuOpen && (
                  <div className="absolute right-0 top-full z-50 mt-1 w-36 overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg">
                    <button onClick={handleExportJson} className="flex w-full items-center gap-2 px-3 py-2 text-[11px] text-slate-700 dark:text-slate-300 transition hover:bg-slate-50 dark:hover:bg-slate-800">
                      <FileJson className="h-3.5 w-3.5 text-sky-500" /> Export JSON
                    </button>
                    <button onClick={handleExportPdf} className="flex w-full items-center gap-2 px-3 py-2 text-[11px] text-slate-700 dark:text-slate-300 transition hover:bg-slate-50 dark:hover:bg-slate-800">
                      <FileText className="h-3.5 w-3.5 text-rose-500" /> Export PDF
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ── Main layout: left rail + canvas ────────────────────────────────── */}
      <div className="mx-auto flex w-full max-w-[1920px] items-start">

        {/* LEFT RAIL */}
        <aside className="hidden xl:flex xl:w-80 xl:flex-shrink-0 flex-col border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 sticky top-[104px] h-[calc(100vh-104px)] overflow-y-auto">
          <div className="flex flex-1 flex-col gap-0 p-4">

            {/* Site Configuration */}
            <div className="mb-4">
              <p className="mb-3 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Site Configuration</p>
              <SiteConfigFields
                scenarioCatalog={scenarioCatalog}
                scenarioId={scenarioId}
                setScenarioId={setScenarioId}
                mapsInput={mapsInput}
                setMapsInput={setMapsInput}
                onApplyCoordinates={handleApplyCoordinates}
                siteLat={siteLat}
                setSiteLat={setSiteLat}
                siteLon={siteLon}
                setSiteLon={setSiteLon}
                searchRadiusKm={searchRadiusKm}
                setSearchRadiusKm={setSearchRadiusKm}
                anchorLabel={anchorLabel}
                testingMode={testingMode}
                setTestingMode={setTestingMode}
              />
            </div>

            <div className="mb-4 border-t border-slate-100 dark:border-slate-800" />

            {/* Vertical workflow */}
            <div className="flex-1">
              <WorkflowRail
                actions={workflowActions}
                notice={notice || dashboardError}
                progress={trace?.progress ?? undefined}
                vertical
              />
            </div>

            {/* Verdict — pinned to bottom */}
            {hasTribunal && (
              <div className="mt-auto border-t border-slate-100 dark:border-slate-800 pt-4">
                <VerdictBlock
                  recommendation={dashboard?.tribunal.recommendation}
                  consensusReached={dashboard?.tribunal.consensusReached}
                />
              </div>
            )}
          </div>
        </aside>

        {/* MAIN CANVAS */}
        <main className="min-w-0 flex-1 space-y-6 p-4 pb-16 sm:p-5">

          {/* Mobile: Config + Workflow (xl hidden) */}
          <div className="xl:hidden">
            <button
              onClick={() => setMobileConfigOpen((o) => !o)}
              className="mb-3 flex w-full items-center justify-between rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-4 py-3 shadow-sm"
            >
              <div className="flex items-center gap-2.5">
                <Zap className="h-4 w-4 text-indigo-500" />
                <span className="text-xs font-black text-slate-900 dark:text-slate-100">Configuration &amp; Workflow</span>
              </div>
              {mobileConfigOpen
                ? <ChevronUp className="h-4 w-4 text-slate-400" />
                : <ChevronDown className="h-4 w-4 text-slate-400" />}
            </button>
            {mobileConfigOpen && (
              <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-4 shadow-sm">
                <SiteConfigFields
                  scenarioCatalog={scenarioCatalog}
                  scenarioId={scenarioId}
                  setScenarioId={setScenarioId}
                  mapsInput={mapsInput}
                  setMapsInput={setMapsInput}
                  onApplyCoordinates={handleApplyCoordinates}
                  siteLat={siteLat}
                  setSiteLat={setSiteLat}
                  siteLon={siteLon}
                  setSiteLon={setSiteLon}
                  searchRadiusKm={searchRadiusKm}
                  setSearchRadiusKm={setSearchRadiusKm}
                  anchorLabel={anchorLabel}
                  testingMode={testingMode}
                  setTestingMode={setTestingMode}
                />
                <div className="border-t border-slate-100 dark:border-slate-800 pt-4">
                  <WorkflowRail actions={workflowActions} notice={notice || dashboardError} progress={trace?.progress ?? undefined} />
                </div>
              </div>
            )}
          </div>

          {showOnboarding ? (
            <OnboardingGuide onScrollToConfig={() => setMobileConfigOpen(true)} />
          ) : (
            <>
              {/* ── SECTION 1: AI Discovery Field ─────────────────────────── */}
              <section>
                <SectionHeader
                  label="AI Discovery Field"
                  badge={candidates.length > 0 ? `${candidates.length} candidate${candidates.length !== 1 ? 's' : ''}` : undefined}
                  badgeColor="sky"
                />
                <div className="relative overflow-hidden rounded-2xl border border-slate-200 dark:border-slate-700 shadow-sm">
                  {/* Map */}
                  <div className="relative h-[580px]">
                    <div className="absolute right-4 top-4 z-10 flex items-center gap-2">
                      <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white/90 dark:bg-slate-900/90 p-1.5 shadow-sm backdrop-blur">
                        <LayerToggle />
                      </div>
                      <div className="hidden rounded-xl border border-slate-200 dark:border-slate-700 bg-white/90 dark:bg-slate-900/90 px-3 py-2 text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-400 shadow-sm backdrop-blur sm:flex">
                        <Layers3 className="mr-1.5 h-3.5 w-3.5" />
                        Spatial Map
                      </div>
                    </div>
                    <SafeCockpitMap className="h-full w-full" />

                    {!activeRunRef && (
                      <div className="absolute inset-0 flex items-end justify-center pb-8 sm:items-center sm:pb-0">
                        <div className="mx-4 max-w-sm rounded-2xl border border-slate-200 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 p-6 text-center shadow-xl backdrop-blur">
                          <MapPinned className="mx-auto mb-3 h-8 w-8 text-slate-300 dark:text-slate-600" />
                          <p className="font-black text-slate-900 dark:text-slate-100">Set coordinates and start AI Discovery</p>
                          <p className="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">
                            Configure your site in the left panel, then run the Workflow steps above.
                          </p>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Floating candidate panel */}
                  {(hasCandidates || dashboardLoading) && (
                    <div className="absolute bottom-3 left-3 top-3 z-10 w-[360px]">
                      <div className="h-full overflow-hidden rounded-xl border border-slate-200/80 dark:border-slate-700/80 bg-white/95 dark:bg-slate-900/95 shadow-xl backdrop-blur-sm">
                        <DiscoveryPanel
                          candidates={candidates}
                          activeRunRef={activeRunRef}
                          loading={dashboardLoading}
                          anchorLat={dashboard?.map?.anchor?.snappedLat ?? numericLat}
                          anchorLon={dashboard?.map?.anchor?.snappedLon ?? numericLon}
                          onReview={handleReview}
                          onSelectCandidate={selectNode}
                        />
                      </div>
                    </div>
                  )}
                </div>
              </section>

              {/* ── SECTION 2: Economic Model ─────────────────────────────── */}
              {hasBusinessCase && (
                <section>
                  <SectionHeader label="Economic Model" badge="Optimization complete" badgeColor="emerald" />

                  {/* KPI heroes */}
                  <div className="mb-5 grid gap-4 sm:grid-cols-3">
                    <KPIHero
                      label="Net Present Value"
                      value={fmtKPI(bizSummary?.npv_eur_fmt ?? bizSummary?.npv_eur)}
                      sublabel="EUR discounted cashflow"
                      color="emerald"
                      icon={<TrendingUp className="h-5 w-5" />}
                    />
                    <KPIHero
                      label="Return on Investment"
                      value={(() => {
                        const v = bizSummary?.post_tax_roi_pct_fmt ?? bizSummary?.post_tax_roi_pct;
                        if (typeof v === 'string' && v.trim()) return v;
                        const n = Number(v);
                        return Number.isFinite(n) ? `${n.toFixed(1)}%` : 'Pending';
                      })()}
                      sublabel="Post-tax IRR"
                      color="sky"
                      icon={<TrendingUp className="h-5 w-5" />}
                    />
                    <KPIHero
                      label="Payback Period"
                      value={(() => {
                        const v = bizSummary?.payback_years_fmt ?? bizSummary?.payback_years;
                        if (typeof v === 'string' && v.trim()) return v;
                        const n = Number(v);
                        return Number.isFinite(n) ? `${n.toFixed(1)} yr` : 'Pending';
                      })()}
                      sublabel="Capital recovery"
                      color="violet"
                      icon={<TrendingUp className="h-5 w-5" />}
                    />
                  </div>

                  {/* Charts + facility strategy */}
                  <OptimizationPanel dashboard={dashboard} whatIfResult={whatIfResult} hideKPIs />

                  {/* What-If */}
                  <div className="mt-4">
                    <WhatIfPanel
                      disabledReason={!activeRunRef ? 'Select a run first.' : !hasBusinessCase ? 'Optimization output is required.' : null}
                      loading={whatIfLoading}
                      onRun={handleWhatIf}
                    />
                  </div>
                </section>
              )}

              {/* ── SECTION 3: Investment Tribunal ────────────────────────── */}
              {hasTribunal && (
                <section>
                  <SectionHeader label="Investment Tribunal" badge={dashboard?.tribunal.recommendation || undefined} badgeColor={
                    dashboard?.tribunal.recommendation === 'PROCEED'     ? 'emerald' :
                    dashboard?.tribunal.recommendation === 'HALT'        ? 'rose' :
                    dashboard?.tribunal.recommendation === 'CONDITIONAL' ? 'amber' : 'slate'
                  } />
                  <TribunalDecisionPanel dashboard={dashboard} />
                </section>
              )}

              {/* ── SECTION 4: Execution Log ──────────────────────────────── */}
              <section>
                <SectionHeader
                  label="Execution Log"
                  badge={activeJobId ? 'Live' : phase !== 'idle' ? phase : (trace?.stages ?? dashboard?.runTrace?.stages ?? []).length > 0 ? `${(trace?.stages ?? dashboard?.runTrace?.stages ?? []).length} stages` : undefined}
                  badgeColor={activeJobId || phase !== 'idle' ? 'sky' : 'slate'}
                />
                <AgenticTracePanel
                  trace={trace}
                  events={jobEvents}
                  audit={audit}
                  dashboard={dashboard}
                  loading={traceLoading || auditLoading}
                  phase={phase}
                />
              </section>

              {/* ── SECTION 5: Investment Memo ───────────────────────────── */}
              {hasMemo && (
                <section>
                  <SectionHeader label="Investment Memo" />
                  <InvestmentMemoPanel dashboard={dashboard} />
                </section>
              )}

              {/* ── SECTION 6: Run Artifacts (collapsible) ────────────────── */}
              <section>
                <button
                  onClick={toggleArtifacts}
                  className="mb-3 flex w-full items-center gap-2 text-left"
                >
                  <span className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Run Artifacts</span>
                  <span className="flex-1 border-t border-slate-200 dark:border-slate-700" />
                  {artifactsOpen
                    ? <ChevronUp className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" />
                    : <ChevronDown className="h-3.5 w-3.5 text-slate-400 dark:text-slate-500" />}
                </button>
                {artifactsOpen && (
                  <ArtifactInspector dashboard={dashboard} artifacts={artifacts} loading={artifactsLoading} />
                )}
              </section>
            </>
          )}
        </main>
      </div>
    </div>
  );
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function SectionHeader({ label, badge, badgeColor = 'slate' }: { label: string; badge?: string; badgeColor?: string }) {
  const badgeClasses: Record<string, string> = {
    emerald: 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400',
    sky:     'bg-sky-50 dark:bg-sky-900/20 text-sky-700 dark:text-sky-400',
    rose:    'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400',
    amber:   'bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400',
    violet:  'bg-violet-50 dark:bg-violet-900/20 text-violet-700 dark:text-violet-400',
    slate:   'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400',
  };
  return (
    <div className="mb-3 flex items-center gap-3">
      <h2 className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</h2>
      {badge && (
        <span className={cn('rounded-full px-2 py-0.5 text-[9px] font-black uppercase tracking-widest', badgeClasses[badgeColor] ?? badgeClasses.slate)}>
          {badge}
        </span>
      )}
      <span className="flex-1 border-t border-slate-200 dark:border-slate-700" />
    </div>
  );
}

function KPIHero({ label, value, sublabel, color, icon }: { label: string; value: string; sublabel: string; color: string; icon: React.ReactNode }) {
  const colors: Record<string, { border: string; bg: string; iconBg: string; iconText: string; value: string }> = {
    emerald: { border: 'border-emerald-200 dark:border-emerald-800/30', bg: 'bg-emerald-50/50 dark:bg-emerald-900/10', iconBg: 'bg-emerald-100 dark:bg-emerald-900/40', iconText: 'text-emerald-600 dark:text-emerald-400', value: 'text-emerald-900 dark:text-emerald-100' },
    sky:     { border: 'border-sky-200 dark:border-sky-800/30',         bg: 'bg-sky-50/50 dark:bg-sky-900/10',         iconBg: 'bg-sky-100 dark:bg-sky-900/40',         iconText: 'text-sky-600 dark:text-sky-400',         value: 'text-sky-900 dark:text-sky-100' },
    violet:  { border: 'border-violet-200 dark:border-violet-800/30',   bg: 'bg-violet-50/50 dark:bg-violet-900/10',   iconBg: 'bg-violet-100 dark:bg-violet-900/40',   iconText: 'text-violet-600 dark:text-violet-400',   value: 'text-violet-900 dark:text-violet-100' },
  };
  const c = colors[color] ?? colors.emerald;
  return (
    <div className={cn('rounded-2xl border p-5', c.border, c.bg)}>
      <div className="mb-4 flex items-center justify-between">
        <p className="text-[10px] font-black uppercase tracking-widest text-slate-500 dark:text-slate-400">{label}</p>
        <div className={cn('flex h-8 w-8 items-center justify-center rounded-xl', c.iconBg, c.iconText)}>{icon}</div>
      </div>
      <p className={cn('text-3xl font-black tracking-tight', c.value)}>{value}</p>
      <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">{sublabel}</p>
    </div>
  );
}

function ReadinessChip({ label, ok, value, icon }: { label: string; ok: boolean; value: string; icon: string }) {
  const IconComp = icon === 'network' ? Network : icon === 'shield' ? Shield : icon === 'database' ? Database : Cpu;
  return (
    <div className={cn(
      'flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-bold',
      ok
        ? 'border-emerald-200 dark:border-emerald-800/30 bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400'
        : 'border-amber-200 dark:border-amber-800/30 bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400',
    )}>
      {ok
        ? <CheckCircle2 className="h-3 w-3" />
        : <AlertTriangle className="h-3 w-3" />}
      <span className="hidden xl:inline">{label} · </span>
      <span>{value}</span>
      <IconComp className="ml-0.5 h-3 w-3 opacity-60" />
    </div>
  );
}

function VerdictBlock({ recommendation, consensusReached }: { recommendation?: string | null; consensusReached?: boolean | null }) {
  const cfg = recommendation === 'PROCEED'
    ? { bg: 'bg-emerald-500', label: 'PROCEED', desc: 'Investment recommended' }
    : recommendation === 'HALT'
    ? { bg: 'bg-rose-500', label: 'HALT', desc: 'Not recommended' }
    : { bg: 'bg-amber-500', label: recommendation || 'PENDING', desc: 'Conditional' };
  return (
    <div>
      <p className="mb-2 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Investment Verdict</p>
      <div className="rounded-2xl border border-slate-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-800 p-3">
        <div className="flex items-center gap-2">
          <span className={cn('rounded-full px-2.5 py-1 text-xs font-black uppercase tracking-widest text-white', cfg.bg)}>
            {cfg.label}
          </span>
          {consensusReached && (
            <span className="rounded-full bg-emerald-50 dark:bg-emerald-900/20 px-2 py-0.5 text-[9px] font-bold text-emerald-700 dark:text-emerald-400">
              Consensus
            </span>
          )}
        </div>
        <p className="mt-2 text-[11px] text-slate-500 dark:text-slate-400">{cfg.desc}</p>
      </div>
    </div>
  );
}

// ─── Site Config Fields ───────────────────────────────────────────────────────

function SiteConfigFields({
  scenarioCatalog, scenarioId, setScenarioId,
  mapsInput, setMapsInput, onApplyCoordinates,
  siteLat, setSiteLat, siteLon, setSiteLon,
  searchRadiusKm, setSearchRadiusKm,
  anchorLabel, testingMode, setTestingMode,
}: {
  scenarioCatalog: ScenarioCatalogResponse | null;
  scenarioId: string; setScenarioId: (v: string) => void;
  mapsInput: string; setMapsInput: (v: string) => void; onApplyCoordinates: () => void;
  siteLat: string; setSiteLat: (v: string) => void;
  siteLon: string; setSiteLon: (v: string) => void;
  searchRadiusKm: string; setSearchRadiusKm: (v: string) => void;
  anchorLabel: string; testingMode: boolean; setTestingMode: (v: boolean) => void;
}) {
  const inputCls = "mt-1 h-9 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 text-sm font-semibold text-slate-900 dark:text-slate-100 outline-none transition focus:border-slate-400 dark:focus:border-slate-500";

  return (
    <div className="space-y-3">
      {/* Scenario */}
      <label className="block">
        <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Scenario</span>
        <select
          value={scenarioId}
          onChange={(e) => setScenarioId(e.target.value)}
          className={inputCls + " cursor-pointer"}
        >
          {scenarioCatalog?.scenarios.map((s) => (
            <option key={s.scenarioId} value={s.scenarioId}>{s.label}</option>
          )) ?? <option value={scenarioId}>{scenarioId}</option>}
        </select>
      </label>

      {/* Maps URL */}
      <label className="block">
        <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Google Maps URL or Lat, Lon</span>
        <div className="mt-1 flex gap-1.5">
          <input
            value={mapsInput}
            onChange={(e) => setMapsInput(e.target.value)}
            placeholder="Paste a Maps link or enter lat,lon"
            className="h-9 min-w-0 flex-1 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 text-sm text-slate-900 dark:text-slate-100 outline-none transition focus:border-slate-400"
            onKeyDown={(e) => e.key === 'Enter' && onApplyCoordinates()}
          />
          <button
            onClick={onApplyCoordinates}
            className="flex-shrink-0 rounded-xl bg-slate-900 dark:bg-slate-700 px-3 text-[10px] font-black uppercase tracking-widest text-white transition hover:bg-slate-800 dark:hover:bg-slate-600"
          >
            Apply
          </button>
        </div>
      </label>

      {/* Lat / Lon */}
      <div className="grid grid-cols-2 gap-2">
        <label className="block">
          <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Latitude</span>
          <input value={siteLat} onChange={(e) => setSiteLat(e.target.value)} className={inputCls} />
        </label>
        <label className="block">
          <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Longitude</span>
          <input value={siteLon} onChange={(e) => setSiteLon(e.target.value)} className={inputCls} />
        </label>
      </div>

      {/* Radius */}
      <label className="block">
        <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Search Radius km</span>
        <input value={searchRadiusKm} onChange={(e) => setSearchRadiusKm(e.target.value)} type="number" min="1" max="250" className={inputCls} />
      </label>

      {/* Active anchor */}
      <div className="flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-900 dark:bg-slate-800 px-3 py-2">
        <MapPinned className="h-3.5 w-3.5 flex-shrink-0 text-sky-400" />
        <p className="min-w-0 truncate text-[11px] font-bold text-white">{anchorLabel}</p>
      </div>

      {/* Zero-cost mode */}
      <label className="flex cursor-pointer items-center gap-2.5">
        <button
          type="button"
          role="switch"
          aria-checked={testingMode}
          onClick={() => setTestingMode(!testingMode)}
          className={cn(
            'relative h-5 w-9 flex-shrink-0 rounded-full transition-colors',
            testingMode ? 'bg-amber-500' : 'bg-slate-200 dark:bg-slate-700',
          )}
        >
          <span className={cn(
            'absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform',
            testingMode ? 'translate-x-4' : 'translate-x-0.5',
          )} />
        </button>
        <div>
          <span className="text-xs font-bold text-slate-700 dark:text-slate-300">Zero-Cost Mode</span>
          <p className="text-[9px] text-slate-400 dark:text-slate-500">Ollama · Overpass · local fallback</p>
        </div>
      </label>
    </div>
  );
}
