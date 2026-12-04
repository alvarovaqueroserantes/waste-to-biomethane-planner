export interface ScenarioSummary {
  scenarioId: string;
  label: string;
  description?: string;
  defaultAnchorSite?: { lat: number; lon: number } | null;
  defaultAnchorLabel?: string | null;
  defaultSearchRadiusKm: number;
  defaultMapCenter?: { lat: number; lon: number } | null;
  mode?: string;
  isPoc?: boolean;
}

export interface ScenarioCatalogResponse {
  defaultScenarioId: string | null;
  scenarios: ScenarioSummary[];
  error?: string;
}

export const DEFAULT_SITE_SCENARIO: ScenarioSummary = {
  scenarioId: 'single_site_demo',
  label: 'Client Single-Site PoC',
  description: 'Anchored single-site biomethane assessment around the selected industrial location.',
  defaultAnchorSite: {
    lat: 10.16001,
    lon: 20.55711,
  },
  defaultAnchorLabel: 'Example Site reference site',
  defaultSearchRadiusKm: 50,
  defaultMapCenter: {
    lat: 10.16001,
    lon: 20.55711,
  },
  mode: 'anchored_single_site',
  isPoc: true,
};

export const DEFAULT_SCENARIO_CATALOG: ScenarioCatalogResponse = {
  defaultScenarioId: DEFAULT_SITE_SCENARIO.scenarioId,
  scenarios: [DEFAULT_SITE_SCENARIO],
};
