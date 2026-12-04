import { fetchFastApiResponse } from '@/lib/server/fastapi';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function GET(_req: Request, props: { params: Promise<{ jobId: string }> }): Promise<Response> {
  const params = await props.params;
  try {
    const upstream = await fetchFastApiResponse(
      `/api/v1/jobs/${encodeURIComponent(params.jobId)}/stream`,
      { headers: { Accept: 'text/event-stream' } },
    );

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
