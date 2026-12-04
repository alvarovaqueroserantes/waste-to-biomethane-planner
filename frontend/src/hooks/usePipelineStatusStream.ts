'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

/** Pipeline status snapshot — matches the FastAPI `/api/v1/pipeline/stream` event payload. */
export interface PipelineStatus {
  state: string | null;
  stage: string | null;
  progress: number | null;
}

export interface UsePipelineStatusStreamOptions {
  /** When false, the hook is dormant — no stream, no polling. Default: true. */
  enabled?: boolean;
  /** Polling fallback interval when EventSource is unavailable. Default: 3000ms. */
  fallbackPollMs?: number;
  /** Called once when the pipeline reaches a terminal state. */
  onTerminal?: (snapshot: PipelineStatus) => void;
}

export interface UsePipelineStatusStreamReturn {
  status: PipelineStatus;
  connected: boolean;
  transport: 'sse' | 'polling' | 'idle';
  error: string | null;
}

const TERMINAL_STATES = new Set(['idle', 'completed', 'failed', 'cancelled']);
const EMPTY_STATUS: PipelineStatus = { state: null, stage: null, progress: null };

/**
 * Roadmap 5.1 (Step 16) — SSE-based pipeline status with polling fallback.
 *
 * Connects to `/api/pipeline/stream` (a BFF proxy over the FastAPI SSE
 * endpoint). On any stream error or when `EventSource` is unavailable,
 * automatically falls back to polling `/api/pipeline/status` at
 * `fallbackPollMs` cadence so the dashboard never loses status updates.
 *
 * `transport` exposes which path is active so the UI can show a "live"
 * indicator vs. the legacy polling experience.
 */
export function usePipelineStatusStream(
  options: UsePipelineStatusStreamOptions = {},
): UsePipelineStatusStreamReturn {
  const { enabled = true, fallbackPollMs = 3000, onTerminal } = options;

  const [status, setStatus] = useState<PipelineStatus>(EMPTY_STATUS);
  const [transport, setTransport] = useState<'sse' | 'polling' | 'idle'>('idle');
  const [error, setError] = useState<string | null>(null);
  const esRef = useRef<EventSource | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const onTerminalRef = useRef(onTerminal);
  onTerminalRef.current = onTerminal;
  const firedTerminalRef = useRef<string | null>(null);

  const closeStream = useCallback(() => {
    if (esRef.current) {
      esRef.current.close();
      esRef.current = null;
    }
  }, []);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const handleSnapshot = useCallback((snapshot: PipelineStatus) => {
    setStatus(snapshot);
    const stateKey = typeof snapshot.state === 'string' ? snapshot.state.toLowerCase() : '';
    if (stateKey && TERMINAL_STATES.has(stateKey) && firedTerminalRef.current !== stateKey) {
      firedTerminalRef.current = stateKey;
      onTerminalRef.current?.(snapshot);
    }
  }, []);

  const startPolling = useCallback(() => {
    stopPolling();
    setTransport('polling');
    const tick = async () => {
      try {
        const res = await fetch(`/api/pipeline/status?_t=${Date.now()}`);
        if (!res.ok) return;
        const data = (await res.json()) as PipelineStatus;
        handleSnapshot(data);
      } catch {
        // swallow; the next interval will retry.
      }
    };
    void tick();
    pollTimerRef.current = setInterval(tick, fallbackPollMs);
  }, [fallbackPollMs, handleSnapshot, stopPolling]);

  useEffect(() => {
    if (!enabled) {
      closeStream();
      stopPolling();
      setTransport('idle');
      return;
    }
    firedTerminalRef.current = null;

    if (typeof EventSource === 'undefined') {
      setError('EventSource not supported; using polling fallback.');
      startPolling();
      return () => {
        stopPolling();
      };
    }

    setError(null);
    setTransport('sse');
    const es = new EventSource('/api/pipeline/stream');
    esRef.current = es;

    const parse = (raw: string): PipelineStatus | null => {
      try {
        const parsed = JSON.parse(raw) as Partial<PipelineStatus>;
        return {
          state: typeof parsed.state === 'string' ? parsed.state : null,
          stage: typeof parsed.stage === 'string' ? parsed.stage : null,
          progress: typeof parsed.progress === 'number' ? parsed.progress : null,
        };
      } catch {
        return null;
      }
    };

    const statusListener = (event: MessageEvent) => {
      const snapshot = parse(event.data);
      if (snapshot) handleSnapshot(snapshot);
    };
    const completeListener = (event: MessageEvent) => {
      const snapshot = parse(event.data);
      if (snapshot) handleSnapshot(snapshot);
      closeStream();
      setTransport('idle');
    };
    es.addEventListener('status', statusListener as EventListener);
    es.addEventListener('complete', completeListener as EventListener);

    es.onerror = () => {
      // Stream error — fall back to polling so the UI keeps updating.
      // We don't surface this as a fatal error because polling is the
      // documented backstop and is functionally equivalent.
      setError('Stream interrupted; falling back to polling.');
      closeStream();
      startPolling();
    };

    return () => {
      es.removeEventListener('status', statusListener as EventListener);
      es.removeEventListener('complete', completeListener as EventListener);
      closeStream();
      stopPolling();
    };
  }, [enabled, closeStream, handleSnapshot, startPolling, stopPolling]);

  return {
    status,
    connected: transport !== 'idle',
    transport,
    error,
  };
}
