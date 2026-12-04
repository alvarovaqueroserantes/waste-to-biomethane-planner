'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  ArrowRight,
  Bot,
  CheckCircle2,
  Compass,
  Database,
  Factory,
  History,
  MapPin,
  Network,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { AppNav } from '@/components/nav/AppNav';
import { StatusBadge, type StatusVariant } from '@/components/platform/StatusBadge';
import { getLlmStatus, type LlmStatus } from '@/lib/api/providers';
import { getScenarios } from '@/lib/api/site';
import type { ScenarioCatalogResponse } from '@/lib/defaultScenario';
import { useRunCatalog } from '@/hooks/useRunCatalog';
import { useDashboardStore } from '@/store/useDashboardStore';

function fmtDate(iso?: string | null): string {
  if (!iso) return 'No timestamp';
  try {
    return new Date(iso).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
  } catch {
    return iso;
  }
}

function statusVariant(status?: string | null): StatusVariant {
  const normalized = String(status ?? '').toLowerCase();
  if (['completed', 'ok', 'ready'].includes(normalized)) return 'ok';
  if (['running', 'in_progress', 'queued'].includes(normalized)) return 'running';
  if (['failed', 'error'].includes(normalized)) return 'error';
  if (['degraded', 'warning'].includes(normalized)) return 'warning';
  return 'idle';
}

