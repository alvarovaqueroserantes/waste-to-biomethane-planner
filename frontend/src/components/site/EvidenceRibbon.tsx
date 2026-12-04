'use client';

import { 
  Database, 
  Fingerprint, 
  Clock, 
  History, 
  CheckCircle2, 
  FileCode,
  MapPin,
  type LucideIcon,
} from 'lucide-react';
import type { DiscoveryCandidate } from '@/types/dashboard';
import type { QualitySignals } from '@/types/dashboard';
import { cn } from '@/lib/utils';

interface Artifact {
  artifactId?: string;
  path?: string;
  exists?: boolean;
}

interface EvidenceRibbonProps {
  runRef?: string | null;
  provider?: string;
  confidence?: number;
  qualitySignals?: QualitySignals;
  timestamp?: string;
  artifacts: Artifact[];
  providerHealth?: Array<{ provider: string; configured: boolean; status: string; message: string }>;
  graphPreflight?: {
    status?: string | null;
    expectedBackend?: string | null;
    fallbackBackend?: string | null;
    reason?: string | null;
    cacheReusePossible?: boolean | null;
  } | null;
  candidates?: DiscoveryCandidate[];
  onSelectCandidate?: (candidateId: string) => void;
  activeRunRef?: string | null;
  onSelectRun: (ref: string) => void;
  runs: Array<{ runRef: string, status: string, createdAt: string }>;
}

