'use client';

import { useMemo } from 'react';
import { ScatterplotLayer, ArcLayer } from '@deck.gl/layers';
import { HeatmapLayer } from '@deck.gl/aggregation-layers';
import { useDashboardStore } from '@/store/useDashboardStore';
import { CATEGORY_COLORS, FACILITY_COLORS } from '@/lib/colorConstants';
import type { MapPoint, MapArc } from '@/types/dashboard';

type RGB = [number, number, number];
type RGBA = [number, number, number, number];

// Six RGBA stops required by HeatmapLayer
const HEATMAP_COLOR_RANGE: RGBA[] = [
  [0, 255, 114, 0],
  [0, 255, 114, 60],
  [80, 220, 80, 120],
  [200, 190, 40, 170],
  [245, 158, 11, 220],
  [239, 68, 68, 255],
];

export function useDeckLayers() {
  const payload        = useDashboardStore((s) => s.payload);
  const activeLayerSet = useDashboardStore((s) => s.activeLayerSet);
  const selectedNodeId = useDashboardStore((s) => s.selectedNodeId);
  const selectNode     = useDashboardStore((s) => s.selectNode);
  const activePhaseIdx = useDashboardStore((s) => s.activePhaseIdx);

  return useMemo(() => {
    if (!payload) return [];

    const { mapPoints, mapArcs, temporalPhases, meta } = payload;
    const coverageRadiusM = meta.coverageRadiusM ?? 15000;

    // Phase filter: when temporal data exists, restrict facilities to cumulative nodes
    const phaseNodeIds =
      temporalPhases.length > 0
        ? (temporalPhases[activePhaseIdx]?.cumulativeNodeIds ?? null)
        : null;

    const layers = [];

    // ── Feedstock POIs ────────────────────────────────────────────────────────
    const showPome    = activeLayerSet.includes('pome');
    const showPoultry = activeLayerSet.includes('poultry');
    const showPorts   = activeLayerSet.includes('ports');

    const feedstockPois = mapPoints.filter((p) => {
      if (p.category === 'pome')    return showPome;
      if (p.category === 'poultry') return showPoultry;
      if (p.category === 'port')    return showPorts;
      return false;
    });

    if (feedstockPois.length > 0) {
      layers.push(
        new ScatterplotLayer<MapPoint>({
          id: 'feedstock-pois',
          data: feedstockPois,
          pickable: true,
          opacity: 0.9,
          stroked: true,
          filled: true,
          radiusScale: 1,
          radiusMinPixels: 4,
          radiusMaxPixels: 18,
          lineWidthMinPixels: 1,
          getPosition: (d) => [d.lon, d.lat, 0],
          getRadius: (d) => {
            const cap = d.capacityTons ?? 500;
            return Math.max(4, Math.sqrt(cap / 500) * 7);
          },
          getFillColor: (d) => {
            if (d.nodeId === selectedNodeId) return [255, 255, 255, 255];
            if (d.isDiscoveryCandidate) return [37, 99, 235, 215] as RGBA;
            const base = CATEGORY_COLORS[d.category] ?? [100, 100, 100];
            return [...base, 200] as RGBA;
          },
          getLineColor: (d) => {
            if (d.isDiscoveryCandidate) return [29, 78, 216, 255] as RGBA;
            const base = CATEGORY_COLORS[d.category] ?? [100, 100, 100];
            return [...base, 255] as RGBA;
          },
          getLineWidth: (d) => (d.nodeId === selectedNodeId ? 2 : 1),
          onClick: ({ object }) => selectNode(object?.nodeId ?? null),
          updateTriggers: {
            getFillColor: [selectedNodeId],
            getLineWidth: [selectedNodeId],
          },
        })
      );
    }

    // ── Facility nodes (phase-filtered) ───────────────────────────────────────
    if (activeLayerSet.includes('facilities')) {
      const facilityPoints = mapPoints.filter(
        (p) =>
          (p.category === 'master_hub' || p.category === 'satellite') &&
          (!phaseNodeIds || phaseNodeIds.includes(p.nodeId))
      );

      if (facilityPoints.length > 0) {
        layers.push(
          new ScatterplotLayer<MapPoint>({
            id: 'facilities',
            data: facilityPoints,
            pickable: true,
            opacity: 1,
            stroked: true,
            filled: true,
            radiusMinPixels: 8,
            radiusMaxPixels: 24,
            lineWidthMinPixels: 2,
            getPosition: (d) => [d.lon, d.lat, 0],
            getRadius: (d) => (d.facilityType === 'master_hub' ? 18 : 12),
            getFillColor: (d) => {
              if (d.nodeId === selectedNodeId) return [255, 255, 255, 255];
              return FACILITY_COLORS[d.facilityType ?? 'satellite'];
            },
            getLineColor: (d) =>
              (FACILITY_COLORS[d.facilityType ?? 'satellite'].slice(0, 3) as RGB).concat([255]) as RGBA,
            getLineWidth: (d) => (d.isTdaAnchor ? 3 : 2),
            onClick: ({ object }) => selectNode(object?.nodeId ?? null),
            updateTriggers: { getFillColor: [selectedNodeId] },
          })
        );
      }
    }

    // ── Coverage rings (phase-filtered, 15km radius) ──────────────────────────
    if (activeLayerSet.includes('coverage')) {
      const coveragePoints = mapPoints.filter(
        (p) =>
          (p.category === 'master_hub' || p.category === 'satellite') &&
          (!phaseNodeIds || phaseNodeIds.includes(p.nodeId))
      );

      if (coveragePoints.length > 0) {
        layers.push(
          new ScatterplotLayer<MapPoint>({
            id: 'coverage-rings',
            data: coveragePoints,
            pickable: false,
            opacity: 1,
            stroked: true,
            filled: true,
            radiusUnits: 'meters',
            getPosition: (d) => [d.lon, d.lat, 0],
            getRadius: () => coverageRadiusM,
            getFillColor: [99, 102, 241, 25],
            getLineColor: [99, 102, 241, 110],
            lineWidthMinPixels: 1.5,
            getLineWidth: 400,
          })
        );
      }
    }

    // ── Feedstock density heatmap ─────────────────────────────────────────────
    if (activeLayerSet.includes('heatmap')) {
      const heatmapData = mapPoints.filter(
        (p) => p.category === 'pome' || p.category === 'poultry'
      );

      if (heatmapData.length > 0) {
        layers.push(
          new HeatmapLayer<MapPoint>({
            id: 'feedstock-heatmap',
            data: heatmapData,
            getPosition: (d) => [d.lon, d.lat],
            getWeight: (d) => d.capacityTons ?? 500,
            radiusPixels: 60,
            intensity: 1,
            threshold: 0.03,
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            colorRange: HEATMAP_COLOR_RANGE as any,
          })
        );
      }
    }

    // ── Arcs ─────────────────────────────────────────────────────────────────
    if (activeLayerSet.includes('arcs')) {
      const feedstockArcs = mapArcs.filter((a) => a.arcType === 'feedstock_to_facility');
      const portArcs      = mapArcs.filter((a) => a.arcType === 'facility_to_port');

      if (feedstockArcs.length > 0) {
        layers.push(
          new ArcLayer<MapArc>({
            id: 'feedstock-arcs',
            data: feedstockArcs,
            pickable: false,
            getWidth: 1.5,
            getHeight: (d: MapArc) => 0.1 + Math.min(1, d.weightTons / 50000) * 0.6,
            getSourcePosition: (d) => [d.sourceLon, d.sourceLat, 0],
            getTargetPosition: (d) => [d.targetLon, d.targetLat, 0],
            getSourceColor: [16, 185, 129, 100],
            getTargetColor: [99, 102, 241, 180],
            widthMinPixels: 1,
            widthMaxPixels: 3,
          })
        );
      }

      if (portArcs.length > 0) {
        layers.push(
          new ArcLayer<MapArc>({
            id: 'port-arcs',
            data: portArcs,
            pickable: false,
            getWidth: 3,
            getHeight: 0.5,
            getSourcePosition: (d) => [d.sourceLon, d.sourceLat, 0],
            getTargetPosition: (d) => [d.targetLon, d.targetLat, 0],
            getSourceColor: [99, 102, 241, 220],
            getTargetColor: [59, 130, 246, 255],
            widthMinPixels: 2,
          })
        );
      }
    }

    return layers;
  }, [payload, activeLayerSet, selectedNodeId, selectNode, activePhaseIdx]);
}
