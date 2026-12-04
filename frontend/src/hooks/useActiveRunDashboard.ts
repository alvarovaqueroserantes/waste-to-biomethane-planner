'use client';

import { useCallback, useEffect, useState } from 'react';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { getSiteDashboard } from '@/lib/api/site';
import { toErrorMessage } from '@/lib/api/errors';

function cacheKey(runRef: string) { return `wtb:cache:dashboard:${runRef}`; }

function readCache(runRef: string): SiteDashboardResponse | null {
  try {
    const raw = localStorage.getItem(cacheKey(runRef));
    return raw ? (JSON.parse(raw) as SiteDashboardResponse) : null;
  } catch { return null; }
}

function writeCache(runRef: string, data: SiteDashboardResponse) {
  try { localStorage.setItem(cacheKey(runRef), JSON.stringify(data)); } catch { /* quota exceeded */ }
}

export function useActiveRunDashboard(runRef: string | null) {
  const [dashboard, setDashboard] = useState<SiteDashboardResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<Date | null>(null);

  const refresh = useCallback(async (targetRunRef = runRef) => {
    if (!targetRunRef) {
      setDashboard(null);
      setError(null);
      setLoading(false);
      return null;
    }
    setLoading(true);
    setError(null);
    try {
      const payload = await getSiteDashboard(targetRunRef);
      setDashboard(payload);
      setLastUpdatedAt(new Date());
      writeCache(targetRunRef, payload);
      return payload;
    } catch (err) {
      // Serve stale cache when offline
      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        const cached = readCache(targetRunRef);
        if (cached) {
          setDashboard(cached);
          setError(null);
          setLoading(false);
          return cached;
        }
      }
      setDashboard(null);
      setError(toErrorMessage(err, 'Could not load run dashboard'));
      return null;
    } finally {
      setLoading(false);
    }
  }, [runRef]);

  useEffect(() => {
    setDashboard(null);
    setError(null);
    if (runRef) refresh(runRef);
  }, [runRef, refresh]);

  return { dashboard, loading, error, refresh, setDashboard, lastUpdatedAt };
}
