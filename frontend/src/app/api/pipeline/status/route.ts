import { NextResponse } from 'next/server';
import { fetchFastApiJson } from '@/lib/server/fastapi';

export const runtime = 'nodejs';

export async function GET(): Promise<NextResponse> {
  try {
    const payload = await fetchFastApiJson('/api/v1/pipeline/status');
    return NextResponse.json(payload, { headers: { 'Cache-Control': 'no-store' } });
  } catch {
    return NextResponse.json({ stage: null, state: 'idle' });
  }
}
