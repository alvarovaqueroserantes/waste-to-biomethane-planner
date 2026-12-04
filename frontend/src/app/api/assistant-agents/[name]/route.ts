import { NextResponse } from 'next/server';
import { fetchFastApiResponse } from '@/lib/server/fastapi';

export const runtime = 'nodejs';

type RouteProps = { params: Promise<{ name: string }> };

function upstreamPath(name: string): string {
  return `/api/v1/assistant/agents/${encodeURIComponent(name)}`;
}

async function forward(path: string, init?: RequestInit): Promise<NextResponse> {
  const response = await fetchFastApiResponse(path, init);
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    return NextResponse.json(
      {
        error:
          payload && typeof payload === 'object' && 'detail' in payload
            ? String((payload as { detail: unknown }).detail)
            : `Agent request failed (${response.status})`,
      },
      { status: response.status || 502 },
    );
  }
  return NextResponse.json(payload);
}

interface PatchBody {
  model?: unknown;
}

/**
 * BFF proxy — PATCH `{ model }` to pin an agent's model (persisted override);
 * `model='auto'` clears it. Mirrors FastAPI
 * `PATCH /api/v1/assistant/agents/{name}`.
 */
export async function PATCH(req: Request, props: RouteProps): Promise<NextResponse> {
  const { name } = await props.params;
  if (!name) return NextResponse.json({ error: 'name required' }, { status: 400 });

  const body = (await req.json().catch(() => ({}))) as PatchBody;
  if (typeof body.model !== 'string' || body.model.length === 0) {
    return NextResponse.json({ error: 'model required' }, { status: 400 });
  }

  try {
    return await forward(upstreamPath(name), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: body.model }),
    });
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : 'Unknown error' },
      { status: 500 },
    );
  }
}

/** BFF proxy — DELETE an agent's model override (back to the dynamic policy). */
export async function DELETE(_req: Request, props: RouteProps): Promise<NextResponse> {
  const { name } = await props.params;
  if (!name) return NextResponse.json({ error: 'name required' }, { status: 400 });
  try {
    return await forward(upstreamPath(name), { method: 'DELETE' });
  } catch (error) {
    return NextResponse.json(
      { error: error instanceof Error ? error.message : 'Unknown error' },
      { status: 500 },
    );
  }
}
