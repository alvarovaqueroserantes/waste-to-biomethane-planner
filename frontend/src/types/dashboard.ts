// ─── Geospatial atoms ────────────────────────────────────────────────────────

export type FeedstockCategory = 'pome' | 'poultry' | 'port';
export type FacilityRole = 'master_hub' | 'satellite';
export type VerdictType = 'PROCEED' | 'CONDITIONAL' | 'HALT';
export type MarketabilityBand = 'premium' | 'low_carbon' | 'standard' | string;
export type AgentStatus = 'ok' | 'warning' | 'critical';
export type RunStageHealth = 'idle' | 'ready' | 'running' | 'completed' | 'degraded' | 'error';
export type DiscoveryApprovalState = 'pending_review' | 'approved' | 'rejected' | 'needs_review';

export interface MapPoint {
  nodeId: string;
  name: string;
  lat: number;
  lon: number;
  category: FeedstockCategory | FacilityRole;
  capacityTons?: number;
  isDiscoveryCandidate?: boolean;
  // Facility-only fields
  facilityType?: FacilityRole;
  isInsideSez?: boolean;
  isTdaAnchor?: boolean;
  capturedPomeTons?: number;
  capturedPoultryTons?: number;
  predictedBiomethaneNm3y?: number;
  postTaxRoiPct?: number;
  rank?: number;
}

export interface MapArc {
  sourceNodeId: string;
  targetNodeId: string;
  sourceLat: number;
  sourceLon: number;
  targetLat: number;
  targetLon: number;
  arcType: 'feedstock_to_facility' | 'facility_to_port';
  weightTons: number;
}

// ─── Temporal roadmap ─────────────────────────────────────────────────────────

export interface TemporalPhase {
  phase: string;
  description: string;
  hubNodeId: string;
  facilitiesDeployed: string[];
  cumulativeNodeIds: string[];
}

// ─── Financial / KPI ─────────────────────────────────────────────────────────

export interface StochasticBand {
  P10: number;
  P50: number;
  P90: number;
}

export interface PricingContext {
  electricityPriceEurMwh: number;
  co2PriceEurTon: number;
  heatPriceEurMwh: number;
  corporateTaxRatePct: number;
  ragAssisted: boolean;
  pomeGateFeeEurTon: number | null;
  poultryGateFeeEurTon: number | null;
}

// ─── DCF cash flow series ────────────────────────────────────────────────────

export interface DCFCashFlowYear {
  year: number;
  label: string;
  phase: 'DEVEX' | 'CAPEX' | 'Operations';
  netCf: number;
  discountedCf: number;
  cumulativePv: number;
}

export interface FinancialProjection {
  totalBiomassTons: number;
  predictedBiomethaneNm3y: number;
  projectedCapexEur: number;
  projectedOpexEur: number;
  projectedRevenueEur: number;
  postTaxRoiPct: number;
  postTaxProfitEur: number;
  stochasticRoi: StochasticBand;
  stochasticCapex: StochasticBand;
  estimatedCiScoreGco2eMj: number;
  ciMarketabilityBand: MarketabilityBand;
  // DCF analysis fields (present when dcf_calculator has run)
  irrPct?: number;
  npvEur?: number;
  paybackYears?: number;
  stochasticIrr?: StochasticBand;
  stochasticNpv?: StochasticBand;
  cashFlowSeries?: DCFCashFlowYear[];
}

// ─── DEVEX schedule ───────────────────────────────────────────────────────────

export interface DevexLineItem {
  activity: string;
  costEur: number;
}

export interface DevexSchedule {
  totalDevexEur: number;
  internalCostEur: number;
  externalCostEur: number;
  items: DevexLineItem[];
  source: string;
}

// ─── Gas upgrading / H₂S ─────────────────────────────────────────────────────

export interface GasUpgradingContext {
  upgradingCapexEur: number | null;
  upgradingOpexEurYearly: number | null;
  gasUpgradingEquipmentEur: number | null;
  thiopaqEur: number | null;
  h2sThresholdPpm: number;
  techNote: string;
}

// ─── Field operations & market intelligence ──────────────────────────────────

