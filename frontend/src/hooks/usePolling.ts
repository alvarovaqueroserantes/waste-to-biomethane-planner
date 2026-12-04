'use client';
import { useRef, useState, useCallback, useEffect } from 'react';

export interface UsePollingOptions<T> {
  intervalMs: number;
  onData: (data: T) => boolean; // return true to stop
  timeoutMs?: number;
}

export function usePolling<T = unknown>(options: UsePollingOptions<T>) {
  const { intervalMs, onData, timeoutMs } = options;
  const [running, setRunning] = useState(false);
  const intervalRef = useRef<NodeJS.Timeout | null>(null);
  const timeoutRef  = useRef<NodeJS.Timeout | null>(null);
  const onDataRef   = useRef(onData);
  onDataRef.current = onData;

  const stop = useCallback(() => {
    if (intervalRef.current) clearInterval(intervalRef.current);
    if (timeoutRef.current)  clearTimeout(timeoutRef.current);
    intervalRef.current = null;
    timeoutRef.current  = null;
    setRunning(false);
  }, []);

  const start = useCallback((url: string) => {
    if (intervalRef.current) return;
    setRunning(true);
    const tick = async () => {
      try {
        const res = await fetch(`${url}${url.includes('?') ? '&' : '?'}_t=${Date.now()}`);
        if (!res.ok) return;
        const data: T = await res.json();
        if (onDataRef.current(data)) stop();
      } catch { /* retry next tick */ }
    };
    tick();
    intervalRef.current = setInterval(tick, intervalMs);
    if (timeoutMs) timeoutRef.current = setTimeout(stop, timeoutMs);
  }, [intervalMs, timeoutMs, stop]);

  useEffect(() => () => stop(), [stop]);
  return { running, start, stop };
}
