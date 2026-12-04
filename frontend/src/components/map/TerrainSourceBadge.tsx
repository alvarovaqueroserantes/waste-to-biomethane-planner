'use client';

import { useDashboardStore } from '@/store/useDashboardStore';

export function TerrainSourceBadge() {
  const source = useDashboardStore((s) => s.payload?.meta.elevationDataSource ?? 'synthetic');
  const counts = useDashboardStore((s) => s.payload?.meta.elevationSourceCounts);

  const tooltip = counts
    ? `cache: ${counts.cache} · local_dem: ${counts.local_dem} · synthetic: ${counts.synthetic}`
    : undefined;

  if (source === 'real') {
    return (
      <div
        title={tooltip}
        className="absolute top-3 right-3 z-10 flex items-center gap-1
          px-2.5 py-1 rounded-full text-[10px] font-semibold
          bg-emerald-100/90 text-emerald-800 border border-emerald-300/60 backdrop-blur-sm shadow-sm"
      >
        <span>⛰</span> Terrain: Real
      </div>
    );
  }

  return (
    <div
      title={tooltip}
      className="absolute top-3 right-3 z-10 flex items-center gap-1
        px-2.5 py-1 rounded-full text-[10px] font-semibold
        bg-amber-100/90 text-amber-800 border border-amber-300/60 backdrop-blur-sm shadow-sm"
    >
      <span>⛰</span> Terrain: Synthetic · costs approximate
    </div>
  );
}
