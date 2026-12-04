import { NextResponse } from 'next/server';
import { fetchFastApiResponse } from '@/lib/server/fastapi';

export const runtime = 'nodejs';

export async function GET(req: Request): Promise<NextResponse> {
  try {
    const { searchParams } = new URL(req.url);
    const runRef = searchParams.get('runRef');
    const query = runRef ? `?runRef=${encodeURIComponent(runRef)}` : '';
    const response = await fetchFastApiResponse(`/api/v1/site_scout${query}`);
    const payload = await response.json().catch(() => ({ data: null, generated: false, runRef: null }));
    return NextResponse.json(payload, { status: response.status });
  } catch {
    return NextResponse.json({ data: null, generated: false, runRef: null });
  }
}

export async function POST(req: Request): Promise<NextResponse> {
  try {
    const body = await req.text();
    const response = await fetchFastApiResponse('/api/v1/site_scout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body,
    });
    const payload = await response.json().catch(() => ({ started: false, error: 'Invalid backend response' }));
    return NextResponse.json(payload, { status: response.status });
  } catch (error) {
    return NextResponse.json(
      { started: false, error: error instanceof Error ? error.message : 'Unknown error' },
      { status: 500 },
    );
  }
}
