import { fetchJson } from './errors';

/**
 * Autonomous Feedstock Swarm — insight types + fetcher.
 *
 * Mirrors the FastAPI `GET /api/v1/swarm/insights` contract. The swarm is an
 * experimental, off-by-default feature: it runs desks in `shadow` mode (no
 * spend) unless explicitly enabled, so the UI must surface that posture
 * prominently.
 */

export type DeskAction =
  | 'planned'
  | 'enqueued'
  | 'skipped_budget'
  | 'skipped_disabled'
  | 'error';

export interface DeskCycleReport {
  feedstock: string;
  regionLabel: string;
  countryIso2: string;
  mode: string;
  specialist: string | null;
  kgPriorCount: number;
  kgPriorNames: string[];
  plannedQueryCount: number;
  estimatedCostUnits: number;
  spendAllowed: boolean;
  action: DeskAction;
  jobId: string | null;
  notes: string[];
  startedAt: string | null;
  finishedAt: string | null;
}

export interface SwarmCycleReport {
  cycleId: string;
  mode: string;
  enabled: boolean;
  startedAt: string;
  finishedAt: string | null;
  cellsTotal: number;
  desksRun: number;
  totalEstimatedCostUnits: number;
  totalKgPriors: number;
  budgetRemainingUnits: number;
  lessonsIngested: number;
  activeGatv2Version: string | null;
  /** True when the daily $ kill-switch tripped and the cycle was skipped without spending. */
  paused: boolean;
  /** USD spent so far for the current UTC day. */
  spentUsdToday: number;
  reports: DeskCycleReport[];
}

export interface SwarmInsightsResponse {
  enabled: boolean;
  mode: 'shadow' | 'live';
  feedstocks: string[];
  countryIso2: string;
  dailyBudgetUnits: number;
  intervalSeconds: number;
  cycleCount: number;
  latest: SwarmCycleReport | null;
  cycles: SwarmCycleReport[];
}

/**
 * Defensive narrowing of a single cycle report — guarantees the alert-relevant
 * fields (`paused`, `spentUsdToday`) exist even if an older backend omits them.
 * Forwarded verbatim otherwise; the upstream contract is already camelCase.
 */
function normalizeCycle(raw: Partial<SwarmCycleReport> | null | undefined): SwarmCycleReport | null {
  if (!raw || typeof raw !== 'object') return null;
  return {
    cycleId: typeof raw.cycleId === 'string' ? raw.cycleId : '',
    mode: typeof raw.mode === 'string' ? raw.mode : 'shadow',
    enabled: !!raw.enabled,
    startedAt: typeof raw.startedAt === 'string' ? raw.startedAt : '',
    finishedAt: typeof raw.finishedAt === 'string' ? raw.finishedAt : null,
    cellsTotal: typeof raw.cellsTotal === 'number' ? raw.cellsTotal : 0,
    desksRun: typeof raw.desksRun === 'number' ? raw.desksRun : 0,
    totalEstimatedCostUnits:
      typeof raw.totalEstimatedCostUnits === 'number' ? raw.totalEstimatedCostUnits : 0,
    totalKgPriors: typeof raw.totalKgPriors === 'number' ? raw.totalKgPriors : 0,
    budgetRemainingUnits:
      typeof raw.budgetRemainingUnits === 'number' ? raw.budgetRemainingUnits : 0,
    lessonsIngested: typeof raw.lessonsIngested === 'number' ? raw.lessonsIngested : 0,
    activeGatv2Version:
      typeof raw.activeGatv2Version === 'string' ? raw.activeGatv2Version : null,
    paused: !!raw.paused,
    spentUsdToday: typeof raw.spentUsdToday === 'number' ? raw.spentUsdToday : 0,
    reports: Array.isArray(raw.reports) ? raw.reports : [],
  };
}

