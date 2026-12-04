import { num } from './safeParse';
import type {
  MapPoint,
  MapArc,
  FeedstockCategory,
  FacilityRole,
  PricingContext,
  FinancialProjection,
  CognitiveBoard,
  AgentVerdict,
  InvestmentVerdict,
  FieldOperationsTask,
  MarketRelationTriplet,
  MarketGraph,
  ScenarioMeta,
  SelectedSiteMeta,
  StochasticBand,
  VerdictType,
  AgentStatus,
  TemporalPhase,
  CandidateRegistrySummary,
  DiscoveryApprovalState,
  DiscoveryCandidate,
  DiscoveryQuerySummary,
  DiscoverySite,
  SiteScoutSummary,
  ProviderAvailability,
  ProvenanceSummary,
  RunStageHealth,
  RunStageStatus,
  TribunalSummary,
  AnchoredSummary,
} from '@/types/dashboard';
import type { RunPaths } from '@/lib/dataResolver';
import type { LlmStatusPayload } from '@/lib/server/llmStatus';
import { validateSchemaVersion } from '@/lib/schemaVersion';

type JsonRecord = Record<string, unknown>;

// ─── Coordinate guard ────────────────────────────────────────────────────────
// Real data has corrupt UTM-meter values for some nodes (e.g. lat=190194.73).
// These must be dropped before reaching Deck.gl.
export function isValidWgs84(lat: unknown, lon: unknown): boolean {
  return (
    typeof lat === 'number' &&
    typeof lon === 'number' &&
    isFinite(lat) &&
    isFinite(lon) &&
    lat >= -90 && lat <= 90 &&
    lon >= -180 && lon <= 180
  );
}

function asRecord(value: unknown): JsonRecord {
  return typeof value === 'object' && value !== null ? value as JsonRecord : {};
}

function asString(value: unknown, fallback = ''): string {
  return typeof value === 'string' ? value : fallback;
}

