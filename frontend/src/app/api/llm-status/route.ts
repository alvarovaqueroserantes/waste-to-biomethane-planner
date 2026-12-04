import { NextResponse } from 'next/server';
import { fetchFastApiJson } from '@/lib/server/fastapi';
import { isFastApiUnavailableError } from '@/lib/server/backendStatus';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function GET(): Promise<NextResponse> {
  try {
    const payload = await fetchFastApiJson('/api/v1/llm-status');
    return NextResponse.json(payload, {
      headers: { 'Cache-Control': 'no-store' },
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Unknown error';
    return NextResponse.json(
      {
        activeProvider: 'none',
        claudeConfigured: false,
        openaiConfigured: false,
        providerLabel: isFastApiUnavailableError(error) ? 'Backend warming' : 'LLM status error',
        status: isFastApiUnavailableError(error) ? 'warning' : 'error',
        statusLabel: isFastApiUnavailableError(error) ? 'Backend warm-up' : 'Error',
        message: isFastApiUnavailableError(error)
          ? 'The Python backend is starting. Provider health will populate automatically when FastAPI is ready.'
          : message,
        lastEvent: null,
      },
      { status: 200 },
    );
  }
}
