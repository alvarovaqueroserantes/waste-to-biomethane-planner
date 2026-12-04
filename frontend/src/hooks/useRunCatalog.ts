'use client';

import { useCallback, useEffect, useState } from 'react';
import { listRuns, type RunSummary } from '@/lib/api/runs';
import { toErrorMessage } from '@/lib/api/errors';

export function useRunCatalog() {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [latestRunRef, setLatestRunRef] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const payload = await listRuns();
      setRuns(payload.runs);
      setLatestRunRef(payload.latestRunRef);
      return payload.runs;
    } catch (err) {
      setError(toErrorMessage(err, 'Could not load runs'));
      setRuns([]);
      setLatestRunRef(null);
      return [];
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return { runs, latestRunRef, loading, error, refresh };
}