function asNumber(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function asNullableNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function normalizeStageStatus(value: unknown): RunStageHealth {
  const lowered = String(value ?? '').trim().toLowerCase();
  if (['completed', 'ok', 'success', 'done'].includes(lowered)) return 'completed';
  if (['running', 'queued', 'in_progress', 'discovery_preflight'].includes(lowered)) return 'running';
  if (['warning', 'fallback', 'degraded'].includes(lowered)) return 'degraded';
  if (['error', 'failed', 'critical'].includes(lowered)) return 'error';
  if (['ready'].includes(lowered)) return 'ready';
  return 'idle';
}

function normalizedApprovalState(value: unknown): DiscoveryApprovalState {
  const lowered = String(value ?? '').trim().toLowerCase();
  if (lowered === 'approved') return 'approved';
  if (lowered === 'rejected') return 'rejected';
  if (lowered === 'needs_review') return 'needs_review';
  return 'pending_review';
}

function providerHealth(status: unknown): RunStageHealth {
  const lowered = String(status ?? '').trim().toLowerCase();
  if (['ok', 'configured', 'ready', 'completed'].includes(lowered)) return 'completed';
  if (['warning', 'fallback', 'unavailable', 'degraded', 'empty'].includes(lowered)) return 'degraded';
  if (['error', 'failed'].includes(lowered)) return 'error';
  return 'idle';
}

function oneLine(text: string | null | undefined): string {
  return String(text ?? '').replace(/\s+/g, ' ').trim();
}

function summarizeMemo(memo: string | null | undefined): string | null {
  const compact = oneLine(memo);
  if (!compact) return null;
  return compact.slice(0, 240);
}

// Phase 16 (G-23) — extract the `tonnage_seasonality` block. Returns
// `null` when missing; coerces unknown `verification_method` labels to
// `default` so the typed `SeasonalityMethod` union holds even if a
// future producer slips a new label through.
function extractSeasonalityProfile(raw: unknown): import('@/types/dashboard').SeasonalityProfile | null {
  if (!raw || typeof raw !== 'object') return null;
  const entry = asRecord(raw);
  const monthlyIndexRaw = Array.isArray(entry.monthly_index) ? entry.monthly_index : null;
  if (!monthlyIndexRaw || monthlyIndexRaw.length !== 12) return null;
  const monthlyIndex = monthlyIndexRaw.map((value) => {
    const n = Number(value);
    return Number.isFinite(n) ? n : 1.0;
  });
  const methodRaw = asString(entry.verification_method, 'default');
  const method: 'category_prior' | 'kg_blended' | 'default' | 'degraded' =
    methodRaw === 'category_prior' ||
    methodRaw === 'kg_blended' ||
    methodRaw === 'degraded'
      ? methodRaw
      : 'default';
  const peak = Number(entry.peak_month);
  const trough = Number(entry.trough_month);
  return {
    monthlyIndex,
    confidence: asNumber(entry.confidence, 0),
    verificationMethod: method,
    peakMonth: Number.isFinite(peak) && peak >= 1 && peak <= 12 ? Math.trunc(peak) : 1,
    troughMonth: Number.isFinite(trough) && trough >= 1 && trough <= 12 ? Math.trunc(trough) : 1,
    category: asString(entry.category, ''),
    countryIso2: asString(entry.country_iso2, '') || null,
    notes: asString(entry.notes, '') || null,
  };
}


// Phase 14 (G-21) — extract the verification block from one raw
// candidate. Returns `null` when the producer didn't attach one (i.e.
// the candidate wasn't in the top-N), so the UI can render thumbnails
// only when `verification` is non-null.
function extractVerificationBlock(raw: unknown): import('@/types/dashboard').VerificationBlock | null {
  if (!raw || typeof raw !== 'object') return null;
  const entry = asRecord(raw);
  const labelRaw = asString(entry.satellite_match, 'uncertain');
  // Coerce unknown labels to `uncertain` — the Python verifier
  // already normalizes, but a direct producer override could slip
  // through. The frontend type only allows the documented three.
  const label: 'likely_present' | 'uncertain' | 'absent' =
    labelRaw === 'likely_present' || labelRaw === 'absent' ? labelRaw : 'uncertain';
  const methodRaw = asString(entry.verification_method, 'offline_default');
  const method: 'satellite_vlm' | 'offline_default' | 'degraded' =
    methodRaw === 'satellite_vlm' || methodRaw === 'degraded' ? methodRaw : 'offline_default';
  return {
    satelliteMatch: label,
    detectedFootprintM2: asNullableNumber(entry.detected_footprint_m2),
    imageId: asString(entry.image_id, ''),
    capturedAt: asString(entry.captured_at, '') || null,
    thumbnailUrl: asString(entry.thumbnail_url, '') || null,
    verificationMethod: method,
    notes: asString(entry.notes, '') || null,
  };
}


function priorityFromScore(score: number | null): 'high' | 'medium' | 'low' {
  if (score == null) return 'medium';
  if (score >= 0.75) return 'high';
  if (score >= 0.45) return 'medium';
  return 'low';
}

function extractEvidenceMode(candidateRegistry: CandidateRegistrySummary, discoveryTotal: number): string {
  if (candidateRegistry.counts.approved > 0) return 'canonical + approved discoveries';
  if (candidateRegistry.counts.total > 0) return 'canonical + staged discoveries';
  if (discoveryTotal > 0) return 'canonical + inventory-grounded SiteScout';
  return 'canonical only';
}

function providerAvailabilityItem(
  provider: string,
  configured: boolean,
  status: RunStageHealth,
  message: string,
): ProviderAvailability {
  return { provider, configured, status, message };
}

function providerDisplayName(value: string | null | undefined): string | null {
  const normalized = String(value ?? '').trim().toLowerCase();
  if (!normalized) return null;
  if (normalized === 'brave_search') return 'Brave Search';
  if (normalized === 'google_places') return 'Google Places';
  if (normalized === 'duckduckgo') return 'DuckDuckGo fallback';
  if (normalized === 'feedstock_inventory') return 'Client inventory';
  if (normalized === 'brightdata_google_maps') return 'Bright Data Maps';
  return String(value);
}

// ─── Haversine distance (km) ─────────────────────────────────────────────────
function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

// ─── Transform feedstock POIs ────────────────────────────────────────────────
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function transformPois(raw: any): MapPoint[] {
  const pomeNodes: Record<string, number> = raw.pome_nodes ?? {};
  const poultryNodes: Record<string, number> = raw.poultry_nodes ?? {};
  const portNodes: string[] = raw.port_nodes ?? [];
  const namedSites: unknown[] = raw.named_sites ?? [];

  const seen = new Set<string>();
  const points: MapPoint[] = [];

  for (const site of namedSites) {
    const s = site as Record<string, unknown>;
    const rawNodeId = s.node_id as string;
    const pointId = (s.source_id as string | undefined) ?? rawNodeId;
    const lat = s.wgs84_lat as number;
    const lon = s.wgs84_lon as number;

    if (seen.has(pointId)) continue;
    if (!isValidWgs84(lat, lon)) continue;
    seen.add(pointId);

    const explicitCategory = String(s.category ?? '').toLowerCase();
    const isPort = portNodes.includes(rawNodeId) || explicitCategory === 'port';
    const isPoultry = explicitCategory === 'poultry' || !!poultryNodes[rawNodeId];
    const category: FeedstockCategory = isPort ? 'port' : isPoultry ? 'poultry' : 'pome';
    const capacity = (s.capacity as number | undefined) ?? pomeNodes[rawNodeId] ?? poultryNodes[rawNodeId];

    points.push({
      nodeId: pointId,
      name: s.name as string,
      lat,
      lon,
      category,
      capacityTons: capacity,
    });
  }

  return points;
}

// ─── Transform facility nodes ────────────────────────────────────────────────
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function transformFacilities(raw: any): MapPoint[] {
  const facilities: unknown[] = raw.facilities ?? [];

  return facilities
    .map((f) => {
      const fac = f as Record<string, unknown>;
      const lat = fac.wgs84_lat as number;
      const lon = fac.wgs84_lon as number;
      if (!isValidWgs84(lat, lon)) return null;

      const typeStr = String(fac.facility_type ?? '').toLowerCase();
      const facilityType: FacilityRole = typeStr.includes('master') ? 'master_hub' : 'satellite';
      const thermo = (fac.thermo_context ?? {}) as Record<string, number>;

      return {
        nodeId: fac.node_id as string,
        name: fac.display_name as string,
        lat,
        lon,
        category: facilityType,
        facilityType,
        isInsideSez: fac.is_inside_sez as boolean,
        isTdaAnchor: fac.is_tda_topological_anchor as boolean,
        capturedPomeTons: thermo.captured_pome_tons,
        capturedPoultryTons: thermo.captured_poultry_tons,
        predictedBiomethaneNm3y: thermo.predicted_biomethane_nm3_y,
        postTaxRoiPct: fac.post_tax_roi_pct as number,
        rank: fac.rank as number,
      } as MapPoint;
    })
    .filter((p): p is MapPoint => p !== null);
}

// ─── Synthesize arcs ─────────────────────────────────────────────────────────
// Nearest-neighbor assignment: each feedstock POI → closest facility (≤80km).
export function synthesizeArcs(
  feedstockPoints: MapPoint[],
  facilityPoints: MapPoint[],
  totalBiomassTons: number,
): MapArc[] {
  const arcs: MapArc[] = [];

  for (const poi of feedstockPoints) {
    if (poi.category === 'port') continue;
    let nearest: MapPoint | null = null;
    let minDist = Infinity;
    for (const fac of facilityPoints) {
      const d = haversineKm(poi.lat, poi.lon, fac.lat, fac.lon);
      if (d < minDist) { minDist = d; nearest = fac; }
    }
    if (nearest && minDist < 80) {
      arcs.push({
        sourceNodeId: poi.nodeId,
        targetNodeId: nearest.nodeId,
        sourceLat: poi.lat,
        sourceLon: poi.lon,
        targetLat: nearest.lat,
        targetLon: nearest.lon,
        arcType: 'feedstock_to_facility',
        weightTons: poi.capacityTons ?? 500,
      });
    }
  }

  const portNodes = feedstockPoints.filter((p) => p.category === 'port');
  const masterHub = facilityPoints.find((f) => f.facilityType === 'master_hub');
  if (masterHub && portNodes.length > 0) {
    for (const port of portNodes) {
      arcs.push({
        sourceNodeId: masterHub.nodeId,
        targetNodeId: port.nodeId,
        sourceLat: masterHub.lat,
        sourceLon: masterHub.lon,
        targetLat: port.lat,
        targetLon: port.lon,
        arcType: 'facility_to_port',
        weightTons: totalBiomassTons,
      });
    }
  }

  return arcs;
}

// ─── Transform financial projection ─────────────────────────────────────────
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function transformFinancial(masterPlan: any, bcp: any, pareto: any): FinancialProjection {
  // D-046: guard null inputs (masterPlan.financial_projection would throw on
  // null) and coerce numerics via num() so a present-but-non-numeric field is
  // an observable fallback, not a silent NaN KPI.
  const fp = masterPlan?.financial_projection ?? {};
  const stoch = pareto ?? fp.stochastic_metrics ?? {};

  const stochasticRoi: StochasticBand = {
    P10: num(stoch?.post_tax_roi_pct?.P10_pessimistic ?? fp.stochastic_metrics?.post_tax_roi_P10),
    P50: num(stoch?.post_tax_roi_pct?.P50_expected    ?? fp.stochastic_metrics?.post_tax_roi_P50 ?? fp.post_tax_roi_pct),
    P90: num(stoch?.post_tax_roi_pct?.P90_optimistic  ?? fp.stochastic_metrics?.post_tax_roi_P90),
  };

  const stochasticCapex: StochasticBand = {
    P10: num(stoch?.projected_capex_eur?.P10_optimistic),
    P50: num(stoch?.projected_capex_eur?.P50_expected    ?? fp.projected_capex_eur),
    P90: num(stoch?.projected_capex_eur?.P90_pessimistic),
  };

  const band = (fp.ci_marketability_band ?? bcp?.summary?.marketability_band ?? 'standard') as string;
  const normalizedBand = band.includes('premium') ? 'premium' : band.includes('low_carbon') ? 'low_carbon' : 'standard';

  const dcf = bcp?.dcf_analysis ?? null;
  const dcfStochIrr = dcf?.stochastic_irr;
  const dcfStochNpv = dcf?.stochastic_npv;

  const stochasticIrr: StochasticBand | undefined = dcfStochIrr
    ? { P10: dcfStochIrr.P10 ?? 0, P50: dcfStochIrr.P50 ?? 0, P90: dcfStochIrr.P90 ?? 0 }
    : undefined;

  const stochasticNpv: StochasticBand | undefined = dcfStochNpv
    ? { P10: dcfStochNpv.P10 ?? 0, P50: dcfStochNpv.P50 ?? 0, P90: dcfStochNpv.P90 ?? 0 }
    : undefined;

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const cashFlowSeries = dcf?.cash_flow_series?.map((row: any) => ({
    year:         row.year as number,
    label:        row.label as string,
    phase:        row.phase as 'DEVEX' | 'CAPEX' | 'Operations',
    netCf:        row.net_cf as number,
    discountedCf: row.discounted_cf as number,
    cumulativePv: row.cumulative_pv as number,
  })) ?? undefined;

  return {
    totalBiomassTons:         num(fp.total_biomass_tons),
    predictedBiomethaneNm3y:  num(bcp?.thermo_projection?.predicted_biomethane_nm3_y),
    projectedCapexEur:        num(fp.projected_capex_eur),
    projectedOpexEur:         num(fp.projected_opex_eur),
    projectedRevenueEur:      num(fp.projected_revenue_eur),
    postTaxRoiPct:            num(fp.post_tax_roi_pct),
    postTaxProfitEur:         num(fp.post_tax_profit_eur),
    stochasticRoi,
    stochasticCapex,
    estimatedCiScoreGco2eMj:  num(fp.estimated_ci_score_gco2e_mj),
    ciMarketabilityBand:      normalizedBand,
    irrPct:        dcf?.irr_pct ?? undefined,
    npvEur:        dcf?.npv_eur ?? undefined,
    paybackYears:  dcf?.payback_years ?? undefined,
    stochasticIrr,
    stochasticNpv,
    cashFlowSeries,
  };
}

// ─── Transform pricing ───────────────────────────────────────────────────────
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function transformPricing(bcr: any, masterPlan: any): PricingContext {
  const ctx = bcr?.pricing_context ?? masterPlan?.business_case_context?.pricing_context ?? {};
  const taxRaw = ctx.corporate_tax_rate_pct ?? 0.17;
  return {
    electricityPriceEurMwh:  ctx.electricity_price_eur_mwh ?? 175,
    co2PriceEurTon:          ctx.co2_price_eur_ton ?? 85,
    heatPriceEurMwh:         ctx.heat_price_eur_mwh ?? 35,
    corporateTaxRatePct:     taxRaw > 1 ? taxRaw : taxRaw * 100,
    ragAssisted:             ctx.rag_assisted ?? false,
    pomeGateFeeEurTon:       bcr?.synthetic_market_context?.pome_gate_fee_eur_ton ?? null,
    poultryGateFeeEurTon:    bcr?.synthetic_market_context?.poultry_gate_fee_eur_ton ?? null,
  };
}

// ─── Market graph helpers ─────────────────────────────────────────────────────

function parseTriplets(rawSection: string): MarketRelationTriplet[] {
  const regex = /\((.+?)\)\s*-\[(.+?)\]->\s*\((.+?)\)/g;
  const results: MarketRelationTriplet[] = [];
  let match;
  while ((match = regex.exec(rawSection)) !== null) {
    results.push({
      subject: match[1].trim(),
      predicate: match[2].trim(),
      object: match[3].trim(),
      raw: match[0],
    });
  }
  return results;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function extractMarketGraph(agentReports: any): MarketGraph | undefined {
  const rawSection: string =
    agentReports?.site_scout_agent?.data?.market_dynamics_section ??
    agentReports?.data_agent?.data?.market_dynamics_section ??
    '';
  if (!rawSection) return undefined;
  const triplets = parseTriplets(rawSection);
  return { triplets, rawSection };
}

// ─── Transform cognitive board ───────────────────────────────────────────────
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function transformCognitive(agentReports: any, verdictRaw: any, transcriptRaw: any): CognitiveBoard {
  const tribunal = agentReports?.debate_tribunal ?? {};
  const tribunalData = tribunal.data ?? {};
  const logistics = agentReports?.logistics_agent ?? {};

  const cfoAgent: AgentVerdict = {
    agentName: 'CFO Agent',
    recommendation: (tribunalData.cfo_final_position ?? 'CONDITIONAL') as VerdictType,
    summary: (tribunal.summary ?? '').slice(0, 500),
    status: mapStatusToCognitive(tribunal.status),
  };

  const riskAgent: AgentVerdict = {
    agentName: 'Risk Agent',
    recommendation: (tribunalData.risk_final_position ?? 'CONDITIONAL') as VerdictType,
    summary: (tribunal.summary ?? '').slice(0, 500),
    status: mapStatusToCognitive(tribunal.status),
  };

  const logisticsAgent: AgentVerdict = {
    agentName: logistics.agent_name ?? 'Logistics Agent',
    recommendation: logistics.status === 'ok' ? 'PROCEED' : logistics.status === 'warning' ? 'CONDITIONAL' : 'CONDITIONAL',
    summary: (logistics.summary ?? '').slice(0, 500),
    status: mapStatusToCognitive(logistics.status),
  };

  const chemistryRaw = agentReports?.chemistry_agent ?? {};
  const chemistryAgent: AgentVerdict = {
    agentName: chemistryRaw.agent_name ?? 'Chemistry Agent',
    recommendation: chemistryRaw.status === 'ok' ? 'PROCEED' : 'CONDITIONAL',
    summary: (chemistryRaw.summary ?? '').slice(0, 500),
    status: mapStatusToCognitive(chemistryRaw.status),
  };

  // Map field_operations_tasks from the raw verdict
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const fieldOperationsTasks: FieldOperationsTask[] = (verdictRaw?.field_operations_tasks ?? []).map((t: any) => ({
    target: String(t.target ?? 'Unknown'),
    coordinates: String(t.coordinates ?? 'Unknown'),
    action: String(t.action ?? ''),
  }));

  const investmentVerdict: InvestmentVerdict = {
    consensus:             (verdictRaw?.recommendation ?? 'CONDITIONAL') as VerdictType,
    consensusReached:      verdictRaw?.consensus_reached ?? false,
    roundsCompleted:       verdictRaw?.rounds_completed ?? 0,
    cfoFinalPosition:      (verdictRaw?.cfo_final_position ?? 'PROCEED') as VerdictType,
    riskFinalPosition:     (verdictRaw?.risk_final_position ?? 'HALT') as VerdictType,
    fieldOperationsTasks,
  };

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const debateTranscript = (Array.isArray(transcriptRaw) ? transcriptRaw : []).slice(0, 6).map((r: any) => ({
    round:                r.round ?? 0,
    role:                 r.role ?? 'cfo',
    recommendation:       (r.recommendation ?? 'PROCEED') as VerdictType,
    argumentSnippet:      (r.argument ?? '').slice(0, 300),
    dataCitations:        r.data_citations ?? [],
    fieldOperationsTasks: (r.field_operations_tasks ?? []).map((t: Record<string, unknown>) => ({
      target: String(t.target ?? 'Unknown'),
      coordinates: String(t.coordinates ?? 'Unknown'),
      action: String(t.action ?? ''),
    })) as FieldOperationsTask[],
  }));

  const marketGraph = extractMarketGraph(agentReports);

  return { cfoAgent, riskAgent, logisticsAgent, chemistryAgent, investmentVerdict, debateTranscript, marketGraph };
}

// ─── Transform scenario meta ─────────────────────────────────────────────────
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function transformMeta(cityName: string, citySlug: string, runRef: string, masterPlan: any, topo: any): ScenarioMeta {
  const selectedSiteRaw = masterPlan?.selected_site;
  const selectedSite: SelectedSiteMeta | null = selectedSiteRaw
    ? {
        executionMode: selectedSiteRaw.execution_mode ?? masterPlan?.execution_mode ?? undefined,
        anchorMode: selectedSiteRaw.anchor_mode ?? undefined,
        nodeId: String(selectedSiteRaw.node_id ?? ''),
        inputWgs84Lat: selectedSiteRaw.input_wgs84_lat ?? selectedSiteRaw.snapped_wgs84_lat ?? 0,
        inputWgs84Lon: selectedSiteRaw.input_wgs84_lon ?? selectedSiteRaw.snapped_wgs84_lon ?? 0,
        snappedWgs84Lat: selectedSiteRaw.snapped_wgs84_lat ?? selectedSiteRaw.input_wgs84_lat ?? 0,
        snappedWgs84Lon: selectedSiteRaw.snapped_wgs84_lon ?? selectedSiteRaw.input_wgs84_lon ?? 0,
        displayName: selectedSiteRaw.display_name ?? `Node ${selectedSiteRaw.node_id ?? ''}`,
        siteContextLabel: selectedSiteRaw.site_context_label ?? selectedSiteRaw.display_name ?? `Node ${selectedSiteRaw.node_id ?? ''}`,
        nearestNamedSiteName: selectedSiteRaw.nearest_named_site_name ?? null,
        nearestNamedSiteCategory: selectedSiteRaw.nearest_named_site_category ?? null,
        distanceToNamedSiteKm: selectedSiteRaw.distance_to_named_site_km ?? null,
        anchorPoiId: selectedSiteRaw.anchor_poi_id ?? undefined,
      }
    : null;

  return {
    cityName,
    citySlug,
    runRef,
    totalFacilities:         masterPlan?.total_facilities ?? 0,
    topologicalVoidRadiusKm: ((topo?.topological_void_radius_m ?? 0) / 1000),
    anchorNodeId:            topo?.recommended_anchor_node_id ?? '',
    executionMode:           masterPlan?.execution_mode ?? 'macro_region_hub_spoke',
    coverageRadiusM:         masterPlan?.coverage_radius_m ?? 15000,
    transportCostEurPerTonKm: masterPlan?.business_case_context?.transport_cost_eur_per_ton_km ?? undefined,
    selectedSite,
    elevationDataSource:     (topo?.elevation_data_source ?? 'synthetic') as 'real' | 'synthetic',
    elevationSourceCounts:   topo?.elevation_source_counts ?? undefined,
  };
}

function mapStatusToCognitive(status: unknown): AgentStatus {
  if (status === 'ok') return 'ok';
  if (status === 'critical') return 'critical';
  return 'warning';
}

// ─── Transform temporal roadmap ───────────────────────────────────────────────
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function transformTemporalRoadmap(masterPlan: any): TemporalPhase[] {
  const roadmap: unknown[] = masterPlan?.temporal_roadmap ?? [];
  const phases: TemporalPhase[] = [];
  const seen: string[] = [];

  for (const item of roadmap) {
    const r = item as Record<string, unknown>;
    const deployed = (r.facilities_deployed as string[]) ?? [];
    for (const id of deployed) {
      if (!seen.includes(id)) seen.push(id);
    }
    phases.push({
      phase:              r.phase as string,
      description:        r.description as string ?? '',
      hubNodeId:          r.hub_node_id as string ?? '',
      facilitiesDeployed: deployed,
      cumulativeNodeIds:  [...seen],
    });
  }

  return phases;
}

// ─── Candidate registry ──────────────────────────────────────────────────────
export function transformCandidateRegistry(raw: unknown): CandidateRegistrySummary {
  if (!raw) {
    return {
      status: 'ready',
      generatedAt: null,
      providerMessage: null,
      candidates: [],
      counts: { total: 0, approved: 0, rejected: 0, needsReview: 0, pendingReview: 0 },
    };
  }

  // Phase 13 (G-24) — refuse to render registries whose `schema_version`
  // is unknown to this build. The empty candidate list + degraded status
  // + `schemaVersion` block let the UI render a structured refusal
  // banner instead of mis-parsing fields the consumer doesn't understand.
  const versionStatus = validateSchemaVersion(raw, 'maps_candidate_registry');
  if (!versionStatus.accepted) {
    return {
      status: 'degraded',
      generatedAt: null,
      providerMessage: versionStatus.reason,
      candidates: [],
      counts: { total: 0, approved: 0, rejected: 0, needsReview: 0, pendingReview: 0 },
      schemaVersion: {
        accepted: false,
        observed: versionStatus.observed,
        reason: versionStatus.reason,
        knownVersions: [...versionStatus.knownVersions],
      },
    };
  }

  const record = asRecord(raw);
  const rawCandidates = Array.isArray(record.candidates) ? record.candidates : [];
  const candidates: DiscoveryCandidate[] = rawCandidates.map((item, idx) => {
    const entry = asRecord(item);
    const confidence = asNullableNumber(entry.confidence_score ?? entry.confidence ?? null);
    const priority = priorityFromScore(confidence);
    return {
      candidateId: asString(entry.candidate_id, `candidate-${idx + 1}`),
      companyName: asString(entry.company_name ?? entry.name, 'Unnamed candidate'),
      category: asString(entry.category, 'unknown'),
      locationLabel: asString(entry.location_label ?? entry.city ?? entry.address, 'Unknown location'),
      lat: asNullableNumber(entry.lat),
      lon: asNullableNumber(entry.lon),
      estimatedWasteTonsMonthly: asNullableNumber(entry.estimated_waste_tons_monthly ?? entry.estimated_tons_monthly),
      wasteRelevance: asNullableNumber(entry.waste_relevance_score ?? entry.waste_relevance),
      confidence,
      priority,
      approvalState: normalizedApprovalState(entry.approval_state),
      sourceType: asString(entry.source_type, 'maps_provider'),
      provider: asString(entry.provider, 'brightdata_google_maps'),
      evidenceLink: asString(entry.evidence_link ?? entry.map_link, '') || null,
      matchedQueries: Array.isArray(entry.matched_queries) ? entry.matched_queries.map((value) => String(value)) : [],
      treatability: asString(entry.treatability, '') || null,
      handlingDifficulty: asString(entry.handling_difficulty, '') || null,
      reasoning: asString(entry.reasoning, 'No qualification reasoning recorded.'),
      verification: extractVerificationBlock(entry.verification),
      tonnageSeasonality: extractSeasonalityProfile(entry.tonnage_seasonality),
    };
  });

  const counts = {
    total: candidates.length,
    approved: candidates.filter((candidate) => candidate.approvalState === 'approved').length,
    rejected: candidates.filter((candidate) => candidate.approvalState === 'rejected').length,
    needsReview: candidates.filter((candidate) => candidate.approvalState === 'needs_review').length,
    pendingReview: candidates.filter((candidate) => candidate.approvalState === 'pending_review').length,
  };

  const provider = asRecord(record.provider);
  const providerStatus = normalizeStageStatus(record.status ?? provider.status ?? (candidates.length > 0 ? 'completed' : 'degraded'));

  return {
    status: providerStatus,
    generatedAt: asString(record.generated_at, '') || null,
    providerMessage: asString(record.message ?? provider.message, '') || null,
    candidates,
    counts,
    schemaVersion: {
      accepted: true,
      observed: versionStatus.observed,
      reason: versionStatus.reason,
    },
  };
}

// ─── SiteScout summary ───────────────────────────────────────────────────────
export function transformSiteScout(rawPoiRegistry: unknown, candidateRegistry: CandidateRegistrySummary, llmStatus: LlmStatusPayload): SiteScoutSummary {
  const registry = asRecord(rawPoiRegistry);
  const discovery = asRecord(registry.site_scout_discovery);
  const counts = asRecord(discovery.counts);
  const rawNamedSites = Array.isArray(registry.named_sites) ? registry.named_sites : [];
  const matchedSites: DiscoverySite[] = rawNamedSites
    .map((site) => asRecord(site))
    .filter((site) => Boolean(site.site_scout_discovered))
    .map((site) => ({
      sourceId: asString(site.source_id, asString(site.node_id)),
      name: asString(site.name, 'Unnamed site'),
      category: asString(site.category, 'unknown'),
      lat: asNumber(site.wgs84_lat),
      lon: asNumber(site.wgs84_lon),
      distanceKm: asNullableNumber(site.site_scout_distance_km),
      matchedQueries: Array.isArray(site.site_scout_queries) ? site.site_scout_queries.map((value) => String(value)) : [],
      sourceType: asString(site.source_file, 'inventory_grounded'),
      approvalState: null,
      confidence: null,
      priority: null,
      evidenceLink: null,
      reasoning: null,
    }));

  const supplementalSites: DiscoverySite[] = (Array.isArray(discovery.supplemental_sites) ? discovery.supplemental_sites : [])
    .map((site) => asRecord(site))
    .map((site) => ({
      sourceId: asString(site.source_id),
      name: asString(site.name, 'Supplemental discovery'),
      category: asString(site.category, 'unknown'),
      lat: asNumber(site.lat),
      lon: asNumber(site.lon),
      distanceKm: asNullableNumber(site.distance_km),
      matchedQueries: Array.isArray(site.matched_queries) ? site.matched_queries.map((value) => String(value)) : [],
      sourceType: asString(site.provider, 'inventory_grounded'),
      approvalState: null,
      confidence: null,
      priority: null,
      evidenceLink: null,
      reasoning: null,
    }));

  const querySummaries: DiscoveryQuerySummary[] = (Array.isArray(discovery.query_summaries) ? discovery.query_summaries : [])
    .map((item) => asRecord(item))
    .map((item) => {
      return {
        query: asString(item.query, 'Unknown query'),
        candidateCount: asNumber(item.candidate_count),
        providerStatus: asString(item.provider_status, 'unknown'),
        message: asString(item.message, '') || null,
        poiProvider: providerDisplayName(asString(item.poi_provider ?? item.provider, '') || null),
        poiProviderStatus: asString(item.poi_provider_status, '') || null,
        poiProviderMessage: asString(item.poi_provider_message, '') || null,
        webSearchProvider: providerDisplayName(asString(item.web_search_provider, '') || null),
        webSearchStatus: asString(item.web_search_status, '') || null,
        webSearchMessage: asString(item.web_search_message, '') || null,
        webSearchPrimaryProvider: providerDisplayName(asString(item.web_search_primary_provider, '') || null),
        webSearchPrimaryStatus: asString(item.web_search_primary_status, '') || null,
        webSearchPrimaryMessage: asString(item.web_search_primary_message, '') || null,
        webSearchFallbackProvider: providerDisplayName(asString(item.web_search_fallback_provider, '') || null),
        fallbackProvider: providerDisplayName(asString(item.fallback_provider, '') || null),
        fallbackStatus: asString(item.fallback_status, '') || null,
        fallbackMessage: asString(item.fallback_message, '') || null,
      };
    });

  const googleProvider = asRecord(discovery.provider);
  const webSearch = asRecord(discovery.web_search);
  const brightDataConfigured = candidateRegistry.providerMessage ? !/missing|not configured/i.test(candidateRegistry.providerMessage) : false;
  const brightDataStatus = candidateRegistry.status === 'ready' && candidateRegistry.counts.total === 0
    ? 'degraded'
    : candidateRegistry.status;
  const bravePrimary = asRecord(webSearch.primary_availability);
  const webSearchStatus = asString(webSearch.status, '') || asString(bravePrimary.status, 'idle');
  const webSearchConfigured = Boolean(bravePrimary.configured) || querySummaries.some((item) => item.webSearchProvider === 'duckduckgo');
  const webSearchMessage =
    asString(webSearch.message, '') ||
    querySummaries.map((item) => item.webSearchMessage).find((value) => Boolean(value)) ||
    asString(bravePrimary.message, 'Web-search provider status is unavailable.');
  const inventoryFallbackUsed = Boolean(discovery.inventory_fallback_used);
  const inventoryFallbackMessage = inventoryFallbackUsed
    ? querySummaries.map((item) => item.fallbackMessage).find((value) => Boolean(value)) ?? 'Client inventory fallback was used for anchored discovery.'
    : 'Inventory fallback was not required for anchored discovery.';
  const providerAvailability: ProviderAvailability[] = [
    providerAvailabilityItem(
      'Brave Search',
      webSearchConfigured,
      providerHealth(webSearchStatus),
      webSearchMessage,
    ),
    providerAvailabilityItem(
      'Google Places',
      Boolean(googleProvider.configured),
      providerHealth(googleProvider.status),
      asString(googleProvider.message, 'Google Places provider status is unavailable.'),
    ),
    providerAvailabilityItem(
      'Bright Data Maps',
      brightDataConfigured,
      brightDataStatus,
      candidateRegistry.providerMessage ?? 'Maps candidate registry has not been generated yet.',
    ),
    providerAvailabilityItem(
      'Inventory fallback',
      true,
      inventoryFallbackUsed ? 'completed' : 'ready',
      inventoryFallbackMessage,
    ),
    providerAvailabilityItem(
      'LLM qualification',
      llmStatus.activeProvider !== 'none',
      llmStatus.status === 'error' ? 'error' : llmStatus.status === 'warning' ? 'degraded' : 'completed',
      llmStatus.message,
    ),
  ];

  const totalSites = asNumber(counts.total_sites, matchedSites.length + supplementalSites.length);
  const summaryStatus: RunStageHealth =
    candidateRegistry.counts.total > 0 || totalSites > 0
      ? providerAvailability.some((provider) => provider.status === 'error' || provider.status === 'degraded')
        ? 'degraded'
        : 'completed'
      : 'ready';

  const headline =
    candidateRegistry.counts.total > 0
      ? `${candidateRegistry.counts.total} staged discovery candidates prepared for review.`
      : totalSites > 0
        ? `${totalSites} SiteScout discoveries recovered from the anchored inventory sweep.`
        : 'SiteScout has not generated staged candidates for this run yet.';

  return {
    status: summaryStatus,
    headline,
    counts: {
      totalSites,
      matchedNamedSites: asNumber(counts.matched_named_sites, matchedSites.length),
      supplementalSites: asNumber(counts.supplemental_sites, supplementalSites.length),
      stagedCandidates: candidateRegistry.counts.total,
      approvedCandidates: candidateRegistry.counts.approved,
    },
    querySummaries,
    matchedSites,
    supplementalSites,
    providerAvailability,
  };
}

// ─── Tribunal summary ────────────────────────────────────────────────────────
export function transformTribunalSummary(agentReports: unknown, verdictRaw: unknown, finalMemo: string | null): TribunalSummary {
  const reports = asRecord(agentReports);
  const verdict = asRecord(verdictRaw);
  const tribunalReport = asRecord(reports.debate_tribunal);
  const recommendation = asString(verdict.recommendation, '');

  if (!recommendation) {
    return {
      status: 'ready',
      verdict: null,
      consensusStatus: 'Not run',
      cfoPosition: null,
      riskPosition: null,
      topObjections: [],
      memoAvailable: false,
      memoSnippet: null,
      lastUpdated: null,
    };
  }

  const riskFlags = Array.isArray(verdict.risk_flags) ? verdict.risk_flags.map((value) => String(value)) : [];
  const conditions = Array.isArray(verdict.conditions) ? verdict.conditions.map((value) => String(value)) : [];
  const topObjections = [...riskFlags, ...conditions].slice(0, 4);

  return {
    status: 'completed',
    verdict: recommendation as VerdictType,
    consensusStatus: verdict.consensus_reached ? 'Consensus reached' : `No consensus after ${asNumber(verdict.rounds_completed)} rounds`,
    cfoPosition: asString(verdict.cfo_final_position, '') as VerdictType | null,
    riskPosition: asString(verdict.risk_final_position, '') as VerdictType | null,
    topObjections,
    memoAvailable: Boolean(finalMemo),
    memoSnippet: summarizeMemo(finalMemo),
    lastUpdated: asString(tribunalReport.updated_at ?? tribunalReport.at, '') || null,
  };
}

// ─── Provenance ──────────────────────────────────────────────────────────────
export function transformProvenance(
  masterPlan: unknown,
  runManifest: unknown,
  runStatus: unknown,
  rawPoiRegistry: unknown,
  candidateRegistry: CandidateRegistrySummary,
  llmStatus: LlmStatusPayload,
  paths: RunPaths,
): ProvenanceSummary {
  const masterPlanRecord = asRecord(masterPlan);
  const manifest = asRecord(runManifest);
  const status = asRecord(runStatus);
  const selectedSite = asRecord(masterPlanRecord.selected_site);
  const discovery = asRecord(asRecord(rawPoiRegistry).site_scout_discovery);
  const discoveryProvider = asRecord(discovery.provider);
  const discoveryWebSearch = asRecord(discovery.web_search);
  const discoveryWebPrimary = asRecord(discoveryWebSearch.primary_availability);
  const anchorSite = asRecord(manifest.anchor_site ?? status.anchor_site);
  const discoveryTotal = asNumber(asRecord(discovery.counts).total_sites);

  const providerAvailability: ProviderAvailability[] = [
    providerAvailabilityItem(
      'Pipeline runtime',
      true,
      normalizeStageStatus(status.state ?? manifest.status ?? 'idle'),
      asString(status.current_stage ?? manifest.current_stage, 'No pipeline status available.'),
    ),
    providerAvailabilityItem(
      'Brave Search',
      Boolean(discoveryWebPrimary.configured),
      providerHealth(asString(discoveryWebSearch.status, asString(discoveryWebPrimary.status, 'idle'))),
      asString(discoveryWebSearch.message, asString(discoveryWebPrimary.message, 'Brave Search status is unavailable.')),
    ),
    providerAvailabilityItem(
      'Google Places',
      Boolean(discoveryProvider.configured),
      providerHealth(discoveryProvider.status),
      asString(discoveryProvider.message, 'Google Places provider status is unavailable.'),
    ),
    providerAvailabilityItem(
      'Bright Data Maps',
      candidateRegistry.status !== 'ready' || candidateRegistry.counts.total > 0,
      candidateRegistry.status,
      candidateRegistry.providerMessage ?? 'Maps provider has not yet generated staged candidates.',
    ),
    providerAvailabilityItem(
      'LLM provider',
      llmStatus.activeProvider !== 'none',
      llmStatus.status === 'error' ? 'error' : llmStatus.status === 'warning' ? 'degraded' : 'completed',
      llmStatus.message,
    ),
    providerAvailabilityItem(
      'Geocoding / snapping',
      true,
      selectedSite.node_id ? 'completed' : 'degraded',
      selectedSite.node_id
        ? `Anchor snapped to node ${selectedSite.node_id}.`
        : 'Selected-site snapping metadata is missing from the master plan.',
    ),
  ];

  const knownDegradations = providerAvailability
    .filter((item) => item.status === 'degraded' || item.status === 'error')
    .map((item) => `${item.provider}: ${item.message}`);

  return {
    evidenceMode: extractEvidenceMode(candidateRegistry, discoveryTotal),
    optimizerInputMode:
      candidateRegistry.counts.approved > 0
        ? 'Canonical inventory + approved staged candidates'
        : 'Canonical inventory only',
    anchorInput: anchorSite.lat && anchorSite.lon
      ? { lat: asNumber(anchorSite.lat), lon: asNumber(anchorSite.lon) }
      : null,
    anchorSnap: selectedSite.node_id
      ? {
          nodeId: asString(selectedSite.node_id),
          lat: asNumber(selectedSite.snapped_wgs84_lat ?? selectedSite.input_wgs84_lat),
          lon: asNumber(selectedSite.snapped_wgs84_lon ?? selectedSite.input_wgs84_lon),
          nearestNamedSiteName: asString(selectedSite.nearest_named_site_name, '') || null,
        }
      : null,
    artifactsUsed: [
      paths.masterPlan.split(/[\\/]/).slice(-1)[0],
      paths.businessCaseProjection.split(/[\\/]/).slice(-1)[0],
      paths.poiRegistry.split(/[\\/]/).slice(-1)[0],
      paths.runManifest.split(/[\\/]/).slice(-1)[0],
      paths.runStatus.split(/[\\/]/).slice(-1)[0],
      candidateRegistry.counts.total > 0 ? paths.mapsCandidateRegistry.split(/[\\/]/).slice(-1)[0] : '',
      candidateRegistry.counts.total > 0 ? paths.finalMemo.split(/[\\/]/).slice(-1)[0] : '',
    ].filter(Boolean),
    providerAvailability,
    knownDegradations,
  };
}

// ─── Run stages ──────────────────────────────────────────────────────────────
export function transformRunStages(
  runStatus: unknown,
  siteScout: SiteScoutSummary,
  tribunalSummary: TribunalSummary,
  provenance: ProvenanceSummary,
): RunStageStatus[] {
  const status = asRecord(runStatus);
  const pipelineStatus = normalizeStageStatus(status.state ?? status.status ?? 'idle');

  return [
    {
      stage: 'pipeline',
      label: 'Unified Pipeline',
      status: pipelineStatus,
      detail: asString(status.current_stage, 'No pipeline status available.'),
      updatedAt: asString(status.updated_at, '') || null,
      degradedReason: pipelineStatus === 'error' ? asString(status.error_message, '') || 'Pipeline reported an error.' : null,
    },
    {
      stage: 'siteScout',
      label: 'SiteScout Discovery',
      status: siteScout.status,
      detail: siteScout.headline,
      updatedAt: null,
      degradedReason:
        provenance.knownDegradations.find((item) => item.toLowerCase().includes('bright data')) ??
        provenance.knownDegradations.find((item) => item.toLowerCase().includes('brave')) ??
        provenance.knownDegradations.find((item) => item.toLowerCase().includes('duckduckgo')) ??
        null,
    },
    {
      stage: 'tribunal',
      label: 'Investment Tribunal',
      status: tribunalSummary.status,
      detail:
        tribunalSummary.verdict
          ? `${tribunalSummary.verdict} • ${tribunalSummary.consensusStatus}`
          : 'Tribunal has not been run for this anchored portfolio yet.',
      updatedAt: tribunalSummary.lastUpdated ?? null,
      degradedReason: null,
    },
  ];
}

// ─── Anchored summary ────────────────────────────────────────────────────────
export function transformAnchoredSummary(
  meta: ScenarioMeta,
  financial: FinancialProjection,
  siteScout: SiteScoutSummary,
  tribunalSummary: TribunalSummary,
  provenance: ProvenanceSummary,
): AnchoredSummary {
  const anchorLabel = meta.selectedSite?.siteContextLabel || meta.selectedSite?.displayName || 'the anchored site';
  const irr = financial.irrPct != null ? `${financial.irrPct.toFixed(1)}% IRR` : 'portfolio IRR pending';
  const npv = financial.npvEur != null ? `EUR ${(financial.npvEur / 1_000_000).toFixed(1)}M NPV` : 'NPV pending';
  const recommendationBadge =
    tribunalSummary.verdict === 'PROCEED'
      ? 'proceed'
      : tribunalSummary.verdict === 'HALT'
        ? 'halt'
        : tribunalSummary.verdict === 'CONDITIONAL'
          ? 'conditional'
          : 'analysis';

  return {
    executiveSummary:
      `${anchorLabel} is being evaluated as the protected Phase 0 hub of the anchored expansion portfolio. ` +
      `The current canonical economics indicate ${irr} and ${npv} for the full 15-year network.`,
    whyAnchored:
      meta.selectedSite
        ? `The optimizer keeps Phase 0 fixed at ${anchorLabel} (node ${meta.selectedSite.nodeId}) while later phases stay stochastic.`
        : 'The anchored execution path is active, but selected-site metadata is incomplete.',
    siteScoutDelta:
      siteScout.counts.stagedCandidates > 0
        ? `SiteScout added ${siteScout.counts.stagedCandidates} staged discovery candidates, with ${siteScout.counts.approvedCandidates} already approved for future optimizer use.`
        : siteScout.counts.totalSites > 0
          ? `SiteScout recovered ${siteScout.counts.totalSites} nearby resource signals from the inventory-grounded anchored sweep.`
          : 'SiteScout has not produced staged discoveries for this run yet.',
    tribunalDelta:
      tribunalSummary.verdict
        ? `Tribunal view: ${tribunalSummary.verdict}. ${tribunalSummary.consensusStatus}.`
        : 'Tribunal has not yet reviewed this anchored portfolio.',
    recommendationBadge,
    nextActions: [
      siteScout.counts.stagedCandidates > 0
        ? 'Review staged discovery candidates and approve only the sources worth promoting into optimizer inputs for the next anchored rerun.'
        : 'Run a maps sweep to stage external discoveries around the anchor before re-running the pipeline.',
      tribunalSummary.verdict
        ? 'Use the tribunal objections to sharpen the anchor narrative and data-readiness case.'
        : 'Run the tribunal on the current anchored run to stress-test the portfolio before presenting it.',
      provenance.optimizerInputMode.includes('approved')
        ? 'Re-run the anchored pipeline with approved discoveries to quantify the economic delta.'
        : 'Keep the current run as the canonical baseline until promoted discoveries are approved.',
    ],
  };
}
