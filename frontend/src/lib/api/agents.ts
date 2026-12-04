/**
 * Developer Agent Console — the swarm hierarchy (Planner Master → Workflows →
 * Agents), each agent's system prompt + description + tools + model, and the
 * one-click model override (persisted).
 *
 * Mirrors the merged FastAPI contract proxied by the BFF under
 * `/api/assistant-agents`:
 *   • `GET    /api/v1/assistant/agents`                 → the full hierarchy
 *   • `GET    /api/v1/assistant/agents/models`          → selectable models
 *   • `PATCH  /api/v1/assistant/agents/{name}` `{model}` → pin (or `auto` clears)
 *   • `DELETE /api/v1/assistant/agents/{name}`          → clear the override
 *
 * Every payload is narrowed defensively (exactly like `lib/api/conversations.ts`)
 * so an older or partial backend never crashes the console.
 */
import { fetchJson } from './errors';

/* -------------------------------------------------------------------------- */
/* Types                                                                      */
/* -------------------------------------------------------------------------- */

/** A step's compute weight — the agent's default routing tier. */
export type AgentComplexity = 'normal' | 'high';

/** The Planner Master node — the root of the swarm hierarchy. */
export interface AgentMaster {
  label: string;
  description: string;
  systemPrompt: string;
  model: string;
}

/** One agent in a workflow — the leaf with a tunable model. */
export interface AgentRow {
  name: string;
  label: string;
  workflow: string;
  description: string;
  systemPrompt: string;
  tools: string[];
  defaultModel: string;
  complexityDefault: AgentComplexity;
  /** The pinned model id, or null when running on the dynamic policy. */
  override: string | null;
  /** What WOULD run at the agent's default complexity (pin/complexity/default). */
  effectiveModel: string;
}

/** One workflow lane — a description, a model, and the agents it holds. */
export interface AgentWorkflow {
  name: string;
  label: string;
  description: string;
  systemPrompt: string;
  model: string;
  agents: AgentRow[];
}

/** The full Agent Console overview: master → workflows → agents + the model menu. */
export interface AgentsOverview {
  master: AgentMaster;
  workflows: AgentWorkflow[];
  availableModels: string[];
}

/* -------------------------------------------------------------------------- */
/* Defensive narrowing                                                        */
/* -------------------------------------------------------------------------- */

function isRecord(v: unknown): v is Record<string, unknown> {
  return !!v && typeof v === 'object' && !Array.isArray(v);
}

function asString(v: unknown, fallback = ''): string {
  return typeof v === 'string' ? v : fallback;
}

function asStringArray(v: unknown): string[] {
  if (!Array.isArray(v)) return [];
  return v.filter((x): x is string => typeof x === 'string' && x.length > 0);
}

function asComplexity(v: unknown): AgentComplexity {
  return v === 'high' ? 'high' : 'normal';
}

function normalizeMaster(raw: unknown): AgentMaster {
  const r = isRecord(raw) ? raw : {};
  return {
    label: asString(r.label) || 'Planner Master',
    description: asString(r.description),
    systemPrompt: asString(r.systemPrompt),
    model: asString(r.model),
  };
}

/** Narrow one agent row; returns null without a usable `name`. */
export function normalizeAgentRow(raw: unknown): AgentRow | null {
  if (!isRecord(raw)) return null;
  const name = asString(raw.name);
  if (!name) return null;
  const override = typeof raw.override === 'string' && raw.override.length > 0 ? raw.override : null;
  return {
    name,
    label: asString(raw.label) || name,
    workflow: asString(raw.workflow),
    description: asString(raw.description),
    systemPrompt: asString(raw.systemPrompt),
    tools: asStringArray(raw.tools),
    defaultModel: asString(raw.defaultModel),
    complexityDefault: asComplexity(raw.complexityDefault),
    override,
    effectiveModel: asString(raw.effectiveModel) || asString(raw.defaultModel),
  };
}

/** Narrow one workflow lane; returns null without a usable `name`. */
function normalizeWorkflow(raw: unknown): AgentWorkflow | null {
  if (!isRecord(raw)) return null;
  const name = asString(raw.name);
  if (!name) return null;
  return {
    name,
    label: asString(raw.label) || name,
    description: asString(raw.description),
    systemPrompt: asString(raw.systemPrompt),
    model: asString(raw.model),
    agents: Array.isArray(raw.agents)
      ? raw.agents.map(normalizeAgentRow).filter((a): a is AgentRow => a !== null)
      : [],
  };
}

/** Narrow the full overview defensively (master + workflows + available models). */
export function normalizeAgentsOverview(raw: unknown): AgentsOverview {
  const r = isRecord(raw) ? raw : {};
  return {
    master: normalizeMaster(r.master),
    workflows: Array.isArray(r.workflows)
      ? r.workflows.map(normalizeWorkflow).filter((w): w is AgentWorkflow => w !== null)
      : [],
    availableModels: asStringArray(r.availableModels),
  };
}

/* Exposed for unit tests — the pure narrowing without a fetch. */
export const __test = { normalizeAgentsOverview, normalizeAgentRow };

/* -------------------------------------------------------------------------- */
/* Fetchers                                                                   */
/* -------------------------------------------------------------------------- */

const BASE = '/api/assistant-agents';

/** Load the swarm hierarchy + available models for the Agent Console. */
export async function getAgentsOverview(): Promise<AgentsOverview> {
  const payload = await fetchJson<unknown>(BASE, undefined, 'Could not load the agent console');
  return normalizeAgentsOverview(payload);
}

/** Load the selectable models (a thinner alternative to the overview's list). */
export async function listAgentModels(): Promise<string[]> {
  const payload = await fetchJson<unknown>(
    `${BASE}/models`,
    undefined,
    'Could not load the model list',
  );
  return isRecord(payload) ? asStringArray(payload.models) : [];
}

/**
 * Pin an agent's model (persisted). Pass `auto` to clear the override (the
 * backend treats `''`/`auto` as a clear). Returns the refreshed agent row.
 */
export async function setAgentModel(name: string, model: string): Promise<AgentRow> {
  const payload = await fetchJson<unknown>(
    `${BASE}/${encodeURIComponent(name)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model }),
    },
    'Could not update the agent model',
  );
  const agent = isRecord(payload) ? normalizeAgentRow(payload.agent) : null;
  if (!agent) throw new Error('Agent model update failed');
  return agent;
}

/** Clear an agent's model override (back to the dynamic policy). */
export async function clearAgentModel(name: string): Promise<AgentRow> {
  const payload = await fetchJson<unknown>(
    `${BASE}/${encodeURIComponent(name)}`,
    { method: 'DELETE' },
    'Could not clear the agent model',
  );
  const agent = isRecord(payload) ? normalizeAgentRow(payload.agent) : null;
  if (!agent) throw new Error('Agent model clear failed');
  return agent;
}
