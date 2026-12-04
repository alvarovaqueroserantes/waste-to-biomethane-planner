'use client';

import { useDashboardStore } from '@/store/useDashboardStore';
import type { ActiveLayer } from '@/types/dashboard';
import { PANEL_BG } from '@/lib/designTokens';

const LAYERS: { id: ActiveLayer; label: string; dot: string }[] = [
  { id: 'pome',       label: 'POME',      dot: 'bg-emerald-500' },
  { id: 'poultry',    label: 'Poultry',   dot: 'bg-amber-500' },
  { id: 'facilities', label: 'Facilities',dot: 'bg-indigo-500' },
  { id: 'arcs',       label: 'Network',   dot: 'bg-slate-400' },
  { id: 'heatmap',    label: 'Heatmap',   dot: 'bg-orange-500' },
  { id: 'coverage',   label: 'Coverage',  dot: 'bg-indigo-300' },
];

export function LayerToggle() {
  const { activeLayerSet, toggleLayer, terrain3D, toggleTerrain3D } = useDashboardStore();

  return (
    <div className={`absolute top-14 left-3 z-20 flex items-center gap-1.5 ${PANEL_BG} rounded-xl px-3 py-2`}>
      {LAYERS.map(({ id, label, dot }) => {
        const active = activeLayerSet.includes(id);
        return (
          <button
            key={id}
            onClick={() => toggleLayer(id)}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium transition-all
              ${active
                ? 'bg-slate-100 text-slate-700'
                : 'text-slate-400 hover:text-slate-500 hover:bg-slate-50'
              }`}
          >
            <span className={`w-2 h-2 rounded-full ${active ? dot : 'bg-slate-200'}`} />
            {label}
          </button>
        );
      })}

      <div className="w-px h-5 bg-slate-200 mx-0.5" />

      <button
        onClick={toggleTerrain3D}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium transition-all
          ${terrain3D
            ? 'bg-sky-100 text-sky-700'
            : 'text-slate-400 hover:text-slate-500 hover:bg-slate-50'
          }`}
      >
        <span className={`w-2 h-2 rounded-full ${terrain3D ? 'bg-sky-500' : 'bg-slate-200'}`} />
        3D
      </button>
    </div>
  );
}
