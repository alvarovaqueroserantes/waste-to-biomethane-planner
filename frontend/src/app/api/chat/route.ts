import { NextRequest, NextResponse } from 'next/server';
import Anthropic from '@anthropic-ai/sdk';
import { transformFinancial, transformPricing } from '@/lib/transformers';
import { parseDevexExcel } from '@/lib/devexParser';
import { parseUpgradingCsv } from '@/lib/upgradingParser';
import { recalculateFinancials } from '@/lib/financialRecalculator';
import { fetchFastApiJson } from '@/lib/server/fastapi';
import {
  openAiFallbackUnavailableMessage,
  resolveClaudeApiKey,
  resolveOpenAiApiKey,
  resolveOpenAiFallbackEnabled,
  writeLlmStatus,
} from '@/lib/server/llmStatus';
import type { FinancialProjection, PricingContext } from '@/types/dashboard';

export const runtime = 'nodejs';

const OPENAI_MODEL = process.env.WTB_OPENAI_MODEL ?? 'gpt-4o-mini';

interface DashboardSourceBundle {
  city_name: string;
  master_plan: unknown;
  business_case_projection: unknown;
  sensitivity_pareto: unknown;
  business_context: unknown;
  investment_verdict: unknown;
  devex_excel_base64: string | null;
  upgrading_csv_text: string | null;
}

const RECALC_TOOL: Anthropic.Tool = {
  name: 'recalculate_financials',
  description:
    'Re-runs financial projections with user-specified parameter changes. ' +
    'Call this whenever the user asks "what if [parameter] changes to [value]?" ' +
    'or requests a scenario sensitivity analysis.',
  input_schema: {
    type: 'object' as const,
    properties: {
      electricityPriceEurMwh: { type: 'number', description: 'New electricity price in €/MWh' },
      co2PriceEurTon: { type: 'number', description: 'New CO₂ price in €/ton' },
      heatPriceEurMwh: { type: 'number', description: 'New heat price in €/MWh' },
      corporateTaxRatePct: { type: 'number', description: 'New corporate tax rate in %' },
      pomeGateFeeEurTon: { type: 'number', description: 'New POME gate fee in €/ton' },
    },
  },
};

const OPENAI_RECALC_TOOL = {
  type: 'function',
  function: {
    name: 'recalculate_financials',
    description: RECALC_TOOL.description,
    parameters: RECALC_TOOL.input_schema,
  },
} as const;

type OpenAiToolCall = {
  function?: {
    arguments?: string;
    name?: string;
  };
  id?: string;
};

function toErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function anthropicHistoryFromBody(body: unknown): Anthropic.MessageParam[] {
  return Array.isArray((body as { history?: unknown }).history)
    ? (body as { history: Anthropic.MessageParam[] }).history
    : [];
}

function openAiHistoryFromAnthropic(history: Anthropic.MessageParam[]): Array<Record<string, unknown>> {
  return history.map((message) => ({
    role: message.role,
    content: typeof message.content === 'string' ? message.content : JSON.stringify(message.content),
  }));
}

