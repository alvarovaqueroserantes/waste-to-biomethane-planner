'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { getSiteArtifacts, type ArtifactCatalogItem } from '@/lib/api/site';
import { toErrorMessage } from '@/lib/api/errors';

export function useRunArtifacts(runRef: string | null) {
  const [artifacts, setArtifacts] = useState<ArtifactCatalogItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (targetRunRef = runRef) => {
    if (!targetRunRef) {
      setArtifacts([]);
      setError(null);
      return [];
    }
    setLoading(true);
    setError(null);
    try {
      const payload = await getSiteArtifacts(targetRunRef);
      const next = payload.catalog ?? payload.artifacts ?? [];
      setArtifacts(next);
      return next;
    } catch (err) {
      setArtifacts([]);
      setError(toErrorMessage(err, 'Could not load artifacts'));
      return [];
    } finally {
      setLoading(false);
    }
  }, [runRef]);

  useEffect(() => {
    setArtifacts([]);
    setError(null);
    if (runRef) refresh(runRef);
  }, [runRef, refresh]);

  const existingCount = useMemo(() => artifacts.filter((artifact) => artifact.exists !== false).length, [artifacts]);

  return { artifacts, existingCount, loading, error, refresh };
}