export interface FieldOperationsTask {
  target: string;
  coordinates: string;
  action: string;
}

export interface MarketRelationTriplet {
  subject: string;
  predicate: string;
  object: string;
  raw: string;
}

export interface MarketGraph {
  triplets: MarketRelationTriplet[];
  rawSection: string;
}

// ─── Agentic board ───────────────────────────────────────────────────────────

export interface AgentVerdict {
  agentName: string;
  recommendation: VerdictType;
  summary: string;
  status: AgentStatus;
}

export interface DebateRound {
  round: number;
  role: 'cfo' | 'risk';
  recommendation: VerdictType;
  argumentSnippet: string;
  dataCitations: string[];
  fieldOperationsTasks?: FieldOperationsTask[];
}

export interface InvestmentVerdict {
  consensus: VerdictType;
  consensusReached: boolean;
  roundsCompleted: number;
  cfoFinalPosition: VerdictType;
  riskFinalPosition: VerdictType;
  fieldOperationsTasks: FieldOperationsTask[];
}

export interface CognitiveBoard {
  cfoAgent: AgentVerdict;
  riskAgent: AgentVerdict;
  logisticsAgent: AgentVerdict;
  chemistryAgent: AgentVerdict;
  investmentVerdict: InvestmentVerdict;
  debateTranscript: DebateRound[];
  marketGraph?: MarketGraph;
}

// ─── Scenario metadata ───────────────────────────────────────────────────────

export interface SelectedSiteMeta {
  executionMode?: string;
  anchorMode?: string;
  nodeId: string;
  inputWgs84Lat: number;
  inputWgs84Lon: number;
  snappedWgs84Lat: number;
  snappedWgs84Lon: number;
  displayName: string;
  siteContextLabel: string;
  nearestNamedSiteName?: string | null;
  nearestNamedSiteCategory?: string | null;
  distanceToNamedSiteKm?: number | null;
  anchorPoiId?: string;
}

export interface ScenarioMeta {
  cityName: string;
  citySlug: string;
  runRef: string;
  totalFacilities: number;
  topologicalVoidRadiusKm: number;
  anchorNodeId: string;
  executionMode?: string;
  coverageRadiusM: number;
  transportCostEurPerTonKm?: number;
  selectedSite?: SelectedSiteMeta | null;
  elevationDataSource: 'real' | 'synthetic';
  elevationSourceCounts?: { cache: number; local_dem: number; synthetic: number };
}

export interface RunStageStatus {
  stage: 'pipeline' | 'siteScout' | 'tribunal';
  label: string;
  status: RunStageHealth;
  detail: string;
  updatedAt?: string | null;
  degradedReason?: string | null;
}

export interface ProviderAvailability {
  provider: string;
  configured: boolean;
  status: RunStageHealth;
  message: string;
}

export interface ProvenanceSummary {
  evidenceMode: string;
  optimizerInputMode: string;
  anchorInput: {
    lat: number;
    lon: number;
  } | null;
  anchorSnap: {
    nodeId: string;
    lat: number;
    lon: number;
    nearestNamedSiteName?: string | null;
  } | null;
  artifactsUsed: string[];
  providerAvailability: ProviderAvailability[];
  knownDegradations: string[];
  providerHealth?: Array<{ provider: string; configured: boolean; status: RunStageHealth; message: string }>;
  graphPreflight?: {
    status?: string | null;
    expectedBackend?: string | null;
    fallbackBackend?: string | null;
    reason?: string | null;
    cacheReusePossible?: boolean | null;
  };
  topologyBackendExpected?: string | null;
}

export interface DiscoveryQuerySummary {
  query: string;
  candidateCount: number;
  providerStatus: string;
  message?: string | null;
  poiProvider?: string | null;
  poiProviderStatus?: string | null;
  poiProviderMessage?: string | null;
  webSearchProvider?: string | null;
  webSearchStatus?: string | null;
  webSearchMessage?: string | null;
  webSearchPrimaryProvider?: string | null;
  webSearchPrimaryStatus?: string | null;
  webSearchPrimaryMessage?: string | null;
  webSearchFallbackProvider?: string | null;
  fallbackProvider?: string | null;
  fallbackStatus?: string | null;
  fallbackMessage?: string | null;
  providerAttempts?: Array<{ provider: string; configured?: boolean; status?: string; message?: string; strategy?: string }>;
}

