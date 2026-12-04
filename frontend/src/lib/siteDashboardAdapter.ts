import type {
  DashboardPayload,
  DiscoveryApprovalState,
  FeedstockCategory,
  FinancialProjection,
  MapArc,
  MapPoint,
  RunStageHealth,
  TemporalPhase,
  VerdictType,
  QualitySignals,
} from '@/types/dashboard';

type JsonRecord = Record<string, unknown>;

export interface SiteDiscoveryCandidate {
  candidate_id: string;
  company_name: string;
  category: string;
  location_label: string;
  lat?: number | null;
  lon?: number | null;
  estimated_waste_tons_monthly?: number | null;
  waste_relevance_score?: number | null;
  confidence_score?: number | null;
  contact_priority?: string | null;
  treatability?: string | null;
  handling_difficulty?: string | null;
  matched_queries?: string[];
  approval_state?: DiscoveryApprovalState | string | null;
  provider?: string | null;
  source_type?: string | null;
  evidence_link?: string | null;
  scoring_mode?: string | null;
  reasoning?: string | null;
  thermo_role?: string | null;
  optimizer_category?: string | null;
  matched_target_id?: string | null;
}

export interface SiteDashboardResponse {
  runRef: string;
  status?: string | null;
  // TD-004 — scenario identity is now supplied by the backend so the
  // adapter never needs to hardcode a Region A-CountryC label. These are
  // optional for backwards-compat with older `/dashboard` payloads.
  scenarioId?: string | null;
  cityName?: string | null;
  citySlug?: string | null;
  site: {
    label: string;
    lat: number;
    lon: number;
    sourceType: string;
    sourceValue: string;
    searchRadiusKm: number;
  };
  coverage: JsonRecord;
  qualitySignals?: QualitySignals;
  providers: Array<{ provider: string; configured: boolean; status: string; message: string }>;
  provenance: {
    artifacts?: Array<{ artifactId: string; path: string; exists: boolean }>;
    knownDegradations?: string[];
    externalMapsProvider?: string | null;
    inventoryFallbackUsed?: boolean;
    graphPreflight?: JsonRecord;
    topologyBackendExpected?: string | null;
    providerHealth?: Array<{ provider: string; configured: boolean; status: string; message: string }>;
    operatingProfile?: JsonRecord;
  };
  discovery: {
    status?: string | null;
    provider?: JsonRecord;
    inventoryFallback?: JsonRecord;
    counts?: JsonRecord;
    querySummaries?: JsonRecord[];
    candidates?: SiteDiscoveryCandidate[];
    graphPreflight?: JsonRecord;
    providerHealth?: Array<{ provider: string; configured: boolean; status: string; message: string }>;
  };
  map: {
    anchor: {
      nodeId: string;
      inputLat: number;
      inputLon: number;
      snappedLat: number;
      snappedLon: number;
      nearestNamedSiteName?: string | null;
      distanceToNamedSiteKm?: number | null;
    };
    sources: Array<{
      id: string;
      name: string;
      category: string;
      lat: number;
      lon: number;
      capacityTons: number;
      provider: string;
      siteScoutDiscovered: boolean;
      mapsCandidatePromoted: boolean;
    }>;
    facilities: Array<{
      nodeId: string;
      name: string;
      lat: number;
      lon: number;
      role: string;
      rank?: number | null;
    }>;
  };
  optimizer: {
    status?: string | null;
    executionMode?: string | null;
    financialProjection?: JsonRecord;
    temporalRoadmap?: Array<{ phase?: string; description?: string }>;
  };
  thermo: JsonRecord;
  businessCase: {
    summary?: JsonRecord;
    pricingContext?: JsonRecord;
    sensitivityPareto?: JsonRecord;
    dcf?: JsonRecord;
  };
  tribunal: {
    recommendation?: VerdictType | string | null;
    consensusReached?: boolean | null;
    roundsCompleted?: number | null;
    memo?: string | null;
    audit?: JsonRecord;
    policyDecisions?: JsonRecord[];
  };
  runTrace?: {
    state?: string | null;
    currentStage?: string | null;
    progress?: number | null;
    stages?: Array<{ stageId: string; label: string; status: string; durationSeconds?: number | null; details?: JsonRecord }>;
  };
  explainability?: {
    executiveSummary?: string;
    whyThisNetwork?: {
      headline?: string;
      bullets?: string[];
      facilityCards?: Array<{ facilityName: string; phase: string; captures: string; whyItMatters: string; businessImpact: string }>;
    };
    sensitivityNarratives?: string[];
    nextBestActions?: string[];
    sourceProviderSummary?: JsonRecord;
  };
  generatedAt?: string;
}