export async function getSwarmInsights(limit = 50): Promise<SwarmInsightsResponse> {
  const payload = await fetchJson<Partial<SwarmInsightsResponse>>(
    `/api/swarm-insights?limit=${encodeURIComponent(String(limit))}`,
    undefined,
    'Could not load swarm insights',
  );
  const cycles = Array.isArray(payload.cycles)
    ? payload.cycles
        .map((c) => normalizeCycle(c))
        .filter((c): c is SwarmCycleReport => c !== null)
    : [];
  return {
    enabled: payload.enabled ?? false,
    mode: payload.mode === 'live' ? 'live' : 'shadow',
    feedstocks: Array.isArray(payload.feedstocks) ? payload.feedstocks : [],
    countryIso2: payload.countryIso2 ?? '',
    dailyBudgetUnits: payload.dailyBudgetUnits ?? 0,
    intervalSeconds: payload.intervalSeconds ?? 0,
    cycleCount: payload.cycleCount ?? 0,
    latest: normalizeCycle(payload.latest),
    cycles,
  };
}

/* -------------------------------------------------------------------------- */
/* Flow-1 "Swarm Map" — candidate GeoJSON                                     */
/* -------------------------------------------------------------------------- */

/** Per-feature properties returned by `GET /api/v1/swarm/candidates`. */
export interface SwarmCandidateProperties {
  entityId: string | null;
  name: string | null;
  entityType: string | null;
  feedstock: string | null;
  countryIso2: string | null;
  latitude: number | null;
  longitude: number | null;
  locality: string | null;
  region: string | null;
  formattedAddress: string | null;
  placeId: string | null;
  volumeTpdKnown: number | null;
  industryLabel: string | null;
  // Curated assessment fields (latest discovery signal).
  estimatedTPerMonth: number | null;
  tonnageCitation: string | null;
  website: string | null;
  phone: string | null;
  evidenceUrl: string | null;
  wasteRelevanceScore: number | null;
  confidenceScore: number | null;
  assessmentSummary: string | null;
  rating: number | null;
  reviewsCount: number | null;
  // M6 geo-context (present only when enriched).
  elevationM: number | null;
  airQualityAqi: number | null;
  solarYearlyKwh: number | null;
  firstSeenRun: string | null;
  lastSeenRun: string | null;
}

/** Google Maps deep-link for a candidate — by place_id when known, else lat/lon.
 * Pure (no map deps) so both the map popup and the Report tab share one source. */
export function swarmGoogleMapsUrl(p: SwarmCandidateProperties): string | null {
  if (p.placeId) {
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
      p.name ?? '',
    )}&query_place_id=${encodeURIComponent(p.placeId)}`;
  }
  if (p.latitude != null && p.longitude != null) {
    return `https://www.google.com/maps/search/?api=1&query=${p.latitude},${p.longitude}`;
  }
  return null;
}

/** A single geocoded candidate as a GeoJSON Point feature. */
export interface SwarmCandidateFeature {
  type: 'Feature';
  geometry: { type: 'Point'; coordinates: [number, number] };
  properties: SwarmCandidateProperties;
}

/** Compact facet counts so the map can render a legend without a 2nd call. */
export interface SwarmCandidatesSummary {
  total: number;
  byFeedstock: Record<string, number>;
  byCountry: Record<string, number>;
}

/** The full GeoJSON FeatureCollection payload. */
export interface SwarmCandidatesResponse {
  type: 'FeatureCollection';
  features: SwarmCandidateFeature[];
  summary: SwarmCandidatesSummary;
}

export interface GetSwarmCandidatesParams {
  feedstock?: string;
  country?: string;
  limit?: number;
}

const EMPTY_SUMMARY: SwarmCandidatesSummary = { total: 0, byFeedstock: {}, byCountry: {} };

/** Defensive narrowing of the upstream GeoJSON — drops malformed features. */
function normalizeCandidates(payload: Partial<SwarmCandidatesResponse>): SwarmCandidatesResponse {
  const features = Array.isArray(payload.features)
    ? payload.features.filter(
        (f): f is SwarmCandidateFeature =>
          !!f &&
          f.type === 'Feature' &&
          !!f.geometry &&
          f.geometry.type === 'Point' &&
          Array.isArray(f.geometry.coordinates) &&
          f.geometry.coordinates.length === 2 &&
          Number.isFinite(f.geometry.coordinates[0]) &&
          Number.isFinite(f.geometry.coordinates[1]),
      )
    : [];
  const summary = payload.summary ?? EMPTY_SUMMARY;
  return {
    type: 'FeatureCollection',
    features,
    summary: {
      total: typeof summary.total === 'number' ? summary.total : features.length,
      byFeedstock: summary.byFeedstock ?? {},
      byCountry: summary.byCountry ?? {},
    },
  };
}