export interface DiscoverySite {
  sourceId: string;
  name: string;
  category: string;
  lat: number;
  lon: number;
  distanceKm: number | null;
  matchedQueries: string[];
  sourceType: string;
  confidence?: number | null;
  priority?: string | null;
  approvalState?: DiscoveryApprovalState | null;
  evidenceLink?: string | null;
  reasoning?: string | null;
}

export interface SiteScoutSummary {
  status: RunStageHealth;
  headline: string;
  counts: {
    totalSites: number;
    matchedNamedSites: number;
    supplementalSites: number;
    stagedCandidates: number;
    approvedCandidates: number;
  };
  querySummaries: DiscoveryQuerySummary[];
  matchedSites: DiscoverySite[];
  supplementalSites: DiscoverySite[];
  providerAvailability: ProviderAvailability[];
}

// Phase 14 (G-21) — satellite/VLM verification block. Documented label
// set: `likely_present` | `uncertain` | `absent`. Other producer-side
// labels are coerced to `uncertain` by the Python verifier so the
// frontend never has to handle unknown values.
export type SatelliteMatchLabel = 'likely_present' | 'uncertain' | 'absent';

export interface VerificationBlock {
  satelliteMatch: SatelliteMatchLabel;
  detectedFootprintM2: number | null;
  imageId: string;
  capturedAt: string | null;
  thumbnailUrl: string | null;
  verificationMethod: 'satellite_vlm' | 'offline_default' | 'degraded';
  notes: string | null;
}

export interface DiscoveryCandidate {
  candidateId: string;
  companyName: string;
  category: string;
  locationLabel: string;
  lat: number | null;
  lon: number | null;
  estimatedWasteTonsMonthly: number | null;
  wasteRelevance: number | null;
  confidence: number | null;
  priority: 'high' | 'medium' | 'low';
  approvalState: DiscoveryApprovalState;
  sourceType: string;
  provider: string;
  evidenceLink: string | null;
  matchedQueries: string[];
  treatability: string | null;
  handlingDifficulty: string | null;
  reasoning: string;
  // Phase 14 (G-21) — present only on top-N candidates; the rest of the
  // list is `null` so the UI knows "no verification was attempted".
  verification: VerificationBlock | null;
  // Phase 16 (G-23) — every candidate carries a `tonnage_seasonality`
  // block. For categories outside the documented G-23 set (`pome`,
  // `food_waste`, `poultry`) the `verificationMethod` is `default` and
  // the monthly index is uniform — the UI can show a "no seasonal
  // model" badge when this is the case.
  tonnageSeasonality: SeasonalityProfile | null;
}

// Phase 16 (G-23) — `SeasonalityProfile` block per the documented
// Pydantic shape (length-12 `monthlyIndex` with mean 1.0 + confidence)
// plus three operational extensions (`verificationMethod`,
// `peakMonth`, `troughMonth`). Downstream consumers (DCF, Monte Carlo)
// multiply annual tonnage by `monthlyIndex` directly.
export type SeasonalityMethod =
  | 'category_prior'
  | 'kg_blended'
  | 'default'
  | 'degraded';

export interface SeasonalityProfile {
  monthlyIndex: number[]; // length 12; mean = 1.0
  confidence: number;
  verificationMethod: SeasonalityMethod;
  peakMonth: number; // 1-indexed (1 = January)
  troughMonth: number; // 1-indexed
  category: string;
  countryIso2: string | null;
  notes: string | null;
}

export interface CandidateRegistrySummary {
  status: RunStageHealth;
  generatedAt?: string | null;
  providerMessage?: string | null;
  candidates: DiscoveryCandidate[];
  counts: {
    total: number;
    approved: number;
    rejected: number;
    needsReview: number;
    pendingReview: number;
  };
  // Phase 13 (G-24) — consumer-side schema_version validation. When
  // `accepted=false`, the registry was refused by the running build and
  // the candidate list will be empty so the UI can render a refusal
  // banner instead of mis-rendering an unknown-shaped payload.
  schemaVersion?: {
    accepted: boolean;
    observed: string | null;
    reason?: string;
    knownVersions?: string[];
  };
}

