/**
 * INFINRG · Phase 5 Slice 4.4 — deck.gl layer style rules
 *
 * Canonical color/size/halo/animation rules per category, per Phase 3 §A.8.
 * Imported by `useDeckLayers` and any direct deck.gl consumers.
 */
import { colorRGB } from '@/lib/designTokens';

type RGBA = [number, number, number, number];

/** Categories that show up as point features on the map. */
export type FeatureCategory =
  | 'pome'
  | 'poultry'
  | 'port'
  | 'hub'
  | 'selected'
  | 'anchor';

const SOLID = 255;
const HALO = 80;

export const featureStyle = {
  pome: {
    fill:     [...colorRGB.brandGreen700, SOLID] as RGBA,
    halo:     [...colorRGB.brandGreen100, HALO]  as RGBA,
    radius:   8,
    haloRadius: 24,
    stroke:   [...colorRGB.brandGreen700, SOLID] as RGBA,
  },
  poultry: {
    fill:     [...colorRGB.signalConditional, SOLID] as RGBA,
    halo:     [255, 220, 168, HALO] as RGBA,
    radius:   7,
    haloRadius: 18,
    stroke:   [...colorRGB.signalConditional, SOLID] as RGBA,
  },
  port: {
    fill:     [...colorRGB.signalInfo, SOLID] as RGBA,
    halo:     [232, 235, 255, HALO] as RGBA,
    radius:   8,
    haloRadius: 20,
    stroke:   [...colorRGB.signalInfo, SOLID] as RGBA,
  },
  hub: {
    fill:     [255, 255, 255, 0] as RGBA, // hollow
    halo:     [...colorRGB.brandInk, HALO] as RGBA,
    radius:   10,
    haloRadius: 22,
    stroke:   [...colorRGB.brandInk, SOLID] as RGBA,
  },
  selected: {
    fill:     [...colorRGB.brandGreen500, SOLID] as RGBA,
    halo:     [...colorRGB.brandGreen300, 160] as RGBA,
    radius:   12,
    haloRadius: 32,
    stroke:   [...colorRGB.brandGreen500, SOLID] as RGBA,
  },
  anchor: {
    fill:     [...colorRGB.brandInk, SOLID] as RGBA,
    halo:     [...colorRGB.brandGreen300, 120] as RGBA,
    radius:   14,
    haloRadius: 36,
    stroke:   [...colorRGB.brandGreen500, SOLID] as RGBA,
  },
} as const satisfies Record<FeatureCategory, {
  fill: RGBA;
  halo: RGBA;
  radius: number;
  haloRadius: number;
  stroke: RGBA;
}>;

/**
 * Arc layer gradient — proximity / supply lines from candidates to anchors.
 * Per Phase 3 §A.8: green-300 → green-700, 50% opacity, width 2.
 */
export const arcStyle = {
  sourceColor: [...colorRGB.brandGreen300, 128] as RGBA,
  targetColor: [...colorRGB.brandGreen700, 128] as RGBA,
  width: 2,
} as const;

/**
 * Heatmap colormap — single-hue (brand green), no rainbows.
 * Five stops from stone-100 through green-100/300/500/700.
 */
export const heatmapColorRange: Array<[number, number, number]> = [
  colorRGB.stone100,
  colorRGB.brandGreen100,
  colorRGB.brandGreen300,
  colorRGB.brandGreen500,
  colorRGB.brandGreen700,
];

/** Hexagon (H3) layer colormap — reuses the heatmap stops. */
export const hexagonColorRange = heatmapColorRange;

/**
 * Line layer for boundaries (admin / region outlines).
 * Stone-700, 1px, dashed [4, 4] per Phase 3 §A.8.
 */
export const boundaryLineStyle = {
  color: [...colorRGB.stone700, 200] as RGBA,
  width: 1,
  dashArray: [4, 4] as [number, number],
} as const;