export async function getSwarmCandidates(
  { feedstock, country, limit = 5000 }: GetSwarmCandidatesParams = {},
): Promise<SwarmCandidatesResponse> {
  const params = new URLSearchParams();
  if (feedstock) params.set('feedstock', feedstock);
  if (country) params.set('country', country);
  params.set('limit', String(limit));
  const payload = await fetchJson<Partial<SwarmCandidatesResponse>>(
    `/api/swarm-candidates?${params.toString()}`,
    undefined,
    'Could not load swarm candidates',
  );
  return normalizeCandidates(payload);
}

/* -------------------------------------------------------------------------- */
/* Mission Control (M5) — `GET /api/v1/swarm/telemetry`                        */
/* -------------------------------------------------------------------------- */

/** Swarm runtime posture: enable state, mode, fan-out, and target country. */
export interface SwarmPosture {
  enabled: boolean;
  mode: 'shadow' | 'live';
  feedstocks: string[];
  countryIso2: string;
  regionSource: string;
  regionConcurrency: number;
  deskConcurrency: number;
  subagentDag: boolean;
}

/** Cost-unit ledger: ceiling vs spent vs remaining. */
export interface SwarmSpendUnits {
  ceiling: number;
  spent: number;
  remaining: number;
}

/** USD ledger: ceiling vs spent, plus a per-provider dollar envelope. */
export interface SwarmSpendUsd {
  ceiling: number;
  spent: number;
  byProvider: Record<string, number>;
}

/** Full spend posture: unit + USD ledgers, LLM totals, and kill-switch state. */
export interface SwarmSpend {
  units: SwarmSpendUnits;
  usd: SwarmSpendUsd;
  llmCostUsd: number;
  llmCalls: number;
  killSwitchTripped: boolean;
}

/** Per-provider model mix: cost + call share (0..1). */
export interface SwarmModelMixEntry {
  provider: string;
  calls: number;
  costUsd: number;
  costShare: number;
  callShare: number;
}

/**
 * Inner telemetry bucket from `get_llm_metrics_snapshot()` — these fields stay
 * snake_case because they are forwarded verbatim from the Python snapshot.
 */
export interface SwarmTelemetryBucket {
  calls: number;
  failures: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  latency_ms_avg: number;
  latency_ms_p50: number;
  latency_ms_p95: number;
  latency_ms_p99: number;
}

/** Throughput rollup: cycles, coverage, desks, and KG size. */
export interface SwarmThroughput {
  cycleCount: number;
  desksRun: number;
  regionsCovered: number;
  continentsCovered: string[];
  kgEntities: number;
}

/** One planned/executed sub-agent within a desk. */
export interface SwarmSubAgent {
  role: string;
  provider: string;
  model: string;
  tier: string;
  estimatedCostUnits: number;
  dependsOn: string[];
  notes: string[];
}

/** A feedstock desk within a region for the current cycle. */
export interface SwarmAgentDesk {
  feedstock: string | null;
  action: DeskAction | string | null;
  specialist: string | null;
  estimatedCostUnits: number;
  subAgents: SwarmSubAgent[];
}

/** A region node holding one or more desks. */
export interface SwarmAgentRegion {
  regionLabel: string;
  desks: SwarmAgentDesk[];
}

/** The live agent tree: Swarm Master → regions → desks → sub-agents. */
export interface SwarmAgentTree {
  cycleId: string | null;
  mode: string | null;
  startedAt: string | null;
  regions: SwarmAgentRegion[];
}

/** Full Mission Control telemetry payload (`GET /api/v1/swarm/telemetry`). */
export interface SwarmTelemetry {
  posture: SwarmPosture;
  spend: SwarmSpend;
  modelMix: SwarmModelMixEntry[];
  byRole: Record<string, SwarmTelemetryBucket>;
  byRegion: Record<string, SwarmTelemetryBucket>;
  throughput: SwarmThroughput;
  agentTree: SwarmAgentTree;
  cycleCount: number;
}

