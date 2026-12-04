import { NextResponse } from 'next/server';
import { fetchFastApiResponse } from '@/lib/server/fastapi';

export const runtime = 'nodejs';

export async function GET(req: Request): Promise<NextResponse> {
  try {
    const { searchParams } = new URL(req.url);
    const runRef = searchParams.get('runRef');
    const query = runRef ? `?runRef=${encodeURIComponent(runRef)}` : '';
    const response = await fetchFastApiResponse(`/api/v1/final-memo${query}`);
    const payload = await response.json().catch(() => ({ error: 'Invalid backend response' }));
    return NextResponse.json(payload, { status: response.status });
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : 'Unknown error' },
      { status: 500 },
    );
  }
}
