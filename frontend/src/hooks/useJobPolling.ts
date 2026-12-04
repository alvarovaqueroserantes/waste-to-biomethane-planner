'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { getJobEvents, type JobEvent } from '@/lib/api/jobs';

const TERMINAL_EVENTS = new Set(['completed', 'failed', 'cancelled']);

export function useJobPolling(onTerminal?: (events: JobEvent[]) => void | Promise<void>) {
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stop = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  }, []);

  const start = useCallback((jobId: string) => {
    setEvents([]);
    setError(null);
    setActiveJobId(jobId);
  }, []);

  useEffect(() => {
    if (!activeJobId) {
      stop();
      return undefined;
    }
    stop();
    intervalRef.current = setInterval(async () => {
      try {
        const nextEvents = await getJobEvents(activeJobId);
        setEvents(nextEvents);
        const last = String(nextEvents.at(-1)?.eventType ?? '').toLowerCase();
        if (TERMINAL_EVENTS.has(last)) {
          stop();
          setActiveJobId(null);
          await onTerminal?.(nextEvents);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Job polling failed');
      }
    }, 2000);

    return stop;
  }, [activeJobId, onTerminal, stop]);

  return { activeJobId, events, error, start, stop, clear: () => setEvents([]) };
}