const EMPTY_POSTURE: SwarmPosture = {
  enabled: false,
  mode: 'shadow',
  feedstocks: [],
  countryIso2: '',
  regionSource: '',
  regionConcurrency: 0,
  deskConcurrency: 0,
  subagentDag: false,
};

const EMPTY_SPEND: SwarmSpend = {
  units: { ceiling: 0, spent: 0, remaining: 0 },
  usd: { ceiling: 0, spent: 0, byProvider: {} },
  llmCostUsd: 0,
  llmCalls: 0,
  killSwitchTripped: false,
};

const EMPTY_AGENT_TREE: SwarmAgentTree = {
  cycleId: null,
  mode: null,
  startedAt: null,
  regions: [],
};

function num(v: unknown, fallback = 0): number {
  return typeof v === 'number' && Number.isFinite(v) ? v : fallback;
}

function strArray(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
}

function normalizeBuckets(v: unknown): Record<string, SwarmTelemetryBucket> {
  if (!v || typeof v !== 'object') return {};
  const out: Record<string, SwarmTelemetryBucket> = {};
  for (const [key, raw] of Object.entries(v as Record<string, unknown>)) {
    const r = (raw ?? {}) as Record<string, unknown>;
    out[key] = {
      calls: num(r.calls),
      failures: num(r.failures),
      input_tokens: num(r.input_tokens),
      output_tokens: num(r.output_tokens),
      cost_usd: num(r.cost_usd),
      latency_ms_avg: num(r.latency_ms_avg),
      latency_ms_p50: num(r.latency_ms_p50),
      latency_ms_p95: num(r.latency_ms_p95),
      latency_ms_p99: num(r.latency_ms_p99),
    };
  }
  return out;
}

function normalizeModelMix(v: unknown): SwarmModelMixEntry[] {
  if (!Array.isArray(v)) return [];
  return v
    .filter((e): e is Record<string, unknown> => !!e && typeof e === 'object')
    .map((e) => ({
      provider: typeof e.provider === 'string' ? e.provider : 'unknown',
      calls: num(e.calls),
      costUsd: num(e.costUsd),
      costShare: num(e.costShare),
      callShare: num(e.callShare),
    }));
}

function normalizeSubAgents(v: unknown): SwarmSubAgent[] {
  if (!Array.isArray(v)) return [];
  return v
    .filter((s): s is Record<string, unknown> => !!s && typeof s === 'object')
    .map((s) => ({
      role: typeof s.role === 'string' ? s.role : 'unknown',
      provider: typeof s.provider === 'string' ? s.provider : '',
      model: typeof s.model === 'string' ? s.model : '',
      tier: typeof s.tier === 'string' ? s.tier : '',
      estimatedCostUnits: num(s.estimatedCostUnits),
      dependsOn: strArray(s.dependsOn),
      notes: strArray(s.notes),
    }));
}

function normalizeAgentTree(v: unknown): SwarmAgentTree {
  if (!v || typeof v !== 'object') return EMPTY_AGENT_TREE;
  const tree = v as Record<string, unknown>;
  const regions = Array.isArray(tree.regions)
    ? tree.regions
        .filter((r): r is Record<string, unknown> => !!r && typeof r === 'object')
        .map((r) => ({
          regionLabel: typeof r.regionLabel === 'string' ? r.regionLabel : 'unknown',
          desks: Array.isArray(r.desks)
            ? r.desks
                .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
                .map((d) => ({
                  feedstock: typeof d.feedstock === 'string' ? d.feedstock : null,
                  action: typeof d.action === 'string' ? d.action : null,
                  specialist: typeof d.specialist === 'string' ? d.specialist : null,
                  estimatedCostUnits: num(d.estimatedCostUnits),
                  subAgents: normalizeSubAgents(d.subAgents),
                }))
            : [],
        }))
    : [];
  return {
    cycleId: typeof tree.cycleId === 'string' ? tree.cycleId : null,
    mode: typeof tree.mode === 'string' ? tree.mode : null,
    startedAt: typeof tree.startedAt === 'string' ? tree.startedAt : null,
    regions,
  };
}

