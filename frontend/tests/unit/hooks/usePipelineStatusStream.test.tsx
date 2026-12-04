/**
 * Step 16 (Roadmap 5.1) — usePipelineStatusStream hook tests.
 *
 * Verifies that the hook:
 *   • Opens an EventSource when enabled and parses `status` events.
 *   • Fires the terminal callback on a `complete` event.
 *   • Falls back to polling when EventSource is unavailable.
 *   • Cleans up the connection on unmount / on `enabled` flipping back
 *     to false (so dormant dashboards don't keep open streams).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { usePipelineStatusStream } from '@/hooks/usePipelineStatusStream';

interface FakeEventSourceInstance {
  url: string;
  closed: boolean;
  listeners: Map<string, ((event: MessageEvent) => void)[]>;
  onerror: ((event: Event) => void) | null;
  close(): void;
  addEventListener(type: string, fn: (event: MessageEvent) => void): void;
  removeEventListener(type: string, fn: (event: MessageEvent) => void): void;
  emit(type: string, data: object): void;
  triggerError(): void;
}

function makeFakeEventSource(): {
  ctor: (url: string) => FakeEventSourceInstance;
  instances: FakeEventSourceInstance[];
} {
  const instances: FakeEventSourceInstance[] = [];

  const ctor = (url: string): FakeEventSourceInstance => {
    const listeners = new Map<string, ((event: MessageEvent) => void)[]>();
    const instance: FakeEventSourceInstance = {
      url,
      closed: false,
      listeners,
      onerror: null,
      close() {
        this.closed = true;
      },
      addEventListener(type, fn) {
        const list = listeners.get(type) ?? [];
        list.push(fn);
        listeners.set(type, list);
      },
      removeEventListener(type, fn) {
        const list = listeners.get(type) ?? [];
        listeners.set(
          type,
          list.filter((handler) => handler !== fn),
        );
      },
      emit(type, data) {
        const list = listeners.get(type) ?? [];
        const fakeEvent = { data: JSON.stringify(data) } as MessageEvent;
        list.forEach((fn) => fn(fakeEvent));
      },
      triggerError() {
        this.onerror?.({} as Event);
      },
    };
    instances.push(instance);
    return instance;
  };

  return { ctor, instances };
}

describe('usePipelineStatusStream', () => {
  let originalEventSource: unknown;
  let fakeFactory: ReturnType<typeof makeFakeEventSource>;

  beforeEach(() => {
    originalEventSource = (globalThis as { EventSource?: unknown }).EventSource;
    fakeFactory = makeFakeEventSource();
    // Install a constructor-callable fake. The hook only uses
    // `new EventSource(url)`, so a function with the right shape works.
    (globalThis as { EventSource: unknown }).EventSource = function (
      this: FakeEventSourceInstance,
      url: string,
    ) {
      const inst = fakeFactory.ctor(url);
      Object.assign(this, inst);
      return inst;
    } as unknown as typeof EventSource;
  });

  afterEach(() => {
    (globalThis as { EventSource?: unknown }).EventSource = originalEventSource;
    vi.restoreAllMocks();
  });

  it('parses status events into the status field', async () => {
    const { result } = renderHook(() => usePipelineStatusStream({ enabled: true }));
    await waitFor(() => expect(fakeFactory.instances.length).toBe(1));
    const es = fakeFactory.instances[0];
    expect(es.url).toBe('/api/pipeline/stream');

    act(() => {
      es.emit('status', { state: 'running', stage: 'Stage A', progress: 10 });
    });

    await waitFor(() => {
      expect(result.current.status.stage).toBe('Stage A');
      expect(result.current.status.state).toBe('running');
      expect(result.current.status.progress).toBe(10);
      expect(result.current.transport).toBe('sse');
    });
  });

  it('fires onTerminal once when a complete event arrives', async () => {
    const onTerminal = vi.fn();
    renderHook(() =>
      usePipelineStatusStream({ enabled: true, onTerminal }),
    );
    await waitFor(() => expect(fakeFactory.instances.length).toBe(1));
    const es = fakeFactory.instances[0];

    act(() => {
      es.emit('complete', { state: 'completed', stage: 'Done', progress: 100 });
    });

    await waitFor(() => expect(onTerminal).toHaveBeenCalledTimes(1));
    expect(onTerminal).toHaveBeenCalledWith({
      state: 'completed',
      stage: 'Done',
      progress: 100,
    });
    // Stream must be closed after a complete event.
    expect(es.closed).toBe(true);
  });

  it('falls back to polling when EventSource is unavailable', async () => {
    // Drop the global EventSource so the hook takes the fallback branch.
    (globalThis as { EventSource?: unknown }).EventSource = undefined;
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ state: 'running', stage: 'Polled Stage', progress: 22 }),
    });
    (globalThis as { fetch: unknown }).fetch = fetchMock;

    const { result } = renderHook(() =>
      usePipelineStatusStream({ enabled: true, fallbackPollMs: 50 }),
    );

    await waitFor(() => expect(result.current.transport).toBe('polling'));
    await waitFor(() => expect(result.current.status.stage).toBe('Polled Stage'));
    expect(result.current.error).toMatch(/EventSource not supported/);
  });

  it('does not open a stream when disabled', () => {
    renderHook(() => usePipelineStatusStream({ enabled: false }));
    expect(fakeFactory.instances.length).toBe(0);
  });

  it('closes the stream on unmount', async () => {
    const { unmount } = renderHook(() => usePipelineStatusStream({ enabled: true }));
    await waitFor(() => expect(fakeFactory.instances.length).toBe(1));
    const es = fakeFactory.instances[0];
    unmount();
    expect(es.closed).toBe(true);
  });

  it('closes the stream when enabled flips back to false', async () => {
    const { result, rerender } = renderHook(
      ({ enabled }) => usePipelineStatusStream({ enabled }),
      { initialProps: { enabled: true } },
    );
    await waitFor(() => expect(fakeFactory.instances.length).toBe(1));
    const es = fakeFactory.instances[0];

    rerender({ enabled: false });
    await waitFor(() => expect(es.closed).toBe(true));
    expect(result.current.transport).toBe('idle');
  });

  it('switches to polling on stream error', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ state: 'running', stage: 'After Error', progress: 55 }),
    });
    (globalThis as { fetch: unknown }).fetch = fetchMock;

    const { result } = renderHook(() =>
      usePipelineStatusStream({ enabled: true, fallbackPollMs: 30 }),
    );
    await waitFor(() => expect(fakeFactory.instances.length).toBe(1));
    const es = fakeFactory.instances[0];

    act(() => {
      es.triggerError();
    });

    await waitFor(() => expect(result.current.transport).toBe('polling'));
    await waitFor(() => expect(result.current.status.stage).toBe('After Error'));
    expect(result.current.error).toMatch(/Stream interrupted/);
  });
});
