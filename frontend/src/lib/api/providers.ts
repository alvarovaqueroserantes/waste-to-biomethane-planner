import type { StatusVariant } from '@/components/platform/StatusBadge';
import { fetchJson } from './errors';

export interface LlmStatus {
  message?: string;
  providerLabel?: string;
  status?: StatusVariant;
  statusLabel?: string;
  activeProvider?: string;
  claudeConfigured?: boolean;
  openaiConfigured?: boolean;
  openaiFallbackEnabled?: boolean;
}

export async function getLlmStatus(): Promise<LlmStatus> {
  return fetchJson<LlmStatus>('/api/llm-status', undefined, 'Could not load provider readiness');
}