/** Defensive narrowing of the upstream telemetry — never throws on gaps. */
function normalizeTelemetry(payload: Partial<SwarmTelemetry>): SwarmTelemetry {
  const posture = (payload.posture ?? {}) as Partial<SwarmPosture>;
  const spend = (payload.spend ?? {}) as Partial<SwarmSpend>;
  const spendUnits = (spend.units ?? {}) as Partial<SwarmSpendUnits>;
  const spendUsd = (spend.usd ?? {}) as Partial<SwarmSpendUsd>;
  const throughput = (payload.throughput ?? {}) as Partial<SwarmThroughput>;

  return {
    posture: {
      enabled: posture.enabled ?? EMPTY_POSTURE.enabled,
      mode: posture.mode === 'live' ? 'live' : 'shadow',
      feedstocks: strArray(posture.feedstocks),
      countryIso2: posture.countryIso2 ?? EMPTY_POSTURE.countryIso2,
      regionSource: posture.regionSource ?? EMPTY_POSTURE.regionSource,
      regionConcurrency: num(posture.regionConcurrency),
      deskConcurrency: num(posture.deskConcurrency),
      subagentDag: posture.subagentDag ?? EMPTY_POSTURE.subagentDag,
    },
    spend: {
      units: {
        ceiling: num(spendUnits.ceiling),
        spent: num(spendUnits.spent),
        remaining: num(spendUnits.remaining),
      },
      usd: {
        ceiling: num(spendUsd.ceiling),
        spent: num(spendUsd.spent),
        byProvider:
          spendUsd.byProvider && typeof spendUsd.byProvider === 'object'
            ? (spendUsd.byProvider as Record<string, number>)
            : {},
      },
      llmCostUsd: num(spend.llmCostUsd),
      llmCalls: num(spend.llmCalls),
      killSwitchTripped: spend.killSwitchTripped ?? EMPTY_SPEND.killSwitchTripped,
    },
    modelMix: normalizeModelMix(payload.modelMix),
    byRole: normalizeBuckets(payload.byRole),
    byRegion: normalizeBuckets(payload.byRegion),
    throughput: {
      cycleCount: num(throughput.cycleCount),
      desksRun: num(throughput.desksRun),
      regionsCovered: num(throughput.regionsCovered),
      continentsCovered: strArray(throughput.continentsCovered),
      kgEntities: num(throughput.kgEntities),
    },
    agentTree: normalizeAgentTree(payload.agentTree),
    cycleCount: num(payload.cycleCount),
  };
}

export async function fetchSwarmTelemetry(limit = 50): Promise<SwarmTelemetry> {
  const payload = await fetchJson<Partial<SwarmTelemetry>>(
    `/api/swarm-telemetry?limit=${encodeURIComponent(String(limit))}`,
    undefined,
    'Could not load swarm telemetry',
  );
  return normalizeTelemetry(payload);
}

/* -------------------------------------------------------------------------- */
/* Run launcher (Phase C) — start / stop / status                             */
/* -------------------------------------------------------------------------- */

/** Discovery LLM family for a run. Google Places / Brave are unaffected. */
export type SwarmProvider = 'claude' | 'deepseek';

/** Cockpit launch request — focus the autonomous walk on chosen countries
 *  with a chosen discovery-LLM family. Mirrors FastAPI `SwarmRunRequest`. */
export interface SwarmRunRequest {
  /** ISO-3166-1 alpha-2 codes (≥1). */
  countries: string[];
  provider: SwarmProvider;
  /** Default 'live' (shadow plans only, spends nothing). */
  mode?: 'shadow' | 'live';
  /** Wall-clock stop in hours. Default 12. */
  hours?: number;
}

export interface SwarmRunResponse {
  started: boolean;
  daemonPid?: number;
  workerPids?: number[];
  countries?: string[];
  provider?: SwarmProvider;
  mode?: string;
  maxHours?: number;
  regionsReset?: number;
  startedAt?: string;
  error?: string;
}

export interface SwarmRunStatus {
  running: boolean;
  daemonPid: number | null;
  workerPids: number[];
  posture: Record<string, unknown>;
}

export async function startSwarmRun(req: SwarmRunRequest): Promise<SwarmRunResponse> {
  return fetchJson<SwarmRunResponse>(
    '/api/swarm-run',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    },
    'Could not start the swarm run',
  );
}

