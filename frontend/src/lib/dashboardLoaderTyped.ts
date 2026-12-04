/**
 * TD-005 — typed dashboard loader.
 *
 * Calls `GET /api/v1/dashboard/typed`, which returns the Pydantic-validated
 * `DashboardPayload` directly. The transformer-heavy legacy path
 * (`dashboardLoader.ts` → `transformers.ts`) remains for fields that have
 * not been ported yet (mapPoints, mapArcs, temporalPhases, devex).
 *
 * Strategy:
 *   • If `process.env.NEXT_PUBLIC_USE_TYPED_DASHBOARD === '1'`, use this
 *     loader. The Phase-1 fields (meta, financial, pricing, siteScout,
 *     tribunalSummary, provenance, candidateRegistry, anchoredSummary,
 *     qualitySignals, cognitive, runStages) come directly from the
 *     backend.
 *   • Phase-2 fields are still produced by the legacy transformer using
 *     the raw bundle from `/api/v1/dashboard`, then merged into the
 *     typed payload.
 *
 * Once the Phase-2 transformers are ported to Python, this loader becomes
 * the only path and `dashboardLoader.ts` + `transformers.ts` can be
 * deleted.
 */
import { fetchFastApiJson } from '@/lib/server/fastapi';
import type { DashboardPayload } from '@/types/dashboard';

interface TypedDashboardEmpty {
  runRef: null;
  status: 'empty';
  message?: string;
  partial: true;
}

type TypedDashboardResponse = (DashboardPayload & { partial?: boolean }) | TypedDashboardEmpty;

export function useTypedDashboardEndpoint(): boolean {
  return process.env.NEXT_PUBLIC_USE_TYPED_DASHBOARD === '1';
}

export async function loadDashboardPayloadTyped(
  runRef?: string,
): Promise<DashboardPayload | null> {
  try {
    const query = runRef ? `?runRef=${encodeURIComponent(runRef)}` : '';
    const payload = await fetchFastApiJson<TypedDashboardResponse>(
      `/api/v1/dashboard/typed${query}`,
    );

    // Empty response (no active run).
    if ((payload as TypedDashboardEmpty)?.status === 'empty') {
      return null;
    }

    return payload as DashboardPayload;
  } catch (e) {
    console.error('[loadDashboardPayloadTyped]', e);
    return null;
  }
}