async function buildSystemPrompt(bundle: DashboardSourceBundle) {
  const masterPlanRaw = bundle.master_plan;
  const bcpRaw = bundle.business_case_projection;
  const paretoRaw = bundle.sensitivity_pareto;
  const bcrRaw = bundle.business_context;
  const verdictRaw = bundle.investment_verdict;

  if (!masterPlanRaw) {
    return {
      financial: null,
      pricing: null,
      response: new Response(
        new ReadableStream({
          start(c) {
            c.enqueue(new TextEncoder().encode(
              'Pipeline run data is not yet available. Wait for the pipeline to complete and try again.',
            ));
            c.close();
          },
        }),
        { headers: { 'Content-Type': 'text/plain; charset=utf-8' } },
      ),
      systemPrompt: null,
    };
  }

  const financial = transformFinancial(masterPlanRaw, bcpRaw, paretoRaw);
  const pricing = transformPricing(bcrRaw, masterPlanRaw);
  const verdict = (verdictRaw as { recommendation?: string } | null)?.recommendation ?? 'CONDITIONAL';

  let devexLine = '';
  try {
    const devex = bundle.devex_excel_base64
      ? parseDevexExcel(Buffer.from(bundle.devex_excel_base64, 'base64'))
      : null;
    if (devex) {
      devexLine = `Pre-construction DEVEX: €${(devex.totalDevexEur / 1e6).toFixed(2)}M (internal: €${(devex.internalCostEur / 1e6).toFixed(2)}M, external: €${(devex.externalCostEur / 1e6).toFixed(2)}M)`;
    }
  } catch {
    // no-op
  }

  let upgradingLine = '';
  try {
    const u = bundle.upgrading_csv_text ? parseUpgradingCsv(bundle.upgrading_csv_text) : null;
    if (!u) throw new Error('missing upgrading csv');
    upgradingLine =
      `Gas CountryA H₂S injection limit: <${u.h2sThresholdPpm} ppm. ` +
      (u.upgradingCapexEur ? `Upgrading CAPEX: €${(u.upgradingCapexEur / 1e6).toFixed(2)}M. ` : '') +
      (u.upgradingOpexEurYearly ? `Annual upgrading OPEX: €${(u.upgradingOpexEurYearly / 1e3).toFixed(0)}K/yr. ` : '') +
      'Note: POME-heavy blends produce higher H₂S → amine scrubbing required → higher OPEX.';
  } catch {
    upgradingLine = 'Gas CountryA H₂S injection limit: <4 ppm. Upgrading required for POME-heavy biomass blends.';
  }

  const systemPrompt = [
    'You are a senior investment analyst for the WTB Waste-to-Biomethane spatial intelligence platform.',
    'Answer concisely and quantitatively. Ground all answers in the scenario data provided.',
    'When asked about hypothetical changes, use the recalculate_financials tool to compute revised metrics — never estimate manually.',
    '',
    `Scenario: ${bundle.city_name}`,
    `CAPEX: €${(financial.projectedCapexEur / 1e6).toFixed(1)}M total`,
    `OPEX: €${(financial.projectedOpexEur / 1e6).toFixed(1)}M/yr`,
    `Revenue: €${(financial.projectedRevenueEur / 1e6).toFixed(1)}M/yr`,
    `Post-Tax ROI — P10: ${financial.stochasticRoi.P10.toFixed(1)}% | P50: ${financial.postTaxRoiPct.toFixed(1)}% | P90: ${financial.stochasticRoi.P90.toFixed(1)}%`,
    `Electricity: €${pricing.electricityPriceEurMwh}/MWh | CO₂: €${pricing.co2PriceEurTon}/ton | Heat: €${pricing.heatPriceEurMwh}/MWh`,
    `Corporate tax: ${pricing.corporateTaxRatePct.toFixed(0)}%`,
    `CI Score: ${financial.estimatedCiScoreGco2eMj.toFixed(2)} gCO₂e/MJ (${financial.ciMarketabilityBand})`,
    `Investment verdict: ${verdict}`,
    devexLine,
    upgradingLine,
  ].filter(Boolean).join('\n');

  return { financial, pricing, response: null, systemPrompt };
}

function appendScenarioDelta(
  controller: ReadableStreamDefaultController<Uint8Array>,
  encoder: TextEncoder,
  financial: FinancialProjection,
  pricing: PricingContext,
  params: Record<string, number>,
) {
  const revised = recalculateFinancials(financial, pricing, params);
  const delta = { original: financial, revised, params };
  controller.enqueue(encoder.encode(`\n\n__TOOL_RUNNING__:recalculate_financials\n`));
  controller.enqueue(encoder.encode(`__SCENARIO_DELTA__${JSON.stringify(delta)}__END__\n\n`));
  return revised;
}

async function runClaudeStream(
  controller: ReadableStreamDefaultController<Uint8Array>,
  encoder: TextEncoder,
  {
    question,
    history,
    systemPrompt,
    financial,
    pricing,
  }: {
    question: string;
    history: Anthropic.MessageParam[];
    systemPrompt: string;
    financial: FinancialProjection;
    pricing: PricingContext;
  },
) {
  const client = new Anthropic({ apiKey: resolveClaudeApiKey() ?? undefined });
  let messages: Anthropic.MessageParam[] = [...history, { role: 'user', content: question }];

  for (let turn = 0; turn < 4; turn++) {
    // D-041: stream text token-by-token instead of enqueuing the whole turn at
    // once (no more blank bubble until the turn finishes). on('text') fires per
    // delta while finalMessage() consumes the stream; the resolved message still
    // drives the tool-use loop below.
    const stream = client.messages.stream({
      model: process.env.WTB_CLAUDE_MODEL ?? 'claude-sonnet-4-6',
      max_tokens: 2048,
      system: systemPrompt,
      tools: [RECALC_TOOL],
      messages,
    });
    stream.on('text', (textDelta: string) => {
      controller.enqueue(encoder.encode(textDelta));
    });
    const resp = await stream.finalMessage();

    if (resp.stop_reason === 'end_turn') break;

    if (resp.stop_reason === 'tool_use') {
      const toolUseBlock = resp.content.find(
        (block): block is Anthropic.ToolUseBlock => block.type === 'tool_use',
      );
      if (!toolUseBlock) break;

      const params = toolUseBlock.input as Record<string, number>;
      const revised = appendScenarioDelta(controller, encoder, financial, pricing, params);

      const toolResult = {
        revisedRoi: `${revised.postTaxRoiPct.toFixed(1)}%`,
        revisedRevenue: `€${(revised.projectedRevenueEur / 1e6).toFixed(1)}M`,
        revisedOpex: `€${(revised.projectedOpexEur / 1e6).toFixed(1)}M/yr`,
        deltaRoiPp: `${(revised.postTaxRoiPct - financial.postTaxRoiPct).toFixed(1)} pp`,
        deltaRevenuePct: `${(((revised.projectedRevenueEur - financial.projectedRevenueEur) / financial.projectedRevenueEur) * 100).toFixed(1)}%`,
      };

      messages = [
        ...messages,
        { role: 'assistant', content: resp.content },
        {
          role: 'user',
          content: [
            {
              type: 'tool_result' as const,
              tool_use_id: toolUseBlock.id,
              content: JSON.stringify(toolResult),
            },
          ],
        },
      ];
      continue;
    }

    break;
  }
}

