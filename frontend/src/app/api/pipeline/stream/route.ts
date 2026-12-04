import { fetchFastApiResponse } from '@/lib/server/fastapi';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/**
 * Roadmap 5.1 (Step 16) — BFF proxy that pipes the FastAPI pipeline
 * SSE stream straight to the browser. Mirrors the existing
 * `/api/jobs/[jobId]/stream` route handler so both stream surfaces use
 * the same pattern.
 */
export async function GET(): Promise<Response> {
  try {
    const upstream = await fetchFastApiResponse('/api/v1/pipeline/stream', {
      headers: { Accept: 'text/event-stream' },
    });

    if (!upstream.ok) {
      return new Response(upstream.body, { status: upstream.status });
    }

    return new Response(upstream.body, {
      status: 200,
      headers: {
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache',
        Connection: 'keep-alive',
      },
    });
  } catch (error) {
    return new Response(
      `data: ${JSON.stringify({ error: error instanceof Error ? error.message : 'Stream error' })}\n\n`,
      { status: 500, headers: { 'Content-Type': 'text/event-stream' } },
    );
  }
}
