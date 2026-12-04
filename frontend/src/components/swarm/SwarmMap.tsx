'use client';

/**
 * Flow-1 "Swarm Map" — a clustered MapLibre world map of every candidate the
 * Autonomous Feedstock Swarm has discovered (geocoded KG entities).
 *
 * Map setup mirrors `site-v2/SiteMap`: same `react-map-gl/maplibre` lib +
 * `getMapLib()` PMTiles protocol + style precedence
 *   1. NEXT_PUBLIC_MAP_STYLE_URL  → hosted style JSON
 *   2. NEXT_PUBLIC_PMTILES_URL    → Infinrg Standard vector style
 *   3. fallback                   → OpenFreeMap "positron" (free, no key)
 *
 * Candidates render as a clustered GeoJSON source: cluster circles + counts,
 * unclustered points colored by feedstock. Filters (feedstock + country) drive
 * the server-side query. Clicking a point opens a detail popup.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Map, {
  Source,
  Layer,
  Popup,
  NavigationControl,
  type MapLayerMouseEvent,
  type MapRef,
} from 'react-map-gl/maplibre';
import { Bot, RefreshCcw, Filter, X } from 'lucide-react';
import { getMapLib } from '@/lib/map/mapLib';
import { buildInfinrgStyle } from '@/lib/map/infinrgStyle';
import { Card } from '@/components/ui-v2/Card';
import { IconButton } from '@/components/ui-v2/IconButton';
import { Chip } from '@/components/ui-v2/Chip';
import { EmptyState } from '@/components/ui-v2/EmptyState';
import { Skeleton } from '@/components/ui-v2/Skeleton';
import { useSwarmCandidates } from '@/hooks/useSwarmCandidates';
import { type SwarmCandidateProperties, swarmGoogleMapsUrl } from '@/lib/api/swarm';
import { FEEDSTOCK_COLOR, FEEDSTOCK_FALLBACK } from '@/lib/swarm/feedstockColors';
import { cn } from '@/lib/utils';

const OPENFREE_POSITRON = 'https://tiles.openfreemap.org/styles/positron';

const UNCLUSTERED_SOURCE = 'swarm-candidates';

/** Build the MapLibre `match` expression for per-feedstock point color. */
function feedstockColorExpression(): unknown[] {
  const expr: unknown[] = ['match', ['get', 'feedstock']];
  for (const [key, color] of Object.entries(FEEDSTOCK_COLOR)) {
    expr.push(key, color);
  }
  expr.push(FEEDSTOCK_FALLBACK);
  return expr;
}

interface SelectedPoint {
  longitude: number;
  latitude: number;
  properties: SwarmCandidateProperties;
}

function fmtVolume(v: number | null): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return `${v.toLocaleString('en-US')} t/d`;
}

function fmtTpm(v: number | null): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return `${Math.round(v).toLocaleString('en-US')} t/mo`;
}

function fmtScore(v: number | null): string {
  if (v == null || !Number.isFinite(v)) return '—';
  return `${Math.round(v * 100)}%`;
}

function PopupRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="text-caption-xs font-medium uppercase tracking-[0.12em] text-text-muted">
        {label}
      </span>
      <span className="truncate text-caption-sm tabular-nums-strict text-text-primary">{value}</span>
    </div>
  );
}

export interface SwarmMapProps {
  className?: string;
}