async function callOpenAi(payload: Record<string, unknown>) {
  const apiKey = resolveOpenAiApiKey();
  if (!apiKey) {
    throw new Error('OpenAI fallback is unavailable because OPENAI_API_KEY / OPEN_AI_API_KEY is missing.');
  }

  const response = await fetch('https://api.openai.com/v1/chat/completions', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof data?.error?.message === 'string' ? data.error.message : response.statusText;
    throw new Error(`OpenAI API request failed (${response.status}): ${message}`);
  }
  return data as {
    choices?: Array<{
      message?: {
        content?: string | Array<{ text?: string; type?: string }>;
        tool_calls?: OpenAiToolCall[];
      };
    }>;
  };
}

function openAiText(content: string | Array<{ text?: string; type?: string }> | undefined): string {
  if (typeof content === 'string') return content;
  if (Array.isArray(content)) {
    return content
      .filter((block) => block?.type === 'text' && typeof block.text === 'string')
      .map((block) => block.text)
      .join('\n');
  }
  return '';
}

async function runOpenAiStream(
  controller: ReadableStreamDefaultController<Uint8Array>,
  encoder: TextEncoder,
  {
    question,
    history,
    systemPrompt,
    financial,
    pricing,
  }: {
    question: string;
    history: Anthropic.MessageParam[];
    systemPrompt: string;
    financial: FinancialProjection;
    pricing: PricingContext;
  },
) {
  const messages: Array<Record<string, unknown>> = [
    { role: 'system', content: systemPrompt },
    ...openAiHistoryFromAnthropic(history),
    { role: 'user', content: question },
  ];

  for (let turn = 0; turn < 4; turn++) {
    const data = await callOpenAi({
      model: OPENAI_MODEL,
      messages,
      tools: [OPENAI_RECALC_TOOL],
      tool_choice: 'auto',
      temperature: 0,
    });

    const message = data.choices?.[0]?.message ?? {};
    const contentText = openAiText(message.content);
    if (contentText) {
      controller.enqueue(encoder.encode(contentText));
    }

    const toolCall = message.tool_calls?.find(
      (candidate) => candidate.function?.name === 'recalculate_financials',
    );
    if (!toolCall?.function?.arguments) break;

    let params: Record<string, number> = {};
    try {
      params = JSON.parse(toolCall.function.arguments) as Record<string, number>;
    } catch {
      params = {};
    }

    const revised = appendScenarioDelta(controller, encoder, financial, pricing, params);
    const toolResult = {
      revisedRoi: `${revised.postTaxRoiPct.toFixed(1)}%`,
      revisedRevenue: `€${(revised.projectedRevenueEur / 1e6).toFixed(1)}M`,
      revisedOpex: `€${(revised.projectedOpexEur / 1e6).toFixed(1)}M/yr`,
      deltaRoiPp: `${(revised.postTaxRoiPct - financial.postTaxRoiPct).toFixed(1)} pp`,
      deltaRevenuePct: `${(((revised.projectedRevenueEur - financial.projectedRevenueEur) / financial.projectedRevenueEur) * 100).toFixed(1)}%`,
    };

    messages.push({
      role: 'assistant',
      content: contentText,
      tool_calls: [
        {
          id: toolCall.id,
          type: 'function',
          function: {
            name: 'recalculate_financials',
            arguments: toolCall.function.arguments,
          },
        },
      ],
    });
    messages.push({
      role: 'tool',
      tool_call_id: toolCall.id,
      content: JSON.stringify(toolResult),
    });
  }
}

