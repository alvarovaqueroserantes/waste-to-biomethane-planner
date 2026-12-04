'use client';

/**
 * INFINRG · Phase 5 Slice 8 — Selection store
 *
 * Lightweight Zustand store for the v2 Decision Room. Tracks selected
 * map feature, slot C visibility, active modal sheet, portfolio mode,
 * and slot D layer visibility.
 */
import { create } from 'zustand';

export type ModalKind = 'memo' | 'exec' | 'tribunal' | 'chat' | null;

export interface SelectedFeature {
  id: string;
  category: 'pome' | 'poultry' | 'port' | 'hub' | 'anchor';
  name: string;
  lat?: number;
  lon?: number;
  payload?: Record<string, unknown>;
}

interface State {
  selected: SelectedFeature | null;
  setSelected: (f: SelectedFeature | null) => void;

  activeModal: ModalKind;
  openModal: (m: Exclude<ModalKind, null>) => void;
  closeModal: () => void;

  portfolioMode: boolean;
  setPortfolioMode: (v: boolean) => void;

  layers: Record<'pome' | 'poultry' | 'ports' | 'hubs' | 'arcs' | 'heatmap', boolean>;
  toggleLayer: (key: keyof State['layers']) => void;

  is3D: boolean;
  toggle3D: () => void;

  activeRunRef: string | null;
  setActiveRunRef: (r: string | null) => void;
}

export const useSiteV2Store = create<State>((set) => ({
  selected: null,
  setSelected: (f) => set({ selected: f }),

  activeModal: null,
  openModal: (m) => set({ activeModal: m }),
  closeModal: () => set({ activeModal: null }),

  portfolioMode: false,
  setPortfolioMode: (v) => set({ portfolioMode: v }),

  layers: { pome: true, poultry: true, ports: true, hubs: true, arcs: true, heatmap: false },
  toggleLayer: (key) =>
    set((s) => ({ layers: { ...s.layers, [key]: !s.layers[key] } })),

  is3D: false,
  toggle3D: () => set((s) => ({ is3D: !s.is3D })),

  activeRunRef: null,
  setActiveRunRef: (r) => set({ activeRunRef: r }),
}));
