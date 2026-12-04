'use client';

/**
 * INFINRG · Phase 5 Slice 8 — DeckGL overlay
 *
 * Converts the SiteDashboardResponse into INFINRG-themed deck.gl layers
 * and renders them above the MapLibre canvas. Click on a marker selects
 * the feature and opens slot C.
 *
 * Color rules align with Phase 3 §A.8 + layerStyles.ts.
 */
import { useMemo } from 'react';
import DeckGL from '@deck.gl/react';
import { ScatterplotLayer, ArcLayer } from '@deck.gl/layers';
import { HeatmapLayer } from '@deck.gl/aggregation-layers';
import type { PickingInfo, Layer, MapViewState } from '@deck.gl/core';
import { siteDashboardToDashboardPayload } from '@/lib/siteDashboardAdapter';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import type { MapPoint, MapArc } from '@/types/dashboard';
import { useSiteV2Store, type SelectedFeature } from '@/lib/site/selectionStore';
import { featureStyle, arcStyle, heatmapColorRange } from '@/lib/map/layerStyles';

type RGBA = [number, number, number, number];

function rgba(rgb: readonly number[], alpha: number): RGBA {
  return [rgb[0]!, rgb[1]!, rgb[2]!, alpha] as RGBA;
}

function categoryFor(p: MapPoint): SelectedFeature['category'] {
  if (p.category === 'master_hub' || p.category === 'satellite') return 'hub';
  if (p.category === 'pome') return 'pome';
  if (p.category === 'poultry') return 'poultry';
  if (p.category === 'port') return 'port';
  return 'anchor';
}

export interface DeckOverlayProps {
  dashboard?: SiteDashboardResponse;
  viewState: MapViewState;
  onViewStateChange?: (vs: MapViewState) => void;
}

