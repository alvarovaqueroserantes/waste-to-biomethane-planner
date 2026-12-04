'use client';

import { useRef, useState, useCallback, useEffect } from 'react';
import Map from 'react-map-gl/maplibre';
import type { MapRef } from 'react-map-gl/maplibre';
import { DeckGL } from '@deck.gl/react';
import { MapView } from '@deck.gl/core';
import { useDeckLayers } from './useDeckLayers';
import { MapTooltip } from './MapTooltip';
import { useDashboardStore } from '@/store/useDashboardStore';

const MAP_STYLE = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json';
const TERRAIN_SOURCE_ID = 'wtb-dem';

const INITIAL_VIEW_STATE = {
  longitude: 20.5,
  latitude:  10.5,
  zoom:      10,
  pitch:     45,
  bearing:   0,
};

type ViewState = typeof INITIAL_VIEW_STATE;

export function CockpitMap() {
  const mapRef  = useRef<MapRef>(null);
  const layers  = useDeckLayers();
  const loading        = useDashboardStore((s) => s.loading);
  const terrain3D      = useDashboardStore((s) => s.terrain3D);
  const selectedNodeId = useDashboardStore((s) => s.selectedNodeId);
  const payload        = useDashboardStore((s) => s.payload);

  const [viewState, setViewState] = useState<ViewState>(INITIAL_VIEW_STATE);
  const terrainReady = useRef(false);

  // Add terrain DEM source once the MapLibre map is fully loaded
  const handleMapLoad = useCallback(() => {
    const map = mapRef.current?.getMap();
    if (!map) return;

    if (!map.getSource(TERRAIN_SOURCE_ID)) {
      map.addSource(TERRAIN_SOURCE_ID, {
        type: 'raster-dem',
        url: 'https://demotiles.maplibre.org/terrain-tiles/tiles.json',
        tileSize: 256,
      });
    }
    terrainReady.current = true;
  }, []);

  // React to terrain3D toggle — must happen AFTER handleMapLoad sets terrainReady
  useEffect(() => {
    if (!terrainReady.current) return;
    const map = mapRef.current?.getMap();
    if (!map || !map.getSource(TERRAIN_SOURCE_ID)) return;

    if (terrain3D) {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (map as any).setTerrain({ source: TERRAIN_SOURCE_ID, exaggeration: 1.35 });
      setViewState((v) => ({ ...v, pitch: 55 }));
    } else {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (map as any).setTerrain(null);
      setViewState((v) => ({ ...v, pitch: 25 }));
    }
  }, [terrain3D]);

  // Fly to the selected node when it changes
  useEffect(() => {
    if (!selectedNodeId || !payload) return;
    const node = payload.mapPoints.find((p) => p.nodeId === selectedNodeId);
    if (!node) return;
    mapRef.current?.flyTo({ center: [node.lon, node.lat], zoom: 13, duration: 800 });
  }, [selectedNodeId, payload]);

  useEffect(() => {
    if (!payload) return;
    const anchor = payload.mapPoints.find((p) => p.nodeId === payload.meta.anchorNodeId) ?? payload.mapPoints[0];
    if (!anchor) return;
    setViewState((current) => ({
      ...current,
      longitude: anchor.lon,
      latitude: anchor.lat,
      zoom: current.zoom < 9 ? 10 : current.zoom,
    }));
  }, [payload]);

  return (
    <div className="relative w-full h-full">
      <DeckGL
        layers={layers}
        views={new MapView({ repeat: false })}
        viewState={viewState}
        onViewStateChange={({ viewState: vs }) => setViewState(vs as ViewState)}
        controller={{ dragPan: true, scrollZoom: true, touchRotate: true, keyboard: true }}
        getCursor={({ isDragging, isHovering }) =>
          isDragging ? 'grabbing' : isHovering ? 'pointer' : 'grab'
        }
      >
        <Map
          ref={mapRef}
          mapStyle={MAP_STYLE}
          reuseMaps
          attributionControl={false}
          onLoad={handleMapLoad}
        />
      </DeckGL>

      <MapTooltip />

      {loading && (
        <div className="absolute inset-0 flex items-center justify-center bg-white/50 backdrop-blur-sm z-50">
          <div className="text-slate-500 text-sm font-medium animate-pulse tracking-wide">
            Loading spatial intelligence...
          </div>
        </div>
      )}
    </div>
  );
}