export interface TribunalSummary {
  status: RunStageHealth;
  verdict: VerdictType | null;
  consensusStatus: string;
  cfoPosition: VerdictType | null;
  riskPosition: VerdictType | null;
  topObjections: string[];
  memoAvailable: boolean;
  memoSnippet: string | null;
  lastUpdated?: string | null;
}

export interface AnchoredSummary {
  executiveSummary: string;
  whyAnchored: string;
  siteScoutDelta: string;
  tribunalDelta: string;
  recommendationBadge: 'analysis' | 'proceed' | 'conditional' | 'halt';
  nextActions: string[];
}

export interface QualitySignals {
  discoveryConfidence: number;
  financialAssumptionConfidence: number;
  spatialGraphConfidence: number;
  tribunalConfidence: number;
  overallResultConfidence: number;
  executionStatus: string;
  resultQualityStatus: string;
  basis?: Record<string, unknown>;
}

// ─── Unified dashboard payload ───────────────────────────────────────────────

export interface DashboardPayload {
  meta: ScenarioMeta;
  mapPoints: MapPoint[];
  mapArcs: MapArc[];
  pricing: PricingContext;
  financial: FinancialProjection;
  cognitive: CognitiveBoard;
  temporalPhases: TemporalPhase[];
  devex: DevexSchedule | null;
  gasUpgrading: GasUpgradingContext;
  runStages: RunStageStatus[];
  provenance: ProvenanceSummary;
  anchoredSummary: AnchoredSummary;
  siteScout: SiteScoutSummary;
  tribunalSummary: TribunalSummary;
  candidateRegistry: CandidateRegistrySummary;
  qualitySignals?: QualitySignals;
  generatedAt: string;
}

// ─── Toast ───────────────────────────────────────────────────────────────────

export interface ToastMessage {
  message: string;
  type: 'success' | 'error' | 'info';
  /** Optional CTA button rendered inside the toast */
  action?: { label: string; onClick: () => void };
  /** Override the default 3 000 ms auto-dismiss duration */
  duration?: number;
}

// ─── Zustand store ───────────────────────────────────────────────────────────

export type ActiveLayer = 'pome' | 'poultry' | 'ports' | 'facilities' | 'arcs' | 'heatmap' | 'coverage';
export type DashboardLifecycleStatus = 'empty' | 'loading' | 'ready' | 'error';
export type RunPhase = 'idle' | 'discovery' | 'optimization' | 'tribunal';

export interface UIState {
  selectedNodeId: string | null;
  sidebarOpen: boolean;
  cognitiveBoardOpen: boolean;
  activeLayerSet: ActiveLayer[];
  terrain3D: boolean;
  activePhaseIdx: number;
}

export interface DashboardStore extends UIState {
  activeRunRef: string | null;
  setActiveRunRef: (ref: string | null) => void;
  runPhase: RunPhase;
  setRunPhase: (phase: RunPhase) => void;
  payload: DashboardPayload | null;
  dashboardStatus: DashboardLifecycleStatus;
  loading: boolean;
  error: string | null;
  variantFinancial: FinancialProjection | null;
  variantParams: Record<string, number> | null;
  variantActive: boolean;
  setPayload: (p: DashboardPayload) => void;
  setDashboardStatus: (status: DashboardLifecycleStatus) => void;
  setLoading: (v: boolean) => void;
  setError: (e: string | null) => void;
  selectNode: (nodeId: string | null) => void;
  toggleSidebar: () => void;
  toggleCognitiveBoard: () => void;
  toggleLayer: (layer: ActiveLayer) => void;
  toggleTerrain3D: () => void;
  setActivePhase: (i: number) => void;
  setVariant: (f: FinancialProjection, params: Record<string, number>) => void;
  clearVariant: () => void;
  toast: ToastMessage | null;
  showToast: (msg: ToastMessage) => void;
  clearToast: () => void;
}
