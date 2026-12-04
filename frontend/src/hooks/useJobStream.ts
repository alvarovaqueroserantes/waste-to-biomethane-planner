'use client';

import { useCallback, useRef, useState } from 'react';
import type { JobEvent } from '@/lib/api/jobs';
import { useEventStream } from '@/lib/events/useEventStream';

const TERMINAL_TYPES = new Set(['completed', 'failed', 'cancelled']);

interface UseJobStreamReturn {
  activeJobId: string | null;
  events: JobEvent[];
  error: string | null;
  start: (jobId: string) => void;
  stop: () => void;
  clear: () => void;
}

/**
 * SSE-based job stream. Delegates to `useEventStream` for resilience
 * (exponential backoff, LRU dedup, pause-on-hidden) — D-045: a transient
 * connection drop now reconnects instead of permanently giving up. Public API
 * is unchanged so existing consumers need no edits.
 */
export function useJobStream(onTerminal?: (events: JobEvent[]) => void | Promise<void>): UseJobStreamReturn {
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const eventsRef = useRef<JobEvent[]>([]);
  const onTerminalRef = useRef(onTerminal);
  onTerminalRef.current = onTerminal;

  const url = activeJobId ? `/api/jobs/${encodeURIComponent(activeJobId)}/stream` : null;

  useEventStream<JobEvent>({
    url,
    onOpen: () => setError(null),
    onMessage: (event) => {
      eventsRef.current = [...eventsRef.current, event];
      setEvents([...eventsRef.current]);
      if (event.eventType && TERMINAL_TYPES.has(event.eventType)) {
        // Terminal event → drop the URL so useEventStream closes and does NOT
        // attempt a reconnect, then notify the caller.
        setActiveJobId(null);
        onTerminalRef.current?.(eventsRef.current);
      }
    },
    onError: () => setError('Stream interrupted — reconnecting…'),
  });

  const start = useCallback((jobId: string) => {
    eventsRef.current = [];
    setEvents([]);
    setError(null);
    setActiveJobId(jobId);
  }, []);

  const stop = useCallback(() => setActiveJobId(null), []);

  const clear = useCallback(() => {
    eventsRef.current = [];
    setEvents([]);
  }, []);

  return { activeJobId, events, error, start, stop, clear };
}
