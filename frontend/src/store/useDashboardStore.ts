'use client';

import { create } from 'zustand';
import { immer } from 'zustand/middleware/immer';
import type { DashboardStore, DashboardPayload, ActiveLayer, FinancialProjection, ToastMessage, RunPhase } from '@/types/dashboard';

export const useDashboardStore = create<DashboardStore>()(
  immer((set) => ({
    payload: null,
    dashboardStatus: 'empty',
    loading: false,
    error: null,
    selectedNodeId: null,
    sidebarOpen: true,
    cognitiveBoardOpen: true,
    activeLayerSet: ['pome', 'poultry', 'ports', 'facilities', 'arcs'],
    terrain3D: false,
    activePhaseIdx: 0,
    variantFinancial: null,
    variantParams: null,
    variantActive: false,
    toast: null,

    activeRunRef: null,
    setActiveRunRef: (ref: string | null) => set((s) => { s.activeRunRef = ref; }),
    runPhase: 'idle' as RunPhase,
    setRunPhase: (phase: RunPhase) => set((s) => { s.runPhase = phase; }),
    setPayload: (p: DashboardPayload) => set((s) => {
      // D-043: skip redundant updates (a poll returning identical data) so the
      // ~85 `s.payload` subscribers don't re-render on every poll. Returning
      // without mutating makes immer a no-op → zustand fires no notification.
      // (The full server-state → React-Query migration is the larger,
      // runtime-gated follow-up.)
      if (s.payload && JSON.stringify(s.payload) === JSON.stringify(p)) return;
      s.payload = p;
      s.dashboardStatus = 'ready';
    }),
    setDashboardStatus: (status) => set((s) => { s.dashboardStatus = status; }),
    setLoading: (v: boolean) => set((s) => { s.loading = v; if (v) s.dashboardStatus = 'loading'; }),
    setError: (e: string | null) => set((s) => { s.error = e; if (e) s.dashboardStatus = 'error'; }),
    selectNode: (id: string | null) => set((s) => { s.selectedNodeId = id; }),
    toggleSidebar: () => set((s) => { s.sidebarOpen = !s.sidebarOpen; }),
    toggleCognitiveBoard: () => set((s) => { s.cognitiveBoardOpen = !s.cognitiveBoardOpen; }),
    toggleLayer: (layer: ActiveLayer) =>
      set((s) => {
        const idx = s.activeLayerSet.indexOf(layer);
        if (idx === -1) s.activeLayerSet.push(layer);
        else s.activeLayerSet.splice(idx, 1);
      }),
    toggleTerrain3D: () => set((s) => { s.terrain3D = !s.terrain3D; }),
    setActivePhase: (i: number) => set((s) => { s.activePhaseIdx = i; }),
    setVariant: (f: FinancialProjection, params: Record<string, number>) =>
      set((s) => {
        s.variantFinancial = f;
        s.variantParams = params;
        s.variantActive = true;
      }),
    clearVariant: () =>
      set((s) => {
        s.variantFinancial = null;
        s.variantParams = null;
        s.variantActive = false;
      }),
    showToast: (msg: ToastMessage) => set((s) => { s.toast = msg; }),
    clearToast: () => set((s) => { s.toast = null; }),
  }))
);
