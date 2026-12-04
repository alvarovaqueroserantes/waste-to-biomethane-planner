import { fetchJson } from './errors';

export interface RunSummary {
  runRef: string;
  status: string;
  createdAt: string;
  isLatest?: boolean;
  scenarioId?: string | null;
  mode?: string | null;
  anchorLabel?: string | null;
  anchorRadiusKm?: number | null;
  irr?: number | null;
  npv?: number | null;
}

export interface RunCatalogResponse {
  runs: RunSummary[];
  latestRunRef: string | null;
}

export interface RunTraceStage {
  stageId: string;
  label: string;
  status: string;
  durationSeconds?: number | null;
  details?: Record<string, unknown> | null;
}

export interface RunTrace {
  runRef: string;
  state?: string | null;
  status?: string | null;
  currentStage?: string | null;
  progress?: number | null;
  startedAt?: string | null;
  updatedAt?: string | null;
  stages?: RunTraceStage[];
  tribunalStatus?: string | null;
  candidateCounts?: Record<string, unknown> | null;
}

export async function listRuns(): Promise<RunCatalogResponse> {
  const payload = await fetchJson<Partial<RunCatalogResponse>>('/api/runs', undefined, 'Could not load runs');
  return {
    runs: Array.isArray(payload.runs) ? payload.runs : [],
    latestRunRef: payload.latestRunRef ?? null,
  };
}

export async function getRunTrace(runRef: string): Promise<RunTrace> {
  return fetchJson<RunTrace>(`/api/runs/${encodeURIComponent(runRef)}/trace`, undefined, 'Could not load run trace');
}

export async function deleteRun(runRef: string): Promise<{ deleted: boolean }> {
  return fetchJson<{ deleted: boolean }>(
    `/api/runs/${encodeURIComponent(runRef)}`,
    { method: 'DELETE' },
    'Could not delete run',
  );
}
