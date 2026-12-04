import { NextResponse } from 'next/server';
import { loadDashboardPayload } from '@/lib/dashboardLoader';
import { createEmptyDashboardPayload } from '@/lib/dashboardEmpty';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function GET(req: Request): Promise<NextResponse> {
  try {
    const { searchParams } = new URL(req.url);
    const runRef = searchParams.get('runRef') ?? undefined;
    const payload = await loadDashboardPayload(runRef);

    if (!payload) {
      return NextResponse.json(createEmptyDashboardPayload());
    }

    return NextResponse.json(payload, {
      headers: { 'Cache-Control': 'public, s-maxage=60, stale-while-revalidate=120' },
    });
  } catch (e) {
    console.error('[/api/dashboard]', e);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}