export async function stopSwarmRun(): Promise<{ stopped: boolean }> {
  return fetchJson<{ stopped: boolean }>(
    '/api/swarm-stop',
    { method: 'POST' },
    'Could not stop the swarm run',
  );
}

export async function getSwarmRunStatus(): Promise<SwarmRunStatus> {
  const payload = await fetchJson<Partial<SwarmRunStatus>>(
    '/api/swarm-run-status',
    undefined,
    'Could not load swarm run status',
  );
  return {
    running: !!payload.running,
    daemonPid: typeof payload.daemonPid === 'number' ? payload.daemonPid : null,
    workerPids: Array.isArray(payload.workerPids) ? payload.workerPids : [],
    posture:
      payload.posture && typeof payload.posture === 'object'
        ? (payload.posture as Record<string, unknown>)
        : {},
  };
}

/* -------------------------------------------------------------------------- */
/* Monitor · History — `GET /api/v1/swarm/sessions`                           */
/* -------------------------------------------------------------------------- */

/** Lifecycle status of one operator-launched run session. */
export type SwarmSessionStatus = 'running' | 'stopped' | 'ended';

/**
 * One past-or-active run session, as returned by `GET /api/v1/swarm/sessions`.
 * Mirrors `src/runtime/swarm/sessions.py::swarm_sessions`. `durationSeconds` and
 * `candidatesDiscovered` are honestly `null` when not derivable → render "—".
 */
export interface SwarmSession {
  sessionId: string;
  status: SwarmSessionStatus;
  startedAt: string;
  stoppedAt: string | null;
  durationSeconds: number | null;
  countries: string[];
  provider: string;
  mode: string;
  maxHours: number | null;
  daemonPid: number | null;
  regionsReset: number;
  cycles: number;
  desksRun: number;
  regionsCovered: number;
  geoEnriched: number;
  usdSpent: number;
  candidatesDiscovered: number | null;
}

export interface SwarmSessionsResponse {
  sessions: SwarmSession[];
  count: number;
}

/** Number that stays `null` when absent (so the UI can render "—"). */
function numOrNull(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

/**
 * Defensive narrowing of a single session record — guarantees every field
 * exists and is the right type even if an older backend omits some. Skips a
 * record without a usable `sessionId` (the caller filters out `null`).
 */
function normalizeSession(raw: unknown): SwarmSession | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Record<string, unknown>;
  const sessionId = typeof r.sessionId === 'string' ? r.sessionId : '';
  if (!sessionId) return null;
  const status: SwarmSessionStatus =
    r.status === 'running' || r.status === 'stopped' || r.status === 'ended'
      ? r.status
      : 'ended';
  return {
    sessionId,
    status,
    startedAt: typeof r.startedAt === 'string' ? r.startedAt : '',
    stoppedAt: typeof r.stoppedAt === 'string' ? r.stoppedAt : null,
    durationSeconds: numOrNull(r.durationSeconds),
    countries: strArray(r.countries),
    provider: typeof r.provider === 'string' ? r.provider : '',
    mode: typeof r.mode === 'string' ? r.mode : 'shadow',
    maxHours: numOrNull(r.maxHours),
    daemonPid: numOrNull(r.daemonPid),
    regionsReset: num(r.regionsReset),
    cycles: num(r.cycles),
    desksRun: num(r.desksRun),
    regionsCovered: num(r.regionsCovered),
    geoEnriched: num(r.geoEnriched),
    usdSpent: num(r.usdSpent),
    candidatesDiscovered: numOrNull(r.candidatesDiscovered),
  };
}

/** Exposed for unit tests — the pure record narrowing without a fetch. */
export const __normalizeSwarmSessionForTest = normalizeSession;

export async function getSwarmSessions(limit = 50): Promise<SwarmSessionsResponse> {
  const payload = await fetchJson<Partial<SwarmSessionsResponse>>(
    `/api/swarm-sessions?limit=${encodeURIComponent(String(limit))}`,
    undefined,
    'Could not load swarm sessions',
  );
  const sessions = Array.isArray(payload.sessions)
    ? payload.sessions
        .map((s) => normalizeSession(s))
        .filter((s): s is SwarmSession => s !== null)
    : [];
  return { sessions, count: sessions.length };
}

