import type { ScenarioCatalogResponse } from '@/lib/defaultScenario';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { fetchJson } from './errors';

export interface SiteRequest {
  mode: 'anchored_single_site';
  scenarioId?: string | null;
  sourceRunRef?: string | null;
  site: {
    label?: string | null;
    lat: number;
    lon: number;
    source_type?: string;
    source_value?: string;
  };
  searchRadiusKm: number;
  providers: {
    maps: boolean;
    web: boolean;
    rag: boolean;
    llm: boolean;
  };
  options: {
    runSiteScout: boolean;
    runThermo: boolean;
    runTribunal: boolean;
    runMonteCarlo?: boolean;
  };
  testingMode?: boolean;
}

export interface SiteRunResponse {
  runRef?: string;
  jobId?: string;
  started?: boolean;
  mode?: string;
  status?: string;
  policyDecisions?: Array<Record<string, unknown>>;
}

export interface ArtifactCatalogItem {
  artifactId?: string;
  path?: string;
  uri?: string;
  exists?: boolean;
  mediaType?: string;
  bytes?: number;
  sha256?: string;
}

export interface ArtifactCatalogResponse {
  runRef?: string;
  artifacts?: ArtifactCatalogItem[];
  catalog?: ArtifactCatalogItem[];
  error?: string;
}

export interface SemanticAuditResponse {
  runRef?: string;
  audit?: Record<string, unknown>;
  consensus?: Record<string, unknown>;
  evidenceCoverage?: Record<string, unknown>;
  scores?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface WhatIfPayload {
  gate_fee_delta_eur_ton?: number | null;
  capex_delta_pct?: number | null;
  electricity_price_delta_eur_mwh?: number | null;
  carbon_price_delta_eur_ton?: number | null;
  feedstock_availability_delta_pct?: number | null;
  prompt?: string | null;
}

export interface SiteScoutUpdate {
  candidateId: string;
  approvalState: 'pending_review' | 'approved' | 'rejected' | 'needs_review';
}

export interface SiteScoutResponse {
  data?: {
    status?: string;
    candidates?: unknown[];
    counts?: Record<string, unknown>;
  } | null;
  runRef?: string | null;
  jobId?: string;
  started?: boolean;
  generated?: boolean;
  error?: string;
}

export async function getScenarios(): Promise<ScenarioCatalogResponse> {
  return fetchJson<ScenarioCatalogResponse>('/api/scenarios', undefined, 'Could not load scenarios');
}

export async function getSiteDashboard(runRef: string): Promise<SiteDashboardResponse> {
  return fetchJson<SiteDashboardResponse>(
    `/api/site/runs/${encodeURIComponent(runRef)}/dashboard`,
    undefined,
    'Could not load site dashboard',
  );
}

export async function startSiteRun(payload: SiteRequest): Promise<SiteRunResponse> {
  return fetchJson<SiteRunResponse>(
    '/api/site/runs',
    { method: 'POST', body: JSON.stringify(payload) },
    'Could not start site run',
  );
}

export async function getSiteArtifacts(runRef: string): Promise<ArtifactCatalogResponse> {
  return fetchJson<ArtifactCatalogResponse>(
    `/api/site/runs/${encodeURIComponent(runRef)}/artifacts`,
    undefined,
    'Could not load artifacts',
  );
}

export async function getSemanticAudit(runRef: string): Promise<SemanticAuditResponse> {
  return fetchJson<SemanticAuditResponse>(
    `/api/runs/${encodeURIComponent(runRef)}/semantic-audit`,
    undefined,
    'Could not load semantic audit',
  );
}

export async function runWhatIf(runRef: string, payload: WhatIfPayload): Promise<Record<string, unknown>> {
  return fetchJson<Record<string, unknown>>(
    `/api/site/runs/${encodeURIComponent(runRef)}/what-if`,
    { method: 'POST', body: JSON.stringify(payload) },
    'Could not run what-if simulation',
  );
}

export async function runSiteScout(runRef: string, testingMode: boolean): Promise<SiteScoutResponse> {
  return fetchJson<SiteScoutResponse>(
    '/api/site_scout',
    {
      method: 'POST',
      body: JSON.stringify({
        action: 'maps_sweep',
        runRef,
        testingMode,
        providers: { maps: true, web: true, rag: !testingMode, llm: !testingMode },
      }),
    },
    'Could not start SiteScout',
  );
}

export async function updateSiteScoutReviews(runRef: string, updates: SiteScoutUpdate[]): Promise<SiteScoutResponse> {
  return fetchJson<SiteScoutResponse>(
    '/api/site_scout',
    { method: 'POST', body: JSON.stringify({ action: 'update_reviews', runRef, updates }) },
    'Could not update candidate reviews',
  );
}

export async function startTribunal(runRef: string, testingMode: boolean): Promise<SiteRunResponse> {
  return fetchJson<SiteRunResponse>(
    '/api/agentic',
    { method: 'POST', body: JSON.stringify({ runRef, testingMode }) },
    'Could not start AI tribunal',
  );
}
