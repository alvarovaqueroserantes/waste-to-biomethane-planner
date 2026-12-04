import { NextResponse } from 'next/server';
import { fetchFastApiResponse } from '@/lib/server/fastapi';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function GET(_req: Request, props: { params: Promise<{ jobId: string }> }): Promise<NextResponse> {
  const params = await props.params;
  try {
    const response = await fetchFastApiResponse(`/api/v1/jobs/${encodeURIComponent(params.jobId)}/events`);
    const payload = await response.json().catch(() => ({ error: 'Invalid backend response' }));
    return NextResponse.json(payload, { status: response.status });
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : 'Unknown error' },
      { status: 500 },
    );
  }
}
