import { fetchFastApiJson } from '@/lib/server/fastapi';

export type LlmStatusLevel = 'ok' | 'warning' | 'error';
export type LlmProvider = 'claude' | 'openai' | 'platform' | 'none';

export interface LlmStatusEvent {
  at: string;
  fallback_provider?: string | null;
  message: string;
  provider: LlmProvider;
  stage: string;
  status: LlmStatusLevel;
}

export interface LlmStatusPayload {
  activeProvider: 'claude' | 'openai' | 'none';
  claudeConfigured: boolean;
  message: string;
  openaiConfigured: boolean;
  providerLabel: string;
  status: LlmStatusLevel;
  statusLabel: string;
  lastEvent: LlmStatusEvent | null;
}

function cleanValue(value: string | undefined): string | null {
  if (!value) return null;
  const cleaned = value.trim().replace(/^['"]|['"]$/g, '');
  return cleaned.length > 0 ? cleaned : null;
}

function envFlagEnabled(name: string, defaultValue = false): boolean {
  const value = cleanValue(process.env[name]);
  if (!value) return defaultValue;
  return ['1', 'true', 'yes', 'on', 'enabled'].includes(value.toLowerCase());
}

export function resolveClaudeApiKey(): string | null {
  return cleanValue(process.env.CLAUDE_API_KEY) ?? cleanValue(process.env.ANTHROPIC_API_KEY);
}

export function resolveOpenAiApiKey(): string | null {
  return cleanValue(process.env.OPENAI_API_KEY) ?? cleanValue(process.env.OPEN_AI_API_KEY);
}

export function resolveOpenAiFallbackEnabled(): boolean {
  return envFlagEnabled('WTB_LLM_FALLBACK_ENABLED', false);
}

export function openAiFallbackUnavailableMessage(): string {
  if (resolveOpenAiApiKey() && !resolveOpenAiFallbackEnabled()) {
    return 'OpenAI fallback is disabled because WTB_LLM_FALLBACK_ENABLED is not enabled.';
  }
  return 'OpenAI fallback is unavailable because OPENAI_API_KEY / OPEN_AI_API_KEY is missing.';
}

export async function writeLlmStatus(event: Omit<LlmStatusEvent, 'at'> & { at?: string }): Promise<void> {
  await fetchFastApiJson('/api/v1/llm-status', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...event,
      at: event.at ?? new Date().toISOString(),
    }),
  });
}

export async function readLlmStatus(): Promise<LlmStatusEvent | null> {
  const payload = await fetchFastApiJson<LlmStatusPayload>('/api/v1/llm-status');
  return payload.lastEvent;
}

export async function buildLlmStatusPayload(): Promise<LlmStatusPayload> {
  return fetchFastApiJson<LlmStatusPayload>('/api/v1/llm-status');
}