export default function HomePage() {
  const activeRunRef = useDashboardStore((state) => state.activeRunRef);
  const setActiveRunRef = useDashboardStore((state) => state.setActiveRunRef);
  const { runs, loading: runsLoading, refresh } = useRunCatalog();
  const [llmStatus, setLlmStatus] = useState<LlmStatus | null>(null);
  const [scenarioCatalog, setScenarioCatalog] = useState<ScenarioCatalogResponse | null>(null);

  useEffect(() => {
    getLlmStatus().then(setLlmStatus).catch(() => setLlmStatus({ providerLabel: 'Provider error', status: 'error', statusLabel: 'Error', message: 'Provider readiness could not be loaded.' }));
    getScenarios().then(setScenarioCatalog).catch(() => undefined);
  }, []);

  const activeRun = useMemo(
    () => runs.find((run) => run.runRef === activeRunRef) ?? runs.find((run) => run.isLatest) ?? runs[0] ?? null,
    [activeRunRef, runs],
  );
  const runningRuns = runs.filter((run) => ['running', 'in_progress', 'queued'].includes(run.status));
  const completedRuns = runs.filter((run) => run.status === 'completed');
  const hasMacroScenario = Boolean(scenarioCatalog?.scenarios.some((scenario) => scenario.mode === 'macro_discovery' || scenario.scenarioId.includes('macro')));

  return (
    <div className="min-h-screen bg-slate-50 text-slate-950">
      <AppNav activePage="home" />
      <main className="mx-auto flex w-full max-w-7xl flex-col gap-8 px-4 py-8 sm:px-6">
        <section className="grid gap-6 lg:grid-cols-[1fr_380px]">
          <div className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm">
            <div className="mb-5 flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-900 text-white">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Biomethane Planner OS</p>
                <h1 className="text-2xl font-black tracking-tight text-slate-950">Industrial AI command portrait</h1>
              </div>
            </div>
            <p className="max-w-3xl text-sm leading-7 text-slate-600">
              AI-powered fixed-plant and regional intelligence for discovering industrial feedstock sources,
              staging external evidence, optimizing hub-and-satellite biomethane networks, and producing
              agentic investment recommendations with traceable artifacts.
            </p>
            <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Capability icon={<Compass className="h-4 w-4" />} label="Discovery" value="SiteScout + maps" />
              <Capability icon={<Network className="h-4 w-4" />} label="Optimization" value="TDA · GATv2 · ALNS" />
              <Capability icon={<Bot className="h-4 w-4" />} label="Agents" value="LangGraph tribunal" />
              <Capability icon={<Database className="h-4 w-4" />} label="Artifacts" value="Run-native evidence" />
            </div>
          </div>

          <aside className="rounded-3xl border border-slate-200 bg-slate-950 p-6 text-white shadow-sm">
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Active Run</p>
            {activeRun ? (
              <div className="mt-4 space-y-4">
                <div>
                  <p className="font-mono text-sm font-black">{activeRun.runRef}</p>
                  <p className="mt-1 text-xs text-slate-400">{activeRun.anchorLabel || activeRun.mode || 'Run context'}</p>
                </div>
                <div className="flex items-center justify-between gap-3 rounded-2xl bg-white/5 px-4 py-3">
                  <span className="text-xs text-slate-400">Status</span>
                  <StatusBadge variant={statusVariant(activeRun.status)} label={activeRun.status.replace(/_/g, ' ')} />
                </div>
                <div className="rounded-2xl bg-white/5 px-4 py-3">
                  <p className="text-[10px] font-black uppercase tracking-widest text-slate-500">Created</p>
                  <p className="mt-1 text-xs font-semibold text-slate-200">{fmtDate(activeRun.createdAt)}</p>
                </div>
                <div className="flex gap-2">
                  <Link
                    href="/site"
                    onClick={() => setActiveRunRef(activeRun.runRef)}
                    className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-white px-4 py-3 text-xs font-black uppercase tracking-widest text-slate-950 transition hover:bg-slate-100"
                  >
                    Decision Room
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                  <Link
                    href="/runs"
                    className="inline-flex items-center justify-center rounded-xl border border-white/10 px-4 py-3 text-slate-300 transition hover:bg-white/10"
                    title="Open run history"
                  >
                    <History className="h-4 w-4" />
                  </Link>
                </div>
              </div>
            ) : (
              <div className="mt-4 rounded-2xl border border-dashed border-white/10 px-4 py-8 text-center text-sm text-slate-400">
                No run selected. Start with Fixed Plant Analysis.
              </div>
            )}
          </aside>
        </section>

        <section className="grid gap-4 md:grid-cols-2">
          <WorkflowEntry
            icon={<Factory className="h-5 w-5" />}
            title="Fixed Plant Analysis"
            badge="Primary workflow"
            description="Provide a plant coordinate, discover surrounding resources, review candidates, run optimizer math, and trigger the AI Tribunal."
            href="/site"
            enabled
          />
          <WorkflowEntry
            icon={<MapPin className="h-5 w-5" />}
            title="Region-Based Discovery"
            badge={hasMacroScenario ? 'Available' : 'Beta surface'}
            description="Represented as a future-ready regional intelligence mode. It becomes directly launchable when macro scenarios are exposed by the backend catalog."
            href={hasMacroScenario ? '/site' : '/runs'}
            enabled={hasMacroScenario}
          />
        </section>

        <section className="grid gap-4 lg:grid-cols-4">
          <HealthCard title="Run Inventory" value={runsLoading ? 'Loading' : `${runs.length} total`} detail={`${completedRuns.length} completed · ${runningRuns.length} active`} status={runs.length > 0 ? 'ok' : 'idle'} />
          <HealthCard title="Provider Readiness" value={llmStatus?.providerLabel || 'Checking'} detail={llmStatus?.message || 'Claude/Ollama/OpenAI status'} status={llmStatus?.status || 'pending'} />
          <HealthCard title="API Surface" value="FastAPI + BFF" detail="Runs, jobs, artifacts, trace, what-if, semantic audit" status="ok" />
          <HealthCard title="Run Monitor" value="/runs" detail="Detailed table, stage traces, embedded logs" status="ok" />
        </section>

        <section className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Recent Runs</p>
              <p className="mt-1 text-sm font-black text-slate-900">Select a run to open it in the Decision Room</p>
            </div>
            <button onClick={() => refresh()} className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-black uppercase tracking-widest text-slate-600 transition hover:bg-slate-50">
              Refresh
            </button>
          </div>
          {runs.length > 0 ? (
            <div className="grid gap-2 md:grid-cols-2">
              {runs.slice(0, 6).map((run) => (
                <Link
                  key={run.runRef}
                  href="/site"
                  onClick={() => setActiveRunRef(run.runRef)}
                  className="flex items-center justify-between gap-3 rounded-2xl border border-slate-100 bg-slate-50 px-4 py-3 transition hover:border-slate-300 hover:bg-white"
                >
                  <div className="min-w-0">
                    <p className="truncate font-mono text-xs font-black text-slate-900">{run.runRef}</p>
                    <p className="mt-0.5 truncate text-[11px] text-slate-500">{run.anchorLabel || run.mode || fmtDate(run.createdAt)}</p>
                  </div>
                  <StatusBadge variant={statusVariant(run.status)} label={run.status.replace(/_/g, ' ')} />
                </Link>
              ))}
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-center text-sm text-slate-400">
              No run history yet. The Decision Room will create the first draft discovery run.
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

function Capability({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-slate-100 bg-slate-50 px-4 py-3">
      <div className="mb-2 text-slate-400">{icon}</div>
      <p className="text-[9px] font-black uppercase tracking-widest text-slate-400">{label}</p>
      <p className="mt-1 text-xs font-bold text-slate-900">{value}</p>
    </div>
  );
}

function WorkflowEntry({ icon, title, badge, description, href, enabled }: { icon: React.ReactNode; title: string; badge: string; description: string; href: string; enabled: boolean }) {
  return (
    <Link
      href={href}
      className={`group rounded-3xl border bg-white p-6 shadow-sm transition ${enabled ? 'border-slate-200 hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-md' : 'border-dashed border-slate-200 opacity-80'}`}
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-900 text-white">{icon}</div>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-[10px] font-black uppercase tracking-widest text-slate-500">{badge}</span>
      </div>
      <h2 className="mt-5 text-lg font-black tracking-tight text-slate-950">{title}</h2>
      <p className="mt-2 text-sm leading-6 text-slate-600">{description}</p>
      <div className="mt-5 inline-flex items-center gap-2 text-xs font-black uppercase tracking-widest text-slate-900">
        {enabled ? 'Open workflow' : 'Inspect platform state'}
        <ArrowRight className="h-3.5 w-3.5 transition group-hover:translate-x-1" />
      </div>
    </Link>
  );
}

function HealthCard({ title, value, detail, status }: { title: string; value: string; detail: string; status: StatusVariant }) {
  const Icon = status === 'ok' ? CheckCircle2 : status === 'running' ? Activity : status === 'error' ? ShieldCheck : Database;
  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex items-center justify-between">
        <Icon className="h-4 w-4 text-slate-400" />
        <StatusBadge variant={status} label={status} />
      </div>
      <p className="text-sm font-black text-slate-900">{value}</p>
      <p className="mt-1 text-[10px] font-black uppercase tracking-widest text-slate-400">{title}</p>
      <p className="mt-3 text-xs leading-5 text-slate-500">{detail}</p>
    </div>
  );
}
