'use client';

/**
 * INFINRG · Phase 5 — SiteMap (full-bleed canvas)
 *
 * MapLibre GL JS basemap + deck.gl overlay. deck.gl owns the camera so
 * marker hit-tests work seamlessly; MapLibre re-uses the same view state.
 *
 * Style precedence (zero-config by design):
 *   1. NEXT_PUBLIC_MAP_STYLE_URL → hosted style JSON URL
 *   2. NEXT_PUBLIC_PMTILES_URL   → Infinrg Standard vector style
 *   3. fallback                  → OpenFreeMap "positron" (free, no key)
 */
import { useEffect, useMemo, useState } from 'react';
import { Map as MapGL } from 'react-map-gl/maplibre';
import type { MapViewState } from '@deck.gl/core';
import { getMapLib } from '@/lib/map/mapLib';
import { buildInfinrgStyle } from '@/lib/map/infinrgStyle';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { DeckOverlay } from './DeckOverlay';

const OPENFREE_POSITRON = 'https://tiles.openfreemap.org/styles/positron';

export interface SiteMapProps {
  dashboard?: SiteDashboardResponse;
  longitude?: number;
  latitude?: number;
  zoom?: number;
}

export function SiteMap({
  dashboard,
  longitude = 20.5,
  latitude = 10.5,
  zoom = 7,
}: SiteMapProps) {
  const explicitStyleUrl = process.env.NEXT_PUBLIC_MAP_STYLE_URL;
  const pmtilesUrl = process.env.NEXT_PUBLIC_PMTILES_URL;

  const mapLib = useMemo(
    () => (typeof window !== 'undefined' ? getMapLib() : undefined),
    [],
  );
  const mapStyle = useMemo(() => {
    if (explicitStyleUrl) return explicitStyleUrl;
    if (pmtilesUrl) return buildInfinrgStyle(pmtilesUrl);
    return OPENFREE_POSITRON;
  }, [explicitStyleUrl, pmtilesUrl]);

  const [viewState, setViewState] = useState<MapViewState>({
    longitude,
    latitude,
    zoom,
    pitch: 0,
    bearing: 0,
  });

  // Snap camera when a fresh dashboard arrives (preserves user pans after the snap)
  useEffect(() => {
    if (!dashboard?.site) return;
    setViewState((prev) => ({
      ...prev,
      longitude: dashboard.site.lon,
      latitude: dashboard.site.lat,
      zoom: 8.6,
    }));
  }, [dashboard?.runRef, dashboard?.site?.lon, dashboard?.site?.lat]);

  if (!mapLib) return null;

  return (
    <>
      <MapGL
        mapLib={mapLib}
        longitude={viewState.longitude}
        latitude={viewState.latitude}
        zoom={viewState.zoom}
        pitch={viewState.pitch}
        bearing={viewState.bearing}
        style={{ position: 'absolute', inset: 0 }}
        mapStyle={mapStyle}
        attributionControl={false}
        interactive={false}
      />
      <DeckOverlay
        dashboard={dashboard}
        viewState={viewState}
        onViewStateChange={setViewState}
      />
      <div className="pointer-events-auto absolute bottom-1 left-1 z-chrome inline-flex items-center gap-1 rounded-sm bg-overlay-card px-1.5 py-0.5 text-[10px] text-text-muted shadow-float backdrop-blur-md">
        <a
          href="https://www.openstreetmap.org/copyright"
          target="_blank"
          rel="noreferrer noopener"
          className="underline-offset-2 hover:underline"
        >
          OSM
        </a>
        <span aria-hidden="true">·</span>
        <a
          href="https://openfreemap.org"
          target="_blank"
          rel="noreferrer noopener"
          className="underline-offset-2 hover:underline"
        >
          OpenFreeMap
        </a>
      </div>
    </>
  );
}
