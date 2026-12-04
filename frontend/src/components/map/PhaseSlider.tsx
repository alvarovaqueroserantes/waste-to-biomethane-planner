'use client';

import { useDashboardStore } from '@/store/useDashboardStore';
import { PANEL_BG } from '@/lib/designTokens';

export function PhaseSlider() {
  const temporalPhases = useDashboardStore((s) => s.payload?.temporalPhases ?? []);
  const activePhaseIdx = useDashboardStore((s) => s.activePhaseIdx);
  const setActivePhase = useDashboardStore((s) => s.setActivePhase);

  if (temporalPhases.length === 0) return null;

  const totalFacilities = temporalPhases[temporalPhases.length - 1]?.cumulativeNodeIds.length ?? 0;

  return (
    <div className={`absolute bottom-6 right-4 z-20 ${PANEL_BG} rounded-xl px-3 py-2 flex items-center gap-2`}>
      <span className="text-xs font-semibold text-slate-500 mr-1 whitespace-nowrap">
        Deploy:
      </span>
      {temporalPhases.map((phase, idx) => {
        const active = activePhaseIdx === idx;
        const count  = phase.cumulativeNodeIds.length;
        return (
          <button
            key={phase.phase}
            onClick={() => setActivePhase(idx)}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition-all whitespace-nowrap
              ${active
                ? 'bg-indigo-500 text-white shadow-sm'
                : 'text-slate-500 hover:bg-slate-100 hover:text-slate-700'
              }`}
          >
            {phase.phase}
            <span className={`ml-1.5 ${active ? 'text-indigo-200' : 'text-slate-400'}`}>
              {count}/{totalFacilities}
            </span>
          </button>
        );
      })}
    </div>
  );
}
