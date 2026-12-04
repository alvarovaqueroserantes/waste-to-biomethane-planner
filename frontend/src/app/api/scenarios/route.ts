import { NextResponse } from 'next/server';
import { fetchFastApiJson } from '@/lib/server/fastapi';
import { DEFAULT_SCENARIO_CATALOG } from '@/lib/defaultScenario';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function GET(): Promise<NextResponse> {
  try {
    const payload = await fetchFastApiJson('/api/v1/scenarios');
    return NextResponse.json(payload, {
      headers: { 'Cache-Control': 'no-store' },
    });
  } catch (error) {
    return NextResponse.json(
      {
        ...DEFAULT_SCENARIO_CATALOG,
        error: error instanceof Error ? error.message : 'Unknown error',
      },
      { status: 200 },
    );
  }
}