function asNumber(value: unknown, fallback = 0): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function asString(value: unknown, fallback = ''): string {
  return typeof value === 'string' && value.trim() ? value : fallback;
}

function normalizeFeedstockCategory(category: string): FeedstockCategory {
  const normalized = category.toLowerCase();
  if (normalized.includes('poultry') || normalized.includes('chicken')) return 'poultry';
  if (normalized.includes('port')) return 'port';
  return 'pome';
}

function normalizeFacilityRole(role: string): 'master_hub' | 'satellite' {
  return role.toLowerCase().includes('master') || role.toLowerCase().includes('hub') ? 'master_hub' : 'satellite';
}

function normalizeHealth(value: unknown): RunStageHealth {
  const status = asString(value, 'idle').toLowerCase();
  if (['completed', 'ok', 'ready'].includes(status)) return 'completed';
  if (['running', 'queued', 'in_progress'].includes(status)) return 'running';
  if (['degraded', 'warning'].includes(status)) return 'degraded';
  if (['failed', 'error'].includes(status)) return 'error';
  return 'idle';
}

function buildMapPoints(dashboard: SiteDashboardResponse): MapPoint[] {
  const facilityPoints = dashboard.map.facilities.map((facility, index) => {
    const role = normalizeFacilityRole(facility.role || (index === 0 ? 'master_hub' : 'satellite'));
    return {
      nodeId: facility.nodeId || `facility-${index}`,
      name: facility.name || `Facility ${index + 1}`,
      lat: asNumber(facility.lat),
      lon: asNumber(facility.lon),
      category: role,
      facilityType: role,
      rank: facility.rank ?? index + 1,
    } satisfies MapPoint;
  });

  const anchorLat = dashboard.map.anchor.snappedLat || dashboard.map.anchor.inputLat || dashboard.site.lat;
  const anchorLon = dashboard.map.anchor.snappedLon || dashboard.map.anchor.inputLon || dashboard.site.lon;
  const anchorPoint: MapPoint = {
    nodeId: dashboard.map.anchor.nodeId || 'anchored-site',
    name: dashboard.site.label || 'Anchored site',
    lat: asNumber(anchorLat),
    lon: asNumber(anchorLon),
    category: 'master_hub',
    facilityType: 'master_hub',
    isTdaAnchor: true,
  };

  const hasAnchorFacility = facilityPoints.some((point) => point.nodeId === anchorPoint.nodeId);
  const sourcePoints = dashboard.map.sources.map((source) => ({
    nodeId: source.id || source.name,
    name: source.name || 'Feedstock source',
    lat: asNumber(source.lat),
    lon: asNumber(source.lon),
    category: normalizeFeedstockCategory(source.category),
    capacityTons: asNumber(source.capacityTons),
  }) satisfies MapPoint);

  const candidatePoints = (dashboard.discovery.candidates ?? [])
    .filter((candidate) => candidate.lat != null && candidate.lon != null)
    .map((candidate) => ({
      nodeId: candidate.candidate_id,
      name: candidate.company_name || candidate.location_label || candidate.candidate_id,
      lat: asNumber(candidate.lat),
      lon: asNumber(candidate.lon),
      category: normalizeFeedstockCategory(candidate.category || 'pome'),
      capacityTons: asNumber(candidate.estimated_waste_tons_monthly),
      isDiscoveryCandidate: true,
    }) satisfies MapPoint);

  return [...(hasAnchorFacility ? [] : [anchorPoint]), ...facilityPoints, ...sourcePoints, ...candidatePoints];
}

function buildMapArcs(dashboard: SiteDashboardResponse, points: MapPoint[]): MapArc[] {
  const hub = points.find((point) => point.category === 'master_hub') ?? points[0];
  if (!hub) return [];
  return dashboard.map.sources.map((source) => ({
    sourceNodeId: source.id || source.name,
    targetNodeId: hub.nodeId,
    sourceLat: asNumber(source.lat),
    sourceLon: asNumber(source.lon),
    targetLat: hub.lat,
    targetLon: hub.lon,
    arcType: 'feedstock_to_facility',
    weightTons: Math.max(asNumber(source.capacityTons), 1),
  }));
}