export function EvidenceRibbon({ 
  provider, 
  confidence, 
  qualitySignals,
  timestamp, 
  artifacts,
  providerHealth = [],
  graphPreflight,
  candidates = [],
  onSelectCandidate,
  activeRunRef,
  onSelectRun,
  runs
}: EvidenceRibbonProps) {
  return (
    <div className="flex flex-col h-full gap-6">
      {/* Active Run Provenance */}
      <div className="rounded-[32px] border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-3 mb-6">
           <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
             <Fingerprint className="h-5 w-5" />
           </div>
           <div>
             <h2 className="text-sm font-black uppercase tracking-widest text-slate-900">Provenance</h2>
             <p className="text-[10px] font-bold text-slate-400">Data Integrity Check</p>
           </div>
        </div>

        <div className="space-y-4">
           <ProvenanceItem 
              icon={Database} 
              label="Primary Sourcing" 
              value={provider || 'Calculating...'} 
           />
           <ProvenanceItem 
              icon={CheckCircle2} 
              label="Discovery Confidence" 
              value={qualitySignals ? `${(qualitySignals.discoveryConfidence * 100).toFixed(0)}%` : confidence ? `${(confidence * 100).toFixed(1)}%` : 'Pending'} 
           />
           <ProvenanceItem 
              icon={Clock} 
              label="Executed At" 
              value={timestamp ? new Date(timestamp).toLocaleTimeString() : 'N/A'} 
           />
        </div>

        <div className="mt-6 rounded-2xl border border-slate-100 bg-slate-50/70 p-4">
          {qualitySignals && (
            <div className="mb-4 grid grid-cols-2 gap-2">
              <QualityChip label="Execution" value={qualitySignals.executionStatus} />
              <QualityChip label="Result quality" value={qualitySignals.resultQualityStatus} />
              <QualityChip label="Financial" value={`${(qualitySignals.financialAssumptionConfidence * 100).toFixed(0)}%`} />
              <QualityChip label="Spatial graph" value={`${(qualitySignals.spatialGraphConfidence * 100).toFixed(0)}%`} />
            </div>
          )}
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-3">Resilience</p>
          <div className="space-y-3 text-[11px]">
            <div className="flex items-start justify-between gap-4">
              <span className="text-slate-500">Topology preflight</span>
              <span className="font-semibold text-slate-900 text-right">
                {graphPreflight?.expectedBackend || 'Pending'}
              </span>
            </div>
            <div className="flex items-start justify-between gap-4">
              <span className="text-slate-500">Fallback backend</span>
              <span className="font-semibold text-slate-900 text-right">
                {graphPreflight?.fallbackBackend || 'None'}
              </span>
            </div>
            <div className="flex items-start justify-between gap-4">
              <span className="text-slate-500">Cache reuse</span>
              <span className="font-semibold text-slate-900 text-right">
                {graphPreflight?.cacheReusePossible ? 'Available' : 'No cache hit'}
              </span>
            </div>
            <p className="text-slate-400 leading-5">
              {graphPreflight?.reason || 'Run preflight metadata will appear before the pipeline starts.'}
            </p>
          </div>
          {providerHealth.length > 0 && (
            <div className="mt-4 grid gap-2">
              {providerHealth.map((providerItem) => (
                <div key={providerItem.provider} className="flex items-center justify-between gap-3 rounded-xl bg-white px-3 py-2">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900">{providerItem.provider}</p>
                    <p className="truncate text-[10px] text-slate-400">{providerItem.message}</p>
                  </div>
                  <span className={cn(
                    "rounded-full px-2 py-1 text-[10px] font-black uppercase tracking-widest",
                    providerItem.status === 'ready' ? 'bg-emerald-50 text-emerald-700' :
                    providerItem.status === 'degraded' ? 'bg-amber-50 text-amber-700' :
                    providerItem.status === 'error' ? 'bg-rose-50 text-rose-700' :
                    'bg-slate-100 text-slate-600'
                  )}>
                    {providerItem.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="mt-6">
          <div className="flex items-center justify-between gap-3 mb-3">
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Discovery Queue</p>
            <span className="text-[10px] font-semibold text-slate-500">{candidates.length} staged</span>
          </div>
          <div className="space-y-2 max-h-64 overflow-auto pr-1">
            {candidates.length > 0 ? candidates.slice(0, 8).map((candidate) => (
              <button
                key={candidate.candidateId}
                onClick={() => onSelectCandidate?.(candidate.candidateId)}
                className="w-full rounded-2xl border border-slate-100 bg-white px-3 py-3 text-left transition hover:border-slate-300 hover:bg-slate-50"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-[11px] font-bold text-slate-900">{candidate.companyName}</p>
                    <p className="mt-0.5 text-[10px] text-slate-500">{candidate.locationLabel}</p>
                  </div>
                  <span className={cn(
                    "rounded-full px-2 py-1 text-[9px] font-black uppercase tracking-widest",
                    candidate.approvalState === 'approved' ? 'bg-emerald-50 text-emerald-700' :
                    candidate.approvalState === 'rejected' ? 'bg-rose-50 text-rose-700' :
                    candidate.approvalState === 'needs_review' ? 'bg-amber-50 text-amber-700' :
                    'bg-slate-100 text-slate-600'
                  )}>
                    {candidate.approvalState}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between gap-3 text-[10px] text-slate-500">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="h-3 w-3" />
                    {candidate.provider}
                  </span>
                  <span>{candidate.priority} priority</span>
                  <span>{candidate.confidence != null ? `${(candidate.confidence * 100).toFixed(0)}%` : 'n/a'}</span>
                </div>
              </button>
            )) : (
              <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-3 py-4 text-[11px] text-slate-400">
                Run discovery to populate the candidate queue.
              </div>
            )}
          </div>
        </div>

        <div className="mt-8">
           <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 mb-3">Artifact Catalog</p>
           <div className="grid grid-cols-1 gap-2 max-h-48 overflow-auto pr-2">
              {artifacts.length > 0 ? artifacts.map((art, i) => (
                <div key={i} className="flex items-center justify-between rounded-xl border border-slate-100 bg-slate-50/50 px-3 py-2 text-[11px]">
                  <div className="flex items-center gap-2 overflow-hidden">
                    <FileCode className="h-3 w-3 text-slate-400 shrink-0" />
                    <span className="truncate text-slate-600 font-medium">{art.artifactId || art.path}</span>
                  </div>
                  {art.exists && <CheckCircle2 className="h-3 w-3 text-emerald-500 shrink-0" />}
                </div>
              )) : (
                <p className="text-[11px] text-slate-400 italic">No artifacts registered.</p>
              )}
           </div>
        </div>
      </div>

      {/* Run History */}
      <div className="flex-1 rounded-[32px] border border-slate-200 bg-white p-6 shadow-sm overflow-hidden flex flex-col">
        <div className="flex items-center gap-3 mb-6">
           <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
             <History className="h-5 w-5" />
           </div>
           <div>
             <h2 className="text-sm font-black uppercase tracking-widest text-slate-900">Run History</h2>
             <p className="text-[10px] font-bold text-slate-400">Previous Generations</p>
           </div>
        </div>

        <div className="flex-1 space-y-2 overflow-auto pr-2">
           {runs.map((run) => (
             <button
               key={run.runRef}
               onClick={() => onSelectRun(run.runRef)}
               className={cn(
                 "flex w-full items-center justify-between rounded-2xl border px-4 py-3 text-left transition-all duration-200",
                 activeRunRef === run.runRef 
                   ? "border-slate-900 bg-slate-900 text-white shadow-md" 
                   : "border-slate-100 bg-slate-50/50 text-slate-900 hover:border-slate-300"
               )}
             >
               <div className="overflow-hidden">
                 <p className="truncate text-[11px] font-black uppercase tracking-wider">{run.runRef.split('-').pop()}</p>
                 <p className={cn("text-[9px] font-bold", activeRunRef === run.runRef ? "text-slate-400" : "text-slate-400")}>
                    {new Date(run.createdAt).toLocaleDateString()}
                 </p>
               </div>
               <div className={cn(
                 "h-2 w-2 rounded-full",
                 run.status === 'completed' ? "bg-emerald-500" : run.status === 'running' ? "bg-sky-500 animate-pulse" : "bg-slate-300"
               )} />
             </button>
           ))}
        </div>
      </div>
    </div>
  );
}

function ProvenanceItem({ icon: Icon, label, value }: { icon: LucideIcon, label: string, value: string }) {
  return (
    <div className="flex items-center gap-3">
      <Icon className="h-4 w-4 text-slate-300" />
      <div>
        <p className="text-[9px] font-bold uppercase tracking-widest text-slate-400">{label}</p>
        <p className="text-[11px] font-black text-slate-900">{value}</p>
      </div>
    </div>
  );
}

function QualityChip({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-white px-3 py-2">
      <p className="text-[9px] font-black uppercase tracking-widest text-slate-400">{label}</p>
      <p className="mt-1 truncate text-[11px] font-bold text-slate-900">{value.replace(/_/g, ' ')}</p>
    </div>
  );
}