export function SwarmMap({ className }: SwarmMapProps) {
  const [feedstock, setFeedstock] = useState<string>('');
  const [country, setCountry] = useState<string>('');
  const { data, loading, error, refresh } = useSwarmCandidates({
    feedstock: feedstock || undefined,
    country: country || undefined,
  });

  const [selected, setSelected] = useState<SelectedPoint | null>(null);
  const mapRef = useRef<MapRef | null>(null);

  // Stable filter option sets: union of every facet seen so far, so changing a
  // filter never makes the other filter's options disappear.
  const [feedstockOpts, setFeedstockOpts] = useState<string[]>([]);
  const [countryOpts, setCountryOpts] = useState<string[]>([]);
  useEffect(() => {
    if (!data) return;
    setFeedstockOpts((prev) =>
      Array.from(new Set([...prev, ...Object.keys(data.summary.byFeedstock)])).sort(),
    );
    setCountryOpts((prev) =>
      Array.from(new Set([...prev, ...Object.keys(data.summary.byCountry)])).sort(),
    );
  }, [data]);

  const mapLib = useMemo(
    () => (typeof window !== 'undefined' ? getMapLib() : undefined),
    [],
  );
  const mapStyle = useMemo(() => {
    const explicitStyleUrl = process.env.NEXT_PUBLIC_MAP_STYLE_URL;
    const pmtilesUrl = process.env.NEXT_PUBLIC_PMTILES_URL;
    if (explicitStyleUrl) return explicitStyleUrl;
    if (pmtilesUrl) return buildInfinrgStyle(pmtilesUrl);
    return OPENFREE_POSITRON;
  }, []);

  const geojson = useMemo(
    () => ({ type: 'FeatureCollection' as const, features: data?.features ?? [] }),
    [data],
  );

  const total = data?.summary.total ?? 0;
  const hasFilters = !!feedstock || !!country;

  const onMapClick = useCallback((e: MapLayerMouseEvent) => {
    const feature = e.features?.[0];
    if (!feature) {
      setSelected(null);
      return;
    }
    // Cluster: zoom in. Unclustered point: open popup.
    if (feature.properties?.cluster) {
      const map = mapRef.current;
      const coords = (feature.geometry as GeoJSON.Point).coordinates as [number, number];
      map?.easeTo({ center: coords, zoom: (map.getZoom() ?? 1.3) + 2, duration: 400 });
      return;
    }
    const coords = (feature.geometry as GeoJSON.Point).coordinates as [number, number];
    setSelected({
      longitude: coords[0],
      latitude: coords[1],
      properties: feature.properties as unknown as SwarmCandidateProperties,
    });
  }, []);

  const legendEntries = useMemo(() => {
    const byFeedstock = data?.summary.byFeedstock ?? {};
    const seen = new Set([...Object.keys(FEEDSTOCK_COLOR), ...Object.keys(byFeedstock)]);
    return Array.from(seen).map((key) => ({
      key,
      color: FEEDSTOCK_COLOR[key] ?? FEEDSTOCK_FALLBACK,
      count: byFeedstock[key] ?? 0,
    }));
  }, [data]);

  return (
    <div
      className={cn(
        'relative h-[calc(100vh-220px)] min-h-[480px] w-full overflow-hidden rounded-lg border border-border-subtle bg-surface-sheet',
        className,
      )}
    >
      {/* Map canvas */}
      {mapLib ? (
        <Map
          ref={mapRef}
          mapLib={mapLib}
          initialViewState={{ longitude: 10, latitude: 25, zoom: 1.3 }}
          style={{ position: 'absolute', inset: 0 }}
          mapStyle={mapStyle}
          attributionControl={false}
          interactiveLayerIds={['clusters', 'unclustered-point']}
          onClick={onMapClick}
        >
          <NavigationControl position="bottom-right" showCompass={false} />

          <Source
            id={UNCLUSTERED_SOURCE}
            type="geojson"
            data={geojson}
            cluster
            clusterMaxZoom={6}
            clusterRadius={48}
          >
            {/* Cluster bubbles */}
            <Layer
              id="clusters"
              type="circle"
              filter={['has', 'point_count']}
              paint={{
                'circle-color': '#4A7C2A',
                'circle-opacity': 0.85,
                'circle-radius': ['step', ['get', 'point_count'], 14, 25, 18, 100, 24, 500, 32],
                'circle-stroke-width': 2,
                'circle-stroke-color': '#FAFAF9',
              }}
            />
            <Layer
              id="cluster-count"
              type="symbol"
              filter={['has', 'point_count']}
              layout={{
                'text-field': ['get', 'point_count_abbreviated'],
                'text-font': ['Noto Sans Regular'],
                'text-size': 12,
              }}
              paint={{ 'text-color': '#FAFAF9' }}
            />
            {/* Unclustered points, colored by feedstock */}
            <Layer
              id="unclustered-point"
              type="circle"
              filter={['!', ['has', 'point_count']]}
              paint={{
                'circle-color': feedstockColorExpression() as never,
                'circle-radius': 6,
                'circle-stroke-width': 1.5,
                'circle-stroke-color': '#FAFAF9',
                'circle-opacity': 0.92,
              }}
            />
          </Source>

          {selected ? (
            <Popup
              longitude={selected.longitude}
              latitude={selected.latitude}
              anchor="bottom"
              closeOnClick={false}
              onClose={() => setSelected(null)}
              maxWidth="300px"
            >
              {(() => {
                const p = selected.properties;
                const mapsUrl = swarmGoogleMapsUrl(p);
                const place = [p.locality, p.region].filter(Boolean).join(', ') || null;
                const coords =
                  p.latitude != null && p.longitude != null
                    ? `${p.latitude.toFixed(5)}, ${p.longitude.toFixed(5)}`
                    : '—';
                return (
                  <div className="min-w-[240px] space-y-2 p-1">
                    <div className="flex items-start justify-between gap-2">
                      {mapsUrl ? (
                        <a
                          href={mapsUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-body-sm font-semibold text-brand-green-700 underline-offset-2 hover:underline"
                          title="Open in Google Maps"
                        >
                          {p.name ?? 'Unknown candidate'}
                        </a>
                      ) : (
                        <p className="text-body-sm font-semibold text-text-primary">
                          {p.name ?? 'Unknown candidate'}
                        </p>
                      )}
                    </div>
                    <div className="space-y-1">
                      <PopupRow
                        label="Feedstock"
                        value={
                          <span className="inline-flex items-center gap-1.5" style={{ color: 'inherit' }}>
                            <span
                              aria-hidden="true"
                              className="inline-block h-2 w-2 rounded-full"
                              style={{
                                backgroundColor:
                                  FEEDSTOCK_COLOR[p.feedstock ?? ''] ?? FEEDSTOCK_FALLBACK,
                              }}
                            />
                            {p.feedstock ?? '—'}
                          </span>
                        }
                      />
                      <PopupRow label="Country" value={p.countryIso2 ?? '—'} />
                      <PopupRow label="Locality" value={place ?? '—'} />
                      {p.formattedAddress ? (
                        <PopupRow label="Address" value={p.formattedAddress} />
                      ) : null}
                      <PopupRow label="Coordinates" value={coords} />
                      {p.estimatedTPerMonth != null ? (
                        <PopupRow label="Capacity" value={fmtTpm(p.estimatedTPerMonth)} />
                      ) : (
                        <PopupRow label="Volume" value={fmtVolume(p.volumeTpdKnown)} />
                      )}
                      {p.wasteRelevanceScore != null || p.confidenceScore != null ? (
                        <PopupRow
                          label="Signal"
                          value={`rel ${fmtScore(p.wasteRelevanceScore)} · conf ${fmtScore(
                            p.confidenceScore,
                          )}`}
                        />
                      ) : null}
                      {p.website || p.phone ? (
                        <PopupRow
                          label="Contact"
                          value={
                            <span className="inline-flex items-center gap-2">
                              {p.website ? (
                                <a
                                  href={p.website}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-brand-green-700 hover:underline"
                                >
                                  web
                                </a>
                              ) : null}
                              {p.phone ? <span>{p.phone}</span> : null}
                            </span>
                          }
                        />
                      ) : null}
                      <PopupRow label="Last seen" value={p.lastSeenRun ?? '—'} />
                    </div>
                    {p.assessmentSummary ? (
                      <p className="border-t border-border-subtle pt-1.5 text-caption-xs leading-snug text-text-secondary">
                        {p.assessmentSummary}
                      </p>
                    ) : null}
                    {p.evidenceUrl ? (
                      <a
                        href={p.evidenceUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-block text-caption-xs font-medium text-brand-green-700 hover:underline"
                      >
                        View evidence →
                      </a>
                    ) : null}
                  </div>
                );
              })()}
            </Popup>
          ) : null}
        </Map>
      ) : null}

      {/* Filter controls (top-left) */}
      <Card
        variant="floating"
        padding="sm"
        className="absolute left-3 top-3 z-chrome flex flex-wrap items-center gap-2"
      >
        <span className="inline-flex items-center gap-1.5 text-caption-sm font-medium text-text-secondary">
          <Filter size={14} strokeWidth={1.5} aria-hidden="true" />
          Filters
        </span>
        <label className="sr-only" htmlFor="swarm-map-feedstock">
          Filter by feedstock
        </label>
        <select
          id="swarm-map-feedstock"
          value={feedstock}
          onChange={(e) => {
            setSelected(null);
            setFeedstock(e.target.value);
          }}
          className="h-8 rounded-md border border-border-strong bg-surface-sheet px-2 text-body-sm text-text-primary focus-visible:outline-none focus-visible:shadow-focus-green"
        >
          <option value="">All feedstocks</option>
          {feedstockOpts.map((f) => (
            <option key={f} value={f}>
              {f}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor="swarm-map-country">
          Filter by country
        </label>
        <select
          id="swarm-map-country"
          value={country}
          onChange={(e) => {
            setSelected(null);
            setCountry(e.target.value);
          }}
          className="h-8 rounded-md border border-border-strong bg-surface-sheet px-2 text-body-sm text-text-primary focus-visible:outline-none focus-visible:shadow-focus-green"
        >
          <option value="">All countries</option>
          {countryOpts.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        {hasFilters ? (
          <Chip
            interactive
            variant="neutral"
            size="sm"
            suffix={<X size={12} strokeWidth={1.5} />}
            onClick={() => {
              setFeedstock('');
              setCountry('');
              setSelected(null);
            }}
          >
            Clear
          </Chip>
        ) : null}
        <IconButton
          aria-label="Refresh candidates"
          variant="ghost"
          size="sm"
          tooltip="Refresh"
          onClick={() => void refresh()}
        >
          <RefreshCcw size={14} strokeWidth={1.5} className={loading ? 'motion-safe:animate-spin' : ''} />
        </IconButton>
      </Card>

      {/* Legend (bottom-left) */}
      {total > 0 ? (
        <Card
          variant="floating"
          padding="sm"
          className="absolute bottom-3 left-3 z-chrome max-w-[220px]"
        >
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <p className="text-caption-xs font-medium uppercase tracking-[0.16em] text-text-muted">
              Feedstock
            </p>
            <span className="text-caption-sm tabular-nums-strict text-text-secondary">
              {total.toLocaleString('en-US')} total
            </span>
          </div>
          <ul className="space-y-1">
            {legendEntries.map((entry) => (
              <li key={entry.key} className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-2 text-caption-sm text-text-primary">
                  <span
                    aria-hidden="true"
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: entry.color }}
                  />
                  {entry.key}
                </span>
                <span className="text-caption-sm tabular-nums-strict text-text-muted">
                  {entry.count.toLocaleString('en-US')}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {/* Loading skeleton (first load, no data yet) */}
      {loading && !data ? (
        <div className="absolute inset-0 z-slot grid place-items-center bg-surface-canvas/60 backdrop-blur-sm">
          <div className="flex flex-col items-center gap-3" aria-busy="true">
            <Skeleton className="h-10 w-10 rounded-full" />
            <Skeleton className="h-3 w-40" />
          </div>
        </div>
      ) : null}

      {/* Error (fetch failed, no data) */}
      {error && !loading && !data ? (
        <div className="absolute inset-0 z-slot grid place-items-center bg-surface-canvas/80 p-6 backdrop-blur-sm">
          <EmptyState
            icon={<Bot size={48} strokeWidth={1} />}
            title="Could not load the swarm map"
            description={error}
            tone="error"
          />
        </div>
      ) : null}

      {/* Empty (loaded, zero candidates) */}
      {!loading && !error && total === 0 ? (
        <div className="absolute inset-0 z-slot grid place-items-center bg-surface-canvas/80 p-6 backdrop-blur-sm">
          <EmptyState
            icon={<Bot size={48} strokeWidth={1} />}
            title={hasFilters ? 'No candidates match these filters' : 'No candidates discovered yet'}
            description={
              hasFilters
                ? 'Try clearing the feedstock or country filter to see the full map.'
                : 'The autonomous swarm and operator runs have not geocoded any feedstock candidates yet.'
            }
            tone="neutral"
          />
        </div>
      ) : null}
    </div>
  );
}
