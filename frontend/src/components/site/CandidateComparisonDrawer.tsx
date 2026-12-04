'use client';

import { X } from 'lucide-react';
import type { SiteDiscoveryCandidate } from '@/lib/siteDashboardAdapter';
import { cn } from '@/lib/utils';

interface Props {
  candidates: SiteDiscoveryCandidate[];
  selectedIds: string[];
  anchorLat?: number | null;
  anchorLon?: number | null;
  onClose: () => void;
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos((lat1 * Math.PI) / 180) * Math.cos((lat2 * Math.PI) / 180) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

const ROWS: { label: string; key: keyof SiteDiscoveryCandidate | 'distance_km' }[] = [
  { label: 'Provider',           key: 'provider' },
  { label: 'Role',               key: 'thermo_role' },
  { label: 'Confidence',         key: 'confidence_score' },
  { label: 'Waste Relevance',    key: 'waste_relevance_score' },
  { label: 'Waste / mo (t)',     key: 'estimated_waste_tons_monthly' },
  { label: 'Treatability',       key: 'treatability' },
  { label: 'Handling Difficulty',key: 'handling_difficulty' },
  { label: 'Distance to Anchor', key: 'distance_km' },
];

function formatValue(key: string, candidate: SiteDiscoveryCandidate, anchorLat?: number | null, anchorLon?: number | null): string {
  if (key === 'distance_km') {
    if (anchorLat && anchorLon && candidate.lat && candidate.lon) {
      return `${haversineKm(anchorLat, anchorLon, candidate.lat, candidate.lon).toFixed(1)} km`;
    }
    return 'n/a';
  }
  const raw = candidate[key as keyof SiteDiscoveryCandidate];
  if (raw == null) return 'n/a';
  if (key === 'confidence_score' || key === 'waste_relevance_score') {
    return `${Math.round(Number(raw) * 100)}%`;
  }
  if (key === 'estimated_waste_tons_monthly') {
    return `${Number(raw).toLocaleString()} t`;
  }
  return String(raw);
}

export function CandidateComparisonDrawer({ candidates, selectedIds, anchorLat, anchorLon, onClose }: Props) {
  const selected = candidates.filter((c) => selectedIds.includes(c.candidate_id));

  return (
    <>
      {/* Backdrop */}
      <div className="fixed inset-0 z-40 bg-black/30 backdrop-blur-sm" onClick={onClose} />

      {/* Drawer */}
      <div className="fixed right-0 top-0 z-50 flex h-full w-full max-w-[540px] flex-col border-l border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-700 px-5 py-4">
          <div>
            <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Comparison</p>
            <p className="mt-0.5 text-sm font-black text-slate-900 dark:text-slate-100">{selected.length} Candidates Side-by-Side</p>
          </div>
          <button onClick={onClose} className="rounded-xl p-2 text-slate-400 dark:text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-700 dark:hover:text-slate-300 transition">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-auto p-5">
          {/* Candidate name headers */}
          <div className={cn('grid gap-3 mb-4', selected.length === 2 ? 'grid-cols-2' : 'grid-cols-3')}>
            {selected.map((c) => (
              <div key={c.candidate_id} className="rounded-xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-3 text-center">
                <p className="truncate text-xs font-black text-slate-900 dark:text-slate-100">{c.company_name || c.location_label || c.candidate_id}</p>
                <p className="mt-0.5 truncate text-[10px] text-slate-500 dark:text-slate-400">{c.location_label || 'Location pending'}</p>
              </div>
            ))}
          </div>

          {/* Comparison rows */}
          <div className="space-y-2">
            {ROWS.map(({ label, key }) => {
              const values = selected.map((c) => formatValue(key as string, c, anchorLat, anchorLon));
              // Highlight best numeric value
              const nums = values.map((v) => parseFloat(v.replace(/[^0-9.-]/g, '')));
              const maxNum = Math.max(...nums.filter((n) => !isNaN(n)));

              return (
                <div key={key}>
                  <p className="mb-1 text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</p>
                  <div className={cn('grid gap-2', selected.length === 2 ? 'grid-cols-2' : 'grid-cols-3')}>
                    {values.map((val, i) => {
                      const num = nums[i];
                      const isBest = !isNaN(num) && num === maxNum && maxNum > 0;
                      return (
                        <div
                          key={i}
                          className={cn(
                            'rounded-xl border px-3 py-2 text-center text-xs font-bold',
                            isBest ? 'border-emerald-200 dark:border-emerald-800/30 bg-emerald-50 dark:bg-emerald-900/20 text-emerald-800 dark:text-emerald-400' : 'border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-300',
                          )}
                        >
                          {val}
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Reasoning */}
          <div className="mt-4 space-y-3">
            <p className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">AI Reasoning</p>
            {selected.map((c) => c.reasoning && (
              <div key={c.candidate_id} className="rounded-xl border border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-3">
                <p className="mb-1 truncate text-[10px] font-black text-slate-600 dark:text-slate-400">{c.company_name || c.candidate_id}</p>
                <p className="text-[11px] leading-5 text-slate-500 dark:text-slate-400">{c.reasoning}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
