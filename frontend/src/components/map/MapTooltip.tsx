'use client';

import { useDashboardStore } from '@/store/useDashboardStore';
import { COLORS_CSS } from '@/lib/colorConstants';
import type { MapPoint } from '@/types/dashboard';

function formatCategory(category: string): string {
  switch (category) {
    case 'pome':       return 'POME Site';
    case 'poultry':    return 'Poultry Farm';
    case 'port':       return 'Export Port';
    case 'master_hub': return 'Master Hub';
    case 'satellite':  return 'Satellite Plant';
    default:           return category;
  }
}

export function MapTooltip() {
  const { payload, selectedNodeId } = useDashboardStore();

  if (!payload || !selectedNodeId) return null;

  const point: MapPoint | undefined = payload.mapPoints.find((p) => p.nodeId === selectedNodeId);
  if (!point) return null;

  const colorClass = COLORS_CSS[point.category] ?? 'text-slate-700 bg-slate-50 border-slate-200';

  return (
    <div className="absolute top-4 left-1/2 -translate-x-1/2 z-30 pointer-events-none">
      <div className="bg-white/90 backdrop-blur-md border border-slate-200 rounded-xl shadow-lg px-4 py-3 min-w-52">
        <div className="flex items-center gap-2 mb-1">
          <span className={`text-xs font-semibold px-2 py-0.5 rounded border ${colorClass}`}>
            {formatCategory(point.category)}
          </span>
          {point.isDiscoveryCandidate && (
            <span className="text-xs text-blue-600 font-medium">Discovery candidate</span>
          )}
          {point.isTdaAnchor && (
            <span className="text-xs text-indigo-600 font-medium">TDA Anchor</span>
          )}
        </div>
        <p className="text-sm font-semibold text-slate-800 leading-snug">{point.name}</p>
        <div className="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-0.5 text-xs text-slate-500">
          {point.capacityTons != null && (
            <>
              <span>Capacity</span>
              <span className="text-slate-700 font-medium text-right">
                {point.capacityTons.toLocaleString()} t
              </span>
            </>
          )}
          {point.predictedBiomethaneNm3y != null && (
            <>
              <span>Biomethane</span>
              <span className="text-slate-700 font-medium text-right">
                {Math.round(point.predictedBiomethaneNm3y / 1000)}k Nm³/yr
              </span>
            </>
          )}
          {point.postTaxRoiPct != null && (
            <>
              <span>Post-Tax ROI</span>
              <span className="text-emerald-600 font-semibold text-right">
                {point.postTaxRoiPct.toFixed(1)}%
              </span>
            </>
          )}
          {point.isInsideSez != null && (
            <>
              <span>SEZ</span>
              <span className={`text-right font-medium ${point.isInsideSez ? 'text-emerald-600' : 'text-slate-400'}`}>
                {point.isInsideSez ? 'Yes' : 'No'}
              </span>
            </>
          )}
        </div>
        <p className="mt-2 text-xs text-slate-400 font-mono">
          {point.lat.toFixed(4)}, {point.lon.toFixed(4)}
        </p>
      </div>
    </div>
  );
}
