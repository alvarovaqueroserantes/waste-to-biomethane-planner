'use client';

import { useCallback, useEffect, useState } from 'react';
import { getRunTrace, type RunTrace } from '@/lib/api/runs';
import { toErrorMessage } from '@/lib/api/errors';

export function useRunTrace(runRef: string | null) {
  const [trace, setTrace] = useState<RunTrace | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (targetRunRef = runRef) => {
    if (!targetRunRef) {
      setTrace(null);
      setError(null);
      return null;
    }
    setLoading(true);
    setError(null);
    try {
      const payload = await getRunTrace(targetRunRef);
      setTrace(payload);
      return payload;
    } catch (err) {
      setTrace(null);
      setError(toErrorMessage(err, 'Could not load trace'));
      return null;
    } finally {
      setLoading(false);
    }
  }, [runRef]);

  useEffect(() => {
    setTrace(null);
    setError(null);
    if (runRef) refresh(runRef);
  }, [runRef, refresh]);

  return { trace, loading, error, refresh, setTrace };
}
