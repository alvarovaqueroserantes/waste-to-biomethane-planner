/**
 * INFINRG · Phase 5 Slice 4.3 — Infinrg Standard map style
 *
 * Programmatically authored vector-tile style on top of Protomaps'
 * basemap layer pack. The brand greens are reserved for selection state
 * (deck.gl overlays). The basemap stays calm — stone neutrals + a single
 * desaturated indigo water, so chart overlays read clearly.
 *
 * This is the "Maputnik-authored" style Phase 3 §A.8 specified — we use
 * `@protomaps/basemaps` as the layer source instead of hand-writing the
 * 60+ Mapbox-style layer entries.
 */
import { layers, type Flavor } from '@protomaps/basemaps';
import type { StyleSpecification } from 'maplibre-gl';
import { brand, stone, signal } from '@/lib/designTokens';

/**
 * INFINRG Standard flavor — every key from the Protomaps Flavor contract.
 * Stone-50 land, indigo-tint water, stone roads, brand-green-700 selected
 * labels (used by overlay deck.gl labels, not basemap labels here).
 */
const infinrgFlavor: Flavor = {
  background:                   stone[100],
  earth:                        stone[100],
  park_a:                       brand.green[50],
  park_b:                       brand.green[50],
  hospital:                     '#FFE4E6',
  industrial:                   '#F1EEEC',
  school:                       '#F7F3EC',
  wood_a:                       brand.green[100],
  wood_b:                       brand.green[100],
  pedestrian:                   stone[100],
  scrub_a:                      brand.green[50],
  scrub_b:                      brand.green[50],
  glacier:                      '#F4F8FB',
  sand:                         '#F4EBD9',
  beach:                        '#F4EBD9',
  aerodrome:                    stone[100],
  runway:                       stone[300],
  water:                        '#DDE3F4', // desaturated indigo
  zoo:                          brand.green[100],
  military:                     '#F5F2EE',
  // Tunnels — barely visible
  tunnel_other_casing:          stone[200],
  tunnel_minor_casing:          stone[200],
  tunnel_link_casing:           stone[200],
  tunnel_major_casing:          stone[300],
  tunnel_highway_casing:        stone[300],
  tunnel_other:                 stone[100],
  tunnel_minor:                 stone[100],
  tunnel_link:                  stone[100],
  tunnel_major:                 stone[100],
  tunnel_highway:               stone[100],
  pier:                         stone[200],
  buildings:                    stone[200],
  // Road casing + fill — calm
  minor_service_casing:         stone[200],
  minor_casing:                 stone[200],
  link_casing:                  stone[200],
  major_casing_late:            stone[300],
  highway_casing_late:          stone[300],
  other:                        stone[100],
  minor_service:                '#FFFFFF',
  minor_a:                      '#FFFFFF',
  minor_b:                      '#FFFFFF',
  link:                         '#FFFFFF',
  major_casing_early:           stone[300],
  major:                        '#FFFFFF',
  highway_casing_early:         stone[300],
  highway:                      '#FFFFFF',
  railway:                      stone[300],
  boundaries:                   stone[300],
  // Bridges — same casing approach as roads
  bridges_other_casing:         stone[200],
  bridges_minor_casing:         stone[200],
  bridges_link_casing:          stone[200],
  bridges_major_casing:         stone[300],
  bridges_highway_casing:       stone[300],
  bridges_other:                stone[100],
  bridges_minor:                '#FFFFFF',
  bridges_link:                 '#FFFFFF',
  bridges_major:                '#FFFFFF',
  bridges_highway:              '#FFFFFF',
  // Labels — stone for civilian, brand for emphasized
  roads_label_minor:            stone[500],
  roads_label_minor_halo:       stone[100],
  roads_label_major:            stone[700],
  roads_label_major_halo:       stone[100],
  ocean_label:                  '#7A8BB2',
  peak_label:                   stone[700],
  subplace_label:               stone[500],
  subplace_label_halo:          stone[100],
  city_label:                   stone[900],
  city_label_halo:              stone[100],
  state_label:                  stone[700],
  state_label_halo:             stone[100],
  country_label:                brand.ink,
  address_label:                stone[500],
  address_label_halo:           stone[100],
  regular:                      'Inter Regular',
  bold:                         'Inter Bold',
  italic:                       'Inter Italic',
} as Flavor;

/**
 * Build the INFINRG Standard `StyleSpecification`.
 *
 * @param sourceUrl  PMTiles URL — either remote (https://...) or local
 *                   (`pmtiles://...` when self-hosting via the protocol).
 * @param language   ISO label language. Default 'en'.
 */
export function buildInfinrgStyle(
  sourceUrl: string,
  language: string = 'en',
): StyleSpecification {
  const tileSource = sourceUrl.startsWith('pmtiles://')
    ? sourceUrl
    : `pmtiles://${sourceUrl}`;

  return {
    version: 8,
    glyphs:
      'https://protomaps.github.io/basemaps-assets/fonts/{fontstack}/{range}.pbf',
    sprite:
      'https://protomaps.github.io/basemaps-assets/sprites/v4/light',
    sources: {
      protomaps: {
        type: 'vector',
        url: tileSource,
        attribution:
          '<a href="https://protomaps.com">Protomaps</a> · <a href="https://openstreetmap.org">OSM</a>',
      },
    },
    layers: layers('protomaps', infinrgFlavor, { lang: language }),
  };
}

/** Hex tokens re-exported for deck.gl tinting against the basemap. */
export const styleTokens = {
  landBase:    stone[100],
  water:       '#DDE3F4',
  brandGreen:  brand.green[500],
  selectionLabel: brand.green[700],
  signalHalt:  signal.halt,
} as const;
