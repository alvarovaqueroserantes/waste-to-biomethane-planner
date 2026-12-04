/**
 * TD-007 — unit coverage for `synthesizeArcs`.
 *
 * `synthesizeArcs` assigns each feedstock POI to its nearest facility
 * (within 80 km) and emits port arcs from the master hub. The map
 * visualization is wrong if either assignment is wrong, so we pin the
 * contract here.
 */
import { describe, it, expect } from 'vitest';
import { synthesizeArcs } from '@/lib/transformers';
import type { MapPoint } from '@/types/dashboard';

const point = (overrides: Partial<MapPoint>): MapPoint =>
  ({
    nodeId: overrides.nodeId ?? 'p',
    name: overrides.name ?? 'p',
    lat: overrides.lat ?? 0,
    lon: overrides.lon ?? 0,
    category: overrides.category ?? 'pome',
    ...overrides,
  } as MapPoint);

describe('synthesizeArcs', () => {
  it('assigns each feedstock POI to its nearest facility', () => {
    const feedstocks = [
      point({ nodeId: 'poi-a', category: 'pome', lat: 1.80, lon: 20.5, capacityTons: 250 }),
    ];
    const facilities = [
      point({
        nodeId: 'fac-near',
        category: 'master_hub',
        facilityType: 'master_hub',
        lat: 1.81,
        lon: 20.5,
      }),
      point({
        nodeId: 'fac-far',
        category: 'satellite',
        facilityType: 'satellite',
        lat: 2.20,
        lon: 104.00,
      }),
    ];
    const arcs = synthesizeArcs(feedstocks, facilities, 1_000);
    const feedstockArcs = arcs.filter((a) => a.arcType === 'feedstock_to_facility');
    expect(feedstockArcs).toHaveLength(1);
    expect(feedstockArcs[0].sourceNodeId).toBe('poi-a');
    expect(feedstockArcs[0].targetNodeId).toBe('fac-near');
  });

  it('drops POIs whose nearest facility is further than 80km', () => {
    const feedstocks = [
      point({ nodeId: 'poi-a', category: 'pome', lat: 0, lon: 0 }),
    ];
    const facilities = [
      // ~1100 km north of equator — well past the 80 km guard.
      point({ nodeId: 'fac-far', facilityType: 'master_hub', lat: 10, lon: 0 }),
    ];
    const arcs = synthesizeArcs(feedstocks, facilities, 1_000);
    expect(arcs.filter((a) => a.arcType === 'feedstock_to_facility')).toHaveLength(0);
  });

  it('uses the POI capacity as the arc weight; falls back to 500 tons when missing', () => {
    const feedstocks = [
      point({ nodeId: 'a', category: 'pome', lat: 0, lon: 0, capacityTons: 123 }),
      point({ nodeId: 'b', category: 'pome', lat: 0, lon: 0 }),
    ];
    const facilities = [
      point({ nodeId: 'fac', facilityType: 'master_hub', lat: 0.001, lon: 0.001 }),
    ];
    const arcs = synthesizeArcs(feedstocks, facilities, 0);
    const weights = arcs
      .filter((a) => a.arcType === 'feedstock_to_facility')
      .map((a) => a.weightTons)
      .sort((x, y) => x - y);
    expect(weights).toEqual([123, 500]);
  });

  it('emits facility-to-port arcs from the master hub to every port', () => {
    const feedstocks = [
      point({ nodeId: 'port-1', category: 'port', lat: 1.30, lon: 20.98957 }),
      point({ nodeId: 'port-2', category: 'port', lat: 1.31, lon: 21.08665 }),
    ];
    const facilities = [
      point({ nodeId: 'fac', facilityType: 'master_hub', lat: 1.80, lon: 20.5 }),
    ];
    const arcs = synthesizeArcs(feedstocks, facilities, 12_345);
    const portArcs = arcs.filter((a) => a.arcType === 'facility_to_port');
    expect(portArcs).toHaveLength(2);
    expect(portArcs.every((a) => a.sourceNodeId === 'fac')).toBe(true);
    expect(portArcs.every((a) => a.weightTons === 12_345)).toBe(true);
  });

  it('does not emit port arcs when no master hub is present', () => {
    const feedstocks = [point({ nodeId: 'port-1', category: 'port', lat: 1.30, lon: 20.98957 })];
    const facilities = [point({ nodeId: 'sat', facilityType: 'satellite', lat: 1.80, lon: 20.5 })];
    const arcs = synthesizeArcs(feedstocks, facilities, 1000);
    expect(arcs.filter((a) => a.arcType === 'facility_to_port')).toHaveLength(0);
  });

  it('skips port nodes in the feedstock-to-facility assignment loop', () => {
    const feedstocks = [
      point({ nodeId: 'port-1', category: 'port', lat: 1.30, lon: 20.98957 }),
    ];
    const facilities = [
      point({ nodeId: 'fac', facilityType: 'master_hub', lat: 1.31, lon: 21.08665 }),
    ];
    const arcs = synthesizeArcs(feedstocks, facilities, 1000);
    // Only the port arc; the port-as-feedstock arc should NOT exist.
    expect(arcs.filter((a) => a.arcType === 'feedstock_to_facility')).toHaveLength(0);
    expect(arcs.filter((a) => a.arcType === 'facility_to_port')).toHaveLength(1);
  });
});
