import { fetchJson } from './errors';

export interface JobEvent {
  eventId?: string;
  eventType?: string;
  message?: string;
  createdAt?: string;
  payload?: Record<string, unknown>;
}

export async function getJobEvents(jobId: string): Promise<JobEvent[]> {
  const payload = await fetchJson<{ events?: JobEvent[] }>(
    `/api/jobs/${encodeURIComponent(jobId)}/events`,
    undefined,
    'Could not load job events',
  );
  return Array.isArray(payload.events) ? payload.events : [];
}