/* -------------------------------------------------------------------------- */
/* LLM Wiki (Self-Improving Memory / Drift layer)                             */
/* GET /api/swarm-wiki        — index of all compiled wiki entries             */
/* GET /api/swarm-wiki-entry/[section]/[name] — single entry Markdown         */
/* POST /api/swarm-wiki-consolidate — trigger the Drift consolidation daemon   */
/* -------------------------------------------------------------------------- */

/** A single compiled wiki entry on disk. */
export interface SwarmWikiEntry {
  section: string;
  name: string;
  path: string;
  sizeBytes: number;
  modifiedAt: string;
}

/** Index response from `GET /api/swarm-wiki`. */
export interface SwarmWikiIndex {
  entries: SwarmWikiEntry[];
  count: number;
}

/** Full content response for a single wiki entry. */
export interface SwarmWikiContent {
  section: string;
  name: string;
  content: string;
}

/** Summary returned after triggering a consolidation run. */
export interface SwarmConsolidationResult {
  status: 'success' | 'skipped';
  reason?: string;
  started_at?: string;
  finished_at?: string;
  sections_compiled?: string[];
  entities_pruned?: number;
  raw_items_processed?: number;
}

function normalizeWikiEntry(raw: unknown): SwarmWikiEntry | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Record<string, unknown>;
  const section = typeof r.section === 'string' ? r.section : '';
  const name = typeof r.name === 'string' ? r.name : '';
  if (!name) return null;
  return {
    section,
    name,
    path: typeof r.path === 'string' ? r.path : `${section}/${name}.md`,
    sizeBytes: typeof r.sizeBytes === 'number' ? r.sizeBytes : Number(r.sizeBytes ?? 0),
    modifiedAt: typeof r.modifiedAt === 'string' ? r.modifiedAt : '',
  };
}

/** Fetch the LLM-Wiki index — all synthesised entries (section + name pairs). */
export async function getSwarmWikiIndex(): Promise<SwarmWikiIndex> {
  const payload = await fetchJson<Partial<SwarmWikiIndex>>(
    '/api/swarm-wiki',
    undefined,
    'Could not load swarm wiki index',
  );
  const entries = Array.isArray(payload.entries)
    ? payload.entries.map(normalizeWikiEntry).filter((e): e is SwarmWikiEntry => e !== null)
    : [];
  return { entries, count: entries.length };
}

/** Fetch the Markdown content of one specific wiki entry. */
export async function getSwarmWikiEntry(
  section: string,
  name: string,
): Promise<SwarmWikiContent> {
  const payload = await fetchJson<Partial<SwarmWikiContent>>(
    `/api/swarm-wiki-entry/${encodeURIComponent(section)}/${encodeURIComponent(name)}`,
    undefined,
    `Could not load wiki entry ${section}/${name}`,
  );
  return {
    section: typeof payload.section === 'string' ? payload.section : section,
    name: typeof payload.name === 'string' ? payload.name : name,
    content: typeof payload.content === 'string' ? payload.content : '',
  };
}

/** Trigger the overnight consolidation daemon manually. */
export async function triggerSwarmConsolidation(
  force = false,
): Promise<SwarmConsolidationResult> {
  const payload = await fetchJson<Partial<SwarmConsolidationResult>>(
    `/api/swarm-wiki-consolidate?force=${force}`,
    { method: 'POST' },
    'Could not trigger wiki consolidation',
  );
  return {
    status: payload.status === 'skipped' ? 'skipped' : 'success',
    reason: typeof payload.reason === 'string' ? payload.reason : undefined,
    started_at: typeof payload.started_at === 'string' ? payload.started_at : undefined,
    finished_at: typeof payload.finished_at === 'string' ? payload.finished_at : undefined,
    sections_compiled: Array.isArray(payload.sections_compiled)
      ? payload.sections_compiled
      : undefined,
    entities_pruned:
      typeof payload.entities_pruned === 'number' ? payload.entities_pruned : undefined,
    raw_items_processed:
      typeof payload.raw_items_processed === 'number' ? payload.raw_items_processed : undefined,
  };
}

export const __normalizeWikiEntryForTest = normalizeWikiEntry;

