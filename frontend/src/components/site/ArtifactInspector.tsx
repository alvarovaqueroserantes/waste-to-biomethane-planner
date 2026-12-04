'use client';

import { CheckCircle2, Database, FileCode, ShieldAlert } from 'lucide-react';
import type { ArtifactCatalogItem } from '@/lib/api/site';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { cn } from '@/lib/utils';

export function ArtifactInspector({
  dashboard,
  artifacts,
  loading,
}: {
  dashboard: SiteDashboardResponse | null;
  artifacts: ArtifactCatalogItem[];
  loading?: boolean;
}) {
  const providerHealth = dashboard?.discovery.providerHealth || dashboard?.provenance.providerHealth || dashboard?.providers || [];
  const degradations = dashboard?.provenance.knownDegradations ?? [];
  const graphPreflight = (dashboard?.discovery.graphPreflight || dashboard?.provenance.graphPreflight || {}) as Record<string, unknown>;
  const artifactList = (artifacts.length ? artifacts : dashboard?.provenance.artifacts ?? []) as ArtifactCatalogItem[];

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-sm dark:shadow-slate-900/50">
      <div className="border-b border-slate-100 dark:border-slate-700 px-5 py-4">
        <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Artifact + Provenance Inspector</p>
        <p className="mt-1 text-xs font-semibold text-slate-700 dark:text-slate-300">{loading ? 'Loading run artifacts' : `${artifacts.length || dashboard?.provenance.artifacts?.length || 0} artifacts registered`}</p>
      </div>
      <div className="grid gap-5 p-5 lg:grid-cols-[1fr_360px]">
        <div>
          <p className="mb-3 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Artifact Catalog</p>
          <div className="grid max-h-80 gap-2 overflow-auto pr-1 md:grid-cols-2">
            {artifactList.length > 0 ? (
              artifactList.map((artifact, index) => (
                <div key={`${artifact.artifactId || artifact.path || index}`} className="flex items-center gap-3 rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2.5">
                  <FileCode className="h-4 w-4 shrink-0 text-slate-400 dark:text-slate-500" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[11px] font-bold text-slate-900 dark:text-slate-100">{artifact.artifactId || artifact.path || artifact.uri || 'artifact'}</p>
                    <p className="truncate text-[10px] text-slate-400 dark:text-slate-500">{artifact.mediaType || artifact.path || artifact.uri || 'local run artifact'}</p>
                  </div>
                  {artifact.exists !== false && <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />}
                </div>
              ))
            ) : (
              <div className="col-span-full rounded-2xl border border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-4 py-8 text-center text-xs text-slate-400 dark:text-slate-500">
                No artifact catalog is available for the selected run yet.
              </div>
            )}
          </div>
        </div>

        <aside className="space-y-3">
          <InfoCard
            icon={<Database className="h-4 w-4" />}
            label="Maps Provider"
            value={dashboard?.provenance.externalMapsProvider || String(dashboard?.discovery.provider?.provider || 'Pending')}
            detail={dashboard?.provenance.inventoryFallbackUsed ? 'Inventory fallback used' : 'External discovery preferred'}
          />
          <InfoCard
            icon={<ShieldAlert className="h-4 w-4" />}
            label="Graph Preflight"
            value={String(graphPreflight.expectedBackend || graphPreflight.status || 'Pending')}
            detail={String(graphPreflight.reason || graphPreflight.fallbackBackend || 'No fallback reason recorded')}
          />
          {providerHealth.length > 0 && (
            <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4">
              <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Provider Health</p>
              <div className="mt-3 space-y-2">
                {providerHealth.map((provider) => (
                  <div key={provider.provider} className="flex items-center justify-between gap-3 rounded-xl bg-white dark:bg-slate-900 px-3 py-2">
                    <div className="min-w-0">
                      <p className="truncate text-[11px] font-bold text-slate-900 dark:text-slate-100">{provider.provider}</p>
                      <p className="truncate text-[10px] text-slate-400 dark:text-slate-500">{provider.message}</p>
                    </div>
                    <span className={cn(
                      'rounded-full px-2 py-1 text-[9px] font-black uppercase tracking-widest',
                      provider.status === 'ready' || provider.status === 'ok' ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-400' :
                      provider.status === 'degraded' || provider.status === 'warning' ? 'bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400' :
                      provider.status === 'error' ? 'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-400' : 'bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-400',
                    )}>
                      {provider.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
          {degradations.length > 0 && (
            <div className="rounded-2xl border border-amber-100 dark:border-amber-800/30 bg-amber-50 dark:bg-amber-900/20 p-4">
              <p className="text-[10px] font-black uppercase tracking-widest text-amber-700 dark:text-amber-400">Known Degradations</p>
              <ul className="mt-3 space-y-1 text-xs leading-5 text-amber-800 dark:text-amber-400">
                {degradations.map((item) => <li key={item}>{item}</li>)}
              </ul>
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}

function InfoCard({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string; detail: string }) {
  return (
    <div className="rounded-2xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-4">
      <div className="flex items-center justify-between">
        <span className="text-slate-400 dark:text-slate-500">{icon}</span>
        <p className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</p>
      </div>
      <p className="mt-3 text-sm font-black text-slate-900 dark:text-slate-100">{value}</p>
      <p className="mt-1 text-xs leading-5 text-slate-500 dark:text-slate-400">{detail}</p>
    </div>
  );
}
