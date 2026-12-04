'use client';

import { useCallback, useEffect, useState } from 'react';

export interface StageRunEntry {
  runRef: string;
  durationSeconds: number;
  completedAt: string;
}

export type StageHistoryMap = Record<string, StageRunEntry[]>;

interface UseStageHistoryReturn {
  history: StageHistoryMap;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

export function useStageHistory(limit = 5): UseStageHistoryReturn {
  const [history, setHistory] = useState<StageHistoryMap>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetch_ = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/runs/stage-history?limit=${limit}`);
      if (!res.ok) throw new Error(`Stage history fetch failed: ${res.status}`);
      const data = await res.json() as StageHistoryMap;
      setHistory(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setLoading(false);
    }
  }, [limit]);

  useEffect(() => { fetch_(); }, [fetch_]);

  return { history, loading, error, refresh: fetch_ };
}
