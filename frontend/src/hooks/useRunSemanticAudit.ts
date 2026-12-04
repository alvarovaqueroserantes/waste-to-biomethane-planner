'use client';

import { useCallback, useEffect, useState } from 'react';
import { getSemanticAudit, type SemanticAuditResponse } from '@/lib/api/site';
import { toErrorMessage } from '@/lib/api/errors';

export function useRunSemanticAudit(runRef: string | null) {
  const [audit, setAudit] = useState<SemanticAuditResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (targetRunRef = runRef) => {
    if (!targetRunRef) {
      setAudit(null);
      setError(null);
      return null;
    }
    setLoading(true);
    setError(null);
    try {
      const payload = await getSemanticAudit(targetRunRef);
      setAudit(payload);
      return payload;
    } catch (err) {
      setAudit(null);
      setError(toErrorMessage(err, 'Could not load semantic audit'));
      return null;
    } finally {
      setLoading(false);
    }
  }, [runRef]);

  useEffect(() => {
    setAudit(null);
    setError(null);
    if (runRef) refresh(runRef);
  }, [runRef, refresh]);

  return { audit, loading, error, refresh };
}