export async function POST(req: NextRequest): Promise<Response> {
  const body = await req.json().catch(() => ({}));
  const question: string = (body as { question?: string }).question ?? '';
  const history = anthropicHistoryFromBody(body);
  if (!question.trim()) {
    return NextResponse.json({ error: 'Missing question' }, { status: 400 });
  }

  try {
    let bundle;
    try {
      bundle = await fetchFastApiJson<DashboardSourceBundle>('/api/v1/dashboard');
    } catch {
      const stream = new ReadableStream({
        start(c) {
          c.enqueue(new TextEncoder().encode(
            'No pipeline run data is available yet. Please run the spatial pipeline first to generate scenario data, then ask your questions here.',
          ));
          c.close();
        },
      });
      return new Response(stream, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
    }

    const context = await buildSystemPrompt(bundle);
    if (context.response || !context.systemPrompt || !context.financial || !context.pricing) {
      return context.response as Response;
    }

    const encoder = new TextEncoder();
    const claudeKey = resolveClaudeApiKey();
    const openAiFallbackEnabled = resolveOpenAiFallbackEnabled();
    const openAiKey = openAiFallbackEnabled ? resolveOpenAiApiKey() : null;

    const readable = new ReadableStream({
      async start(controller) {
        try {
          if (claudeKey) {
            try {
              await runClaudeStream(controller, encoder, {
                question,
                history,
                systemPrompt: context.systemPrompt!,
                financial: context.financial!,
                pricing: context.pricing!,
              });
              await writeLlmStatus({
                status: 'ok',
                provider: 'claude',
                fallback_provider: openAiKey ? 'openai' : 'none',
                stage: 'chat',
                message: openAiKey
                  ? 'Claude chat is active. OpenAI fallback is ready.'
                  : 'Claude chat is active. OpenAI fallback is disabled.',
              });
              controller.close();
              return;
            } catch (claudeError) {
              const exactClaudeProblem = toErrorMessage(claudeError);
              if (!openAiKey) {
                const message =
                  `Claude failed during chat: ${exactClaudeProblem}. ` +
                  openAiFallbackUnavailableMessage();
                await writeLlmStatus({
                  status: 'error',
                  provider: 'claude',
                  fallback_provider: 'none',
                  stage: 'chat',
                  message,
                });
                controller.enqueue(encoder.encode(message));
                controller.close();
                return;
              }

              await writeLlmStatus({
                status: 'warning',
                provider: 'claude',
                fallback_provider: 'openai',
                stage: 'chat',
                message: `Claude failed during chat: ${exactClaudeProblem}. Using OpenAI fallback.`,
              });
              await runOpenAiStream(controller, encoder, {
                question,
                history,
                systemPrompt: context.systemPrompt!,
                financial: context.financial!,
                pricing: context.pricing!,
              });
              controller.close();
              return;
            }
          }

          if (openAiKey) {
            await writeLlmStatus({
              status: 'warning',
              provider: 'openai',
              fallback_provider: 'none',
              stage: 'chat',
              message: 'Claude is not configured for chat. Using OpenAI fallback.',
            });
            await runOpenAiStream(controller, encoder, {
              question,
              history,
              systemPrompt: context.systemPrompt!,
              financial: context.financial!,
              pricing: context.pricing!,
            });
            controller.close();
            return;
          }

          const message =
            `Claude is unavailable because CLAUDE_API_KEY / ANTHROPIC_API_KEY is missing, and ${openAiFallbackUnavailableMessage()}`;
          await writeLlmStatus({
            status: 'error',
            provider: 'platform',
            fallback_provider: 'none',
            stage: 'chat',
            message,
          });
          controller.enqueue(encoder.encode(message));
          controller.close();
        } catch (openAiError) {
          const message = `Chat failed after provider fallback: ${toErrorMessage(openAiError)}`;
          await writeLlmStatus({
            status: 'error',
            provider: 'openai',
            fallback_provider: 'none',
            stage: 'chat',
            message,
          });
          controller.enqueue(encoder.encode(message));
          controller.close();
        }
      },
    });

    return new Response(readable, {
      headers: { 'Content-Type': 'text/plain; charset=utf-8' },
    });
  } catch (error) {
    const message = `Internal server error: ${toErrorMessage(error)}`;
    await writeLlmStatus({
      status: 'error',
      provider: 'platform',
      fallback_provider: 'none',
      stage: 'chat',
      message,
    });
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