export function DeckOverlay({ dashboard, viewState, onViewStateChange }: DeckOverlayProps) {
  const { layers: layerToggles, selected, setSelected } = useSiteV2Store();

  const payload = useMemo(
    () => (dashboard ? siteDashboardToDashboardPayload(dashboard) : null),
    [dashboard],
  );

  const selectedId = selected?.id ?? null;

  const layers = useMemo<Layer[]>(() => {
    if (!payload) return [];
    const { mapPoints, mapArcs } = payload;
    const out: Layer[] = [];

    // ── Heatmap (under everything) ─────────────────────────────────
    if (layerToggles.heatmap) {
      const heatPoints = mapPoints.filter((p) => p.category === 'pome' || p.category === 'poultry');
      if (heatPoints.length > 0) {
        out.push(
          new HeatmapLayer<MapPoint>({
            id: 'feedstock-heatmap',
            data: heatPoints,
            getPosition: (d) => [d.lon, d.lat],
            getWeight: (d) => d.capacityTons ?? 500,
            radiusPixels: 60,
            intensity: 1,
            threshold: 0.03,
            colorRange: heatmapColorRange.map((c) => [c[0], c[1], c[2]]) as unknown as [
              number, number, number,
            ][],
          }),
        );
      }
    }

    // ── Arcs ──────────────────────────────────────────────────────
    if (layerToggles.arcs && mapArcs.length > 0) {
      out.push(
        new ArcLayer<MapArc>({
          id: 'supply-arcs',
          data: mapArcs,
          getSourcePosition: (d) => [d.sourceLon, d.sourceLat, 0],
          getTargetPosition: (d) => [d.targetLon, d.targetLat, 0],
          getSourceColor: arcStyle.sourceColor,
          getTargetColor: arcStyle.targetColor,
          getWidth: arcStyle.width,
          widthMinPixels: 1,
          widthMaxPixels: 3,
        }),
      );
    }

    // ── POME / Poultry / Port — feedstock layer ────────────────────
    const feedstock = mapPoints.filter((p) => {
      if (p.category === 'pome') return layerToggles.pome;
      if (p.category === 'poultry') return layerToggles.poultry;
      if (p.category === 'port') return layerToggles.ports;
      return false;
    });
    if (feedstock.length > 0) {
      out.push(
        new ScatterplotLayer<MapPoint>({
          id: 'feedstock-pois',
          data: feedstock,
          pickable: true,
          stroked: true,
          filled: true,
          radiusMinPixels: 5,
          radiusMaxPixels: 18,
          lineWidthMinPixels: 1.5,
          getPosition: (d) => [d.lon, d.lat, 0],
          getRadius: (d) => {
            const cap = d.capacityTons ?? 500;
            return Math.max(5, Math.sqrt(cap / 500) * 7);
          },
          getFillColor: (d) => {
            const s = featureStyle[categoryFor(d)];
            return d.nodeId === selectedId ? rgba([255, 255, 255], 255) : s.fill;
          },
          getLineColor: (d) => {
            const s = featureStyle[categoryFor(d)];
            return d.nodeId === selectedId
              ? rgba(featureStyle.selected.stroke as unknown as number[], 255)
              : s.stroke;
          },
          getLineWidth: (d) => (d.nodeId === selectedId ? 3 : 1.5),
          onClick: ({ object }: PickingInfo) => {
            if (!object) return;
            const p = object as MapPoint;
            setSelected({
              id: p.nodeId,
              category: categoryFor(p),
              name: p.name ?? p.nodeId,
              lat: p.lat,
              lon: p.lon,
              payload: { ...p } as unknown as Record<string, unknown>,
            });
          },
          updateTriggers: {
            getFillColor: [selectedId],
            getLineColor: [selectedId],
            getLineWidth: [selectedId],
          },
        }),
      );
    }

    // ── Facilities / Hubs ────────────────────────────────────────
    if (layerToggles.hubs) {
      const facilities = mapPoints.filter(
        (p) => p.category === 'master_hub' || p.category === 'satellite',
      );
      if (facilities.length > 0) {
        out.push(
          new ScatterplotLayer<MapPoint>({
            id: 'hubs',
            data: facilities,
            pickable: true,
            stroked: true,
            filled: true,
            radiusMinPixels: 8,
            radiusMaxPixels: 26,
            lineWidthMinPixels: 2,
            getPosition: (d) => [d.lon, d.lat, 0],
            getRadius: (d) => (d.facilityType === 'master_hub' ? 18 : 12),
            getFillColor: (d) =>
              d.nodeId === selectedId ? rgba([255, 255, 255], 255) : featureStyle.hub.fill,
            getLineColor: (d) =>
              d.nodeId === selectedId
                ? (featureStyle.selected.stroke as RGBA)
                : (featureStyle.hub.stroke as RGBA),
            getLineWidth: (d) => (d.nodeId === selectedId ? 3 : 2),
            onClick: ({ object }: PickingInfo) => {
              if (!object) return;
              const p = object as MapPoint;
              setSelected({
                id: p.nodeId,
                category: 'hub',
                name: p.name ?? p.nodeId,
                lat: p.lat,
                lon: p.lon,
                payload: { ...p } as unknown as Record<string, unknown>,
              });
            },
            updateTriggers: { getFillColor: [selectedId], getLineWidth: [selectedId] },
          }),
        );
      }
    }

    // ── Selected ring (halo) ────────────────────────────────────
    if (selected && selected.lat != null && selected.lon != null) {
      out.push(
        new ScatterplotLayer({
          id: 'selection-halo',
          data: [{ position: [selected.lon, selected.lat] }],
          getPosition: (d: { position: [number, number] }) => d.position,
          getRadius: 24,
          radiusMinPixels: 18,
          radiusMaxPixels: 28,
          stroked: true,
          filled: false,
          getLineColor: featureStyle.selected.halo,
          lineWidthMinPixels: 2,
          pickable: false,
        }),
      );
    }

    return out;
  }, [payload, layerToggles, selectedId, selected, setSelected]);

  return (
    <DeckGL
      layers={layers}
      controller
      viewState={viewState}
      onViewStateChange={({ viewState: vs }) =>
        onViewStateChange?.(vs as MapViewState)
      }
      getCursor={({ isHovering, isDragging }) =>
        isDragging ? 'grabbing' : isHovering ? 'pointer' : 'grab'
      }
      style={{ position: 'absolute', top: '0', left: '0', right: '0', bottom: '0' }}
    />
  );
}