function buildTemporalPhases(dashboard: SiteDashboardResponse, facilityPoints: MapPoint[]): TemporalPhase[] {
  const roadmap = dashboard.optimizer.temporalRoadmap ?? [];
  if (!roadmap.length) {
    return [{
      phase: 'Phase 0',
      description: 'Anchored hub evaluation for the selected mill.',
      hubNodeId: facilityPoints[0]?.nodeId ?? 'anchored-site',
      facilitiesDeployed: facilityPoints.map((point) => point.nodeId),
      cumulativeNodeIds: facilityPoints.map((point) => point.nodeId),
    }];
  }
  return roadmap.map((phase, index) => {
    const deployed = facilityPoints.slice(0, Math.max(1, index + 1)).map((point) => point.nodeId);
    return {
      phase: phase.phase ?? `Phase ${index + 1}`,
      description: phase.description ?? 'Deployment phase',
      hubNodeId: deployed[0] ?? 'anchored-site',
      facilitiesDeployed: deployed,
      cumulativeNodeIds: deployed,
    };
  });
}

export function siteDashboardToDashboardPayload(dashboard: SiteDashboardResponse): DashboardPayload {
  const mapPoints = buildMapPoints(dashboard);
  const facilityPoints = mapPoints.filter((point) => point.category === 'master_hub' || point.category === 'satellite');
  const financialRaw = dashboard.optimizer.financialProjection ?? {};
  const summary = dashboard.businessCase.summary ?? {};
  const dcf = dashboard.businessCase.dcf ?? {};
  const financial: FinancialProjection = {
    totalBiomassTons: asNumber(financialRaw.total_biomass_tons ?? dashboard.thermo.acceptedVolumeTons),
    predictedBiomethaneNm3y: asNumber(financialRaw.predicted_biomethane_nm3_y ?? dashboard.thermo.predictedBiomethaneNm3y),
    projectedCapexEur: asNumber(financialRaw.projected_capex_eur),
    projectedOpexEur: asNumber(financialRaw.projected_opex_eur),
    projectedRevenueEur: asNumber(financialRaw.projected_revenue_eur),
    postTaxRoiPct: asNumber(financialRaw.post_tax_roi_pct ?? summary.post_tax_roi_pct),
    postTaxProfitEur: asNumber(financialRaw.post_tax_profit_eur),
    stochasticRoi: { P10: 0, P50: 0, P90: 0 },
    stochasticCapex: { P10: 0, P50: 0, P90: 0 },
    estimatedCiScoreGco2eMj: asNumber(financialRaw.estimated_ci_score_gco2e_mj),
    ciMarketabilityBand: 'standard',
    irrPct: asNumber(dcf.irr_pct ?? financialRaw.irr_pct),
    npvEur: asNumber(summary.npv_eur ?? dcf.npv_eur ?? financialRaw.npv_eur),
    paybackYears: asNumber(dcf.payback_years ?? financialRaw.payback_years),
  };

  const runStatus = normalizeHealth(dashboard.runTrace?.state ?? dashboard.discovery.status);
  // TD-004 — pull scenario identity from the backend payload first. Fall back
  // to the historical Region A-CountryC values only when the backend hasn't
  // upgraded yet, so deployments mid-rollout still render correctly.
  const cityName = dashboard.cityName ?? 'Region A-CountryC Macro Region';
  const citySlug = dashboard.citySlug ?? 'region_a_countryc_macro_region';
  return {
    meta: {
      cityName,
      citySlug,
      runRef: dashboard.runRef,
      totalFacilities: facilityPoints.length,
      topologicalVoidRadiusKm: 0,
      anchorNodeId: dashboard.map.anchor.nodeId || 'anchored-site',
      executionMode: dashboard.optimizer.executionMode ?? undefined,
      coverageRadiusM: Math.max(asNumber(dashboard.site.searchRadiusKm, 50) * 1000, 1000),
      selectedSite: {
        nodeId: dashboard.map.anchor.nodeId || 'anchored-site',
        inputWgs84Lat: asNumber(dashboard.map.anchor.inputLat || dashboard.site.lat),
        inputWgs84Lon: asNumber(dashboard.map.anchor.inputLon || dashboard.site.lon),
        snappedWgs84Lat: asNumber(dashboard.map.anchor.snappedLat || dashboard.site.lat),
        snappedWgs84Lon: asNumber(dashboard.map.anchor.snappedLon || dashboard.site.lon),
        displayName: dashboard.site.label,
        siteContextLabel: dashboard.site.label,
        nearestNamedSiteName: dashboard.map.anchor.nearestNamedSiteName ?? null,
        distanceToNamedSiteKm: dashboard.map.anchor.distanceToNamedSiteKm ?? null,
      },
      elevationDataSource: 'real',
    },
    mapPoints,
    mapArcs: buildMapArcs(dashboard, mapPoints),
    pricing: {
      electricityPriceEurMwh: asNumber(dashboard.businessCase.pricingContext?.electricity_price_eur_mwh),
      co2PriceEurTon: asNumber(dashboard.businessCase.pricingContext?.co2_price_eur_ton),
      heatPriceEurMwh: 0,
      corporateTaxRatePct: 0,
      ragAssisted: false,
      pomeGateFeeEurTon: dashboard.businessCase.pricingContext?.pome_gate_fee_eur_ton as number | null ?? null,
      poultryGateFeeEurTon: dashboard.businessCase.pricingContext?.poultry_gate_fee_eur_ton as number | null ?? null,
    },
    financial,
    cognitive: {
      cfoAgent: { agentName: 'CFO Agent', recommendation: 'CONDITIONAL', summary: 'Awaiting full tribunal detail.', status: 'warning' },
      riskAgent: { agentName: 'Risk Agent', recommendation: 'CONDITIONAL', summary: 'Awaiting full tribunal detail.', status: 'warning' },
      logisticsAgent: { agentName: 'Logistics Agent', recommendation: 'CONDITIONAL', summary: 'Review transport density on the map.', status: 'warning' },
      chemistryAgent: { agentName: 'Chemistry Agent', recommendation: 'CONDITIONAL', summary: 'Review thermo constraints before approval.', status: 'warning' },
      investmentVerdict: {
        consensus: (dashboard.tribunal.recommendation as VerdictType) ?? 'CONDITIONAL',
        consensusReached: Boolean(dashboard.tribunal.consensusReached),
        roundsCompleted: dashboard.tribunal.roundsCompleted ?? 0,
        cfoFinalPosition: 'CONDITIONAL',
        riskFinalPosition: 'CONDITIONAL',
        fieldOperationsTasks: [],
      },
      debateTranscript: [],
    },
    temporalPhases: buildTemporalPhases(dashboard, facilityPoints),
    devex: null,
    gasUpgrading: {
      upgradingCapexEur: null,
      upgradingOpexEurYearly: null,
      gasUpgradingEquipmentEur: null,
      thiopaqEur: null,
      h2sThresholdPpm: 0,
      techNote: 'Site decision room adapter payload.',
    },
    runStages: [
      {
        stage: 'pipeline',
        label: 'Anchored Pipeline',
        status: runStatus,
        detail: dashboard.runTrace?.currentStage ?? 'Pipeline state is derived from the selected run.',
      },
      {
        stage: 'siteScout',
        label: 'SiteScout Discovery',
        status: normalizeHealth(dashboard.discovery.status),
        detail: `${asNumber(dashboard.discovery.counts?.total_candidates)} staged candidates.`,
      },
      {
        stage: 'tribunal',
        label: 'Investment Tribunal',
        status: dashboard.tribunal.recommendation ? 'completed' : 'idle',
        detail: dashboard.tribunal.recommendation ? `${dashboard.tribunal.recommendation}` : 'Tribunal has not reviewed this run yet.',
      },
    ],
    provenance: {
      evidenceMode: dashboard.provenance.inventoryFallbackUsed ? 'External evidence degraded with inventory fallback' : 'External provider evidence',
      optimizerInputMode: 'SiteDashboardResponse v2',
      anchorInput: { lat: dashboard.site.lat, lon: dashboard.site.lon },
      anchorSnap: {
        nodeId: dashboard.map.anchor.nodeId || 'anchored-site',
        lat: dashboard.map.anchor.snappedLat || dashboard.site.lat,
        lon: dashboard.map.anchor.snappedLon || dashboard.site.lon,
        nearestNamedSiteName: dashboard.map.anchor.nearestNamedSiteName ?? null,
      },
      artifactsUsed: (dashboard.provenance.artifacts ?? []).map((artifact) => artifact.artifactId),
      providerAvailability: dashboard.providers.map((provider) => ({
        provider: provider.provider,
        configured: provider.configured,
        status: normalizeHealth(provider.status),
        message: provider.message,
      })),
      knownDegradations: dashboard.provenance.knownDegradations ?? [],
    },
    anchoredSummary: {
      executiveSummary: dashboard.explainability?.executiveSummary ?? `${dashboard.site.label} is being evaluated as the anchored hub.`,
      whyAnchored: dashboard.explainability?.whyThisNetwork?.headline ?? 'The optimizer is protecting the selected mill as the phase-zero hub.',
      siteScoutDelta: `${asNumber(dashboard.discovery.counts?.total_candidates)} staged candidates.`,
      tribunalDelta: dashboard.tribunal.recommendation ? `Tribunal view: ${dashboard.tribunal.recommendation}` : 'Tribunal pending.',
      recommendationBadge: dashboard.tribunal.recommendation === 'PROCEED' ? 'proceed' : dashboard.tribunal.recommendation === 'HALT' ? 'halt' : dashboard.tribunal.recommendation === 'CONDITIONAL' ? 'conditional' : 'analysis',
      nextActions: dashboard.explainability?.nextBestActions ?? [],
    },
    siteScout: {
      status: normalizeHealth(dashboard.discovery.status),
      headline: `${asNumber(dashboard.discovery.counts?.total_candidates)} external candidates staged.`,
      counts: {
        totalSites: asNumber(dashboard.discovery.counts?.total_candidates),
        matchedNamedSites: asNumber(dashboard.discovery.counts?.provider_candidates),
        supplementalSites: asNumber(dashboard.discovery.counts?.inventory_candidates),
        stagedCandidates: asNumber(dashboard.discovery.counts?.total_candidates),
        approvedCandidates: asNumber(dashboard.discovery.counts?.approved),
      },
      querySummaries: [],
      matchedSites: [],
      supplementalSites: [],
      providerAvailability: [],
    },
    tribunalSummary: {
      status: dashboard.tribunal.recommendation ? 'completed' : 'idle',
      verdict: (dashboard.tribunal.recommendation as VerdictType) ?? null,
      consensusStatus: dashboard.tribunal.consensusReached ? 'consensus reached' : 'consensus pending',
      cfoPosition: null,
      riskPosition: null,
      topObjections: [],
      memoAvailable: Boolean(dashboard.tribunal.memo),
      memoSnippet: dashboard.tribunal.memo?.slice(0, 360) ?? null,
    },
    candidateRegistry: {
      status: normalizeHealth(dashboard.discovery.status),
      providerMessage: asString(dashboard.discovery.provider?.message),
      candidates: (dashboard.discovery.candidates || []).map((c) => ({
        candidateId: c.candidate_id,
        companyName: c.company_name,
        category: normalizeFeedstockCategory(c.category || 'pome'),
        locationLabel: Object.keys(c).includes('location_label') ? c.location_label : 'Unknown location',
        lat: asNumber(c.lat),
        lon: asNumber(c.lon),
        estimatedWasteTonsMonthly: asNumber(c.estimated_waste_tons_monthly),
        wasteRelevance: asNumber(c.waste_relevance_score),
        confidence: asNumber(c.confidence_score),
        priority: ['high', 'medium', 'low'].includes(String(c.contact_priority)) ? c.contact_priority as 'high' | 'medium' | 'low' : 'medium',
        approvalState: (c.approval_state as DiscoveryApprovalState) || 'pending_review',
        sourceType: asString(c.source_type, 'unknown'),
        provider: asString(c.provider, 'unknown'),
        evidenceLink: c.evidence_link ?? null,
        matchedQueries: Array.isArray(c.matched_queries) ? c.matched_queries : [],
        treatability: c.treatability ?? null,
        handlingDifficulty: c.handling_difficulty ?? null,
        reasoning: c.reasoning || '',
        verification: null,
        tonnageSeasonality: null,
      })),
      counts: {
        total: asNumber(dashboard.discovery.counts?.total_candidates),
        approved: asNumber(dashboard.discovery.counts?.approved),
        rejected: asNumber(dashboard.discovery.counts?.rejected),
        needsReview: asNumber(dashboard.discovery.counts?.needs_review),
        pendingReview: asNumber(dashboard.discovery.counts?.pending_review),
      },
    },
    qualitySignals: dashboard.qualitySignals,
    generatedAt: dashboard.generatedAt ?? new Date().toISOString(),
  };
}
