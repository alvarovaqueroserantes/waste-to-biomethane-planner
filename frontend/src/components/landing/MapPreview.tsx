'use client';

/**
 * INFINRG · Phase 5 Slice 6 — MapPreview
 *
 * Aesthetic-only map preview for the landing page. Centers on Southeast
 * Asia. Pointer-events: none — doesn't steal interaction; only signals
 * "this is a map product."
 *
 * Style precedence: NEXT_PUBLIC_MAP_STYLE_URL → PMTiles → OpenFreeMap
 * positron fallback (zero-config).
 */
import { useMemo, useRef } from 'react';
import { Map as MapGL, type MapRef } from 'react-map-gl/maplibre';
import { getMapLib } from '@/lib/map/mapLib';
import { buildInfinrgStyle } from '@/lib/map/infinrgStyle';
import { Card } from '@/components/ui-v2/Card';

const OPENFREE_POSITRON = 'https://tiles.openfreemap.org/styles/positron';

export function MapPreview() {
  const ref = useRef<MapRef>(null);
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

  if (!mapLib) {
    return (
      <Card
        variant="flat"
        padding="none"
        className="h-[280px] overflow-hidden border-border-subtle bg-gradient-to-br from-stone-100 via-brand-green-50 to-brand-green-100"
      />
    );
  }

  return (
    <Card
      variant="flat"
      padding="none"
      className="h-[280px] overflow-hidden border-border-subtle"
      aria-hidden="true"
    >
      <div className="pointer-events-none h-full">
        <MapGL
          ref={ref}
          mapLib={mapLib}
          initialViewState={{ longitude: 110, latitude: 2.5, zoom: 3.6 }}
          interactive={false}
          style={{ width: '100%', height: '100%' }}
          mapStyle={mapStyle}
          attributionControl={false}
        />
      </div>
    </Card>
  );
}
