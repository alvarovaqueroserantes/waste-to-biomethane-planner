'use client';

/**
 * INFINRG · Phase 5 Slice 5.2 — useEventStream<T>
 *
 * Unified Server-Sent-Events primitive. Replaces `useJobStream` /
 * `usePipelineStatusStream` boilerplate and gives every consumer the same
 * resilience guarantees:
 *
 *   - exponential backoff (200ms → 4s, capped after 5 attempts)
 *   - LRU dedup window (size 256) keyed by caller-supplied `dedupBy`
 *   - pause on document.hidden, resume on visible
 *   - clean abort on unmount or URL change
 *   - typed event payloads (T) decoded via caller-supplied `parse`
 *
 * Phase 3 §C.3 contract.
 */
import { useEffect, useRef, useState, useCallback } from 'react';

export type EventStreamStatus = 'idle' | 'open' | 'closed' | 'error' | 'paused';

export interface UseEventStreamOptions<T> {
  /** Endpoint URL — `null`/`undefined` disables the stream. */
  url: string | null | undefined;
  /** Parse raw `MessageEvent.data` into your typed payload. Return null to drop. */
  parse?: (raw: string) => T | null;
  /** Called for every distinct message after dedup. */
  onMessage: (msg: T) => void;
  /** Called when the connection opens. */
  onOpen?: () => void;
  /** Called when an error occurs (still subject to backoff). */
  onError?: (err: unknown) => void;
  /** Per-message dedup key. Defaults to JSON.stringify(msg). */
  dedupBy?: (msg: T) => string;
  /** Disable the stream while keeping it mounted. */
  enabled?: boolean;
  /** Max retry attempts before giving up. Default 5. */
  maxAttempts?: number;
  /** Backoff schedule (ms) per attempt. Default [200, 500, 1000, 2000, 4000]. */
  backoffMs?: readonly number[];
  /** Pause on `document.hidden`. Default true. */
  pauseOnHidden?: boolean;
  /** Specific event names to listen to (in addition to `message`). */
  namedEvents?: readonly string[];
}

const DEDUP_WINDOW = 256;

export function useEventStream<T = unknown>(opts: UseEventStreamOptions<T>) {
  const {
    url,
    parse = (raw) => JSON.parse(raw) as T,
    onMessage,
    onOpen,
    onError,
    dedupBy,
    enabled = true,
    maxAttempts = 5,
    backoffMs = [200, 500, 1000, 2000, 4000],
    pauseOnHidden = true,
    namedEvents,
  } = opts;

  const [status, setStatus] = useState<EventStreamStatus>('idle');
  const [attempt, setAttempt] = useState(0);

  // Keep callbacks fresh without re-opening the stream on every render.
  const onMessageRef = useRef(onMessage);
  const onOpenRef = useRef(onOpen);
  const onErrorRef = useRef(onError);
  const parseRef = useRef(parse);
  const dedupByRef = useRef(dedupBy);
  onMessageRef.current = onMessage;
  onOpenRef.current = onOpen;
  onErrorRef.current = onError;
  parseRef.current = parse;
  dedupByRef.current = dedupBy;

  // Dedup buffer — bounded LRU.
  const seen = useRef<Set<string>>(new Set());
  const seenOrder = useRef<string[]>([]);
  const recordSeen = useCallback((key: string) => {
    if (seen.current.has(key)) return false;
    seen.current.add(key);
    seenOrder.current.push(key);
    if (seenOrder.current.length > DEDUP_WINDOW) {
      const dropped = seenOrder.current.shift();
      if (dropped) seen.current.delete(dropped);
    }
    return true;
  }, []);

  useEffect(() => {
    if (!enabled || !url) {
      setStatus('idle');
      return;
    }
    if (attempt >= maxAttempts) {
      setStatus('error');
      return;
    }

    let source: EventSource | null = null;
    let backoffTimer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    const open = () => {
      if (cancelled) return;
      setStatus('open');
      source = new EventSource(url);

      source.onopen = () => {
        if (cancelled) return;
        setStatus('open');
        setAttempt(0);
        onOpenRef.current?.();
      };

      const handle = (raw: string) => {
        if (cancelled) return;
        try {
          const msg = parseRef.current(raw);
          if (msg === null || msg === undefined) return;
          const key = dedupByRef.current ? dedupByRef.current(msg) : JSON.stringify(msg);
          if (!recordSeen(key)) return;
          onMessageRef.current(msg);
        } catch (err) {
          onErrorRef.current?.(err);
        }
      };

      source.onmessage = (e) => handle(e.data);
      namedEvents?.forEach((name) =>
        source!.addEventListener(name, (e) => handle((e as MessageEvent).data)),
      );

      source.onerror = (err) => {
        if (cancelled) return;
        onErrorRef.current?.(err);
        source?.close();
        source = null;
        const delay = backoffMs[Math.min(attempt, backoffMs.length - 1)];
        backoffTimer = setTimeout(() => {
          if (!cancelled) setAttempt((a) => a + 1);
        }, delay);
        setStatus('closed');
      };
    };

    const pauseIfHidden = () => {
      if (!pauseOnHidden) return;
      if (typeof document === 'undefined') return;
      if (document.hidden) {
        source?.close();
        source = null;
        setStatus('paused');
      } else if (status === 'paused') {
        open();
      }
    };

    document.addEventListener('visibilitychange', pauseIfHidden);
    open();

    return () => {
      cancelled = true;
      document.removeEventListener('visibilitychange', pauseIfHidden);
      if (backoffTimer) clearTimeout(backoffTimer);
      source?.close();
    };
    // We intentionally re-open on `attempt` change (the backoff loop)
    // and on URL change. enabled toggles re-mount the effect.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, enabled, attempt]);

  /** Manual retry — useful for "Stream interrupted — reconnect?" toasts. */
  const reconnect = useCallback(() => setAttempt(0), []);

  return { status, attempt, reconnect };
}
