'use client';

/**
 * Swarm run launcher — the top control row of the /swarm Map tab.
 *
 * Gives the operator the two pre-run choices the product owner asked for, in one
 * place, without leaving the map:
 *   1. Country focus — which countries the autonomous random-region walk looks
 *      at (the load-bearing business case). Backed by a curated ISO-3166 list so
 *      undiscovered countries are selectable; discovered-count badges come from
 *      the live candidate summary.
 *   2. LLM provider — Claude (default) vs DeepSeek for the discovery tiers.
 *      Google Places / Brave are unaffected.
 *
 * Start is confirmed (a live run spends) and disabled while a run is active;
 * Stop halts the daemon + worker. Everything else on the tab (the map, the
 * other tabs) is unchanged.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Loader2, Play, Search, Square } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription } from '@/components/ui-v2/Card';
import { Button } from '@/components/ui-v2/Button';
import { Chip } from '@/components/ui-v2/Chip';
import { ConfirmDialog } from '@/components/ui-v2/ConfirmDialog';
import { toast } from '@/components/ui-v2/Toast';
import { useSwarmCandidates } from '@/hooks/useSwarmCandidates';
import {
  getSwarmRunStatus,
  startSwarmRun,
  stopSwarmRun,
  type SwarmProvider,
} from '@/lib/api/swarm';
import { SE_ASIA_CODES, SWARM_COUNTRY_GROUPS } from '@/lib/swarm/countries';

const PROVIDERS: { value: SwarmProvider; label: string; hint: string }[] = [
  { value: 'claude', label: 'Claude', hint: 'Anthropic — default, highest quality' },
  { value: 'deepseek', label: 'DeepSeek', hint: 'Lower cost; falls back to Claude without a key' },
];

const STATUS_POLL_MS = 8000;

export function SwarmRunControl() {
  // Discovered-count badges (live candidate facet counts).
  const { data: candidates } = useSwarmCandidates({});
  const byCountry = candidates?.summary.byCountry ?? {};

  const [selected, setSelected] = useState<Set<string>>(() => new Set(SE_ASIA_CODES));
  const [provider, setProvider] = useState<SwarmProvider>('claude');
  const [query, setQuery] = useState('');
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [starting, setStarting] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [running, setRunning] = useState(false);

  const mountedRef = useRef(true);

  const refreshStatus = useCallback(async () => {
    try {
      const status = await getSwarmRunStatus();
      if (mountedRef.current) setRunning(status.running);
    } catch {
      /* status is best-effort — leave the last known value */
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    void refreshStatus();
    const timer = setInterval(() => void refreshStatus(), STATUS_POLL_MS);
    return () => {
      mountedRef.current = false;
      clearInterval(timer);
    };
  }, [refreshStatus]);

  const toggle = useCallback((code: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });
  }, []);

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return SWARM_COUNTRY_GROUPS;
    return SWARM_COUNTRY_GROUPS.map((g) => ({
      region: g.region,
      countries: g.countries.filter(
        (c) => c.name.toLowerCase().includes(q) || c.code.toLowerCase().includes(q),
      ),
    })).filter((g) => g.countries.length > 0);
  }, [query]);

  const selectedCount = selected.size;
  const canStart = selectedCount > 0 && !running && !starting;

  const doStart = useCallback(async () => {
    setConfirmOpen(false);
    setStarting(true);
    try {
      const res = await startSwarmRun({
        countries: Array.from(selected),
        provider,
        mode: 'live',
      });
      if (res.started) {
        toast.success(
          'Swarm run started',
          `${res.countries?.length ?? selectedCount} countries · ${provider} · daemon ${res.daemonPid ?? '?'}`,
        );
        setRunning(true);
      } else {
        toast.error('Could not start run', res.error ?? 'Unknown error');
      }
    } catch (err) {
      toast.error('Could not start run', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      if (mountedRef.current) setStarting(false);
      void refreshStatus();
    }
  }, [selected, provider, selectedCount, refreshStatus]);

  const doStop = useCallback(async () => {
    setStopping(true);
    try {
      await stopSwarmRun();
      toast.success('Swarm run stopping', 'Daemon + worker signalled; budget + KG persist.');
      setRunning(false);
    } catch (err) {
      toast.error('Could not stop run', err instanceof Error ? err.message : 'Unknown error');
    } finally {
      if (mountedRef.current) setStopping(false);
      void refreshStatus();
    }
  }, [refreshStatus]);

  return (
    <Card variant="flat" padding="lg" className="mb-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <CardHeader className="p-0">
          <CardTitle className="text-title-sm">Start a run</CardTitle>
          <CardDescription>
            Focus the autonomous walk on chosen countries with a chosen discovery model.
            {running ? ' A run is currently active.' : ''}
          </CardDescription>
        </CardHeader>

        <div className="flex items-center gap-2">
          {running ? (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => void doStop()}
              loading={stopping}
              iconLeft={!stopping ? <Square size={14} strokeWidth={1.75} /> : undefined}
            >
              Stop run
            </Button>
          ) : (
            <Button
              variant="primary"
              size="sm"
              disabled={!canStart}
              onClick={() => setConfirmOpen(true)}
              iconLeft={
                starting ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <Play size={14} strokeWidth={1.75} />
                )
              }
            >
              Start run
            </Button>
          )}
        </div>
      </div>

      {/* Provider toggle */}
      <div className="mt-4">
        <p className="mb-1.5 text-caption-sm font-medium uppercase tracking-wide text-text-tertiary">
          Discovery model
        </p>
        <div className="flex flex-wrap gap-2">
          {PROVIDERS.map((p) => (
            <Chip
              key={p.value}
              interactive
              selected={provider === p.value}
              onClick={() => setProvider(p.value)}
              title={p.hint}
              disabled={running}
            >
              {p.label}
            </Chip>
          ))}
        </div>
      </div>

      {/* Country focus */}
      <div className="mt-4">
        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
          <p className="text-caption-sm font-medium uppercase tracking-wide text-text-tertiary">
            Country focus · {selectedCount} selected
          </p>
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="text-caption-sm text-brand-green-700 hover:underline disabled:opacity-40"
              onClick={() => setSelected(new Set(SE_ASIA_CODES))}
              disabled={running}
            >
              SE Asia
            </button>
            <button
              type="button"
              className="text-caption-sm text-text-secondary hover:underline disabled:opacity-40"
              onClick={() => setSelected(new Set())}
              disabled={running}
            >
              Clear
            </button>
          </div>
        </div>

        <div className="relative mb-3 max-w-xs">
          <Search
            size={14}
            strokeWidth={1.5}
            aria-hidden="true"
            className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-text-tertiary"
          />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search countries…"
            aria-label="Search countries"
            className="h-8 w-full rounded-md border border-border-subtle bg-surface-sheet pl-8 pr-3 text-body-sm text-text-primary placeholder:text-text-tertiary focus-visible:outline-none focus-visible:shadow-focus-green"
          />
        </div>

        <div className="space-y-3">
          {groups.map((g) => (
            <div key={g.region}>
              <p className="mb-1.5 text-caption-sm text-text-tertiary">{g.region}</p>
              <div className="flex flex-wrap gap-1.5">
                {g.countries.map((c) => {
                  const count = byCountry[c.code] ?? 0;
                  return (
                    <Chip
                      key={c.code}
                      interactive
                      size="sm"
                      selected={selected.has(c.code)}
                      onClick={() => toggle(c.code)}
                      disabled={running}
                      suffix={
                        count > 0 ? (
                          <span className="tabular-nums text-text-tertiary">{count}</span>
                        ) : undefined
                      }
                      title={count > 0 ? `${count} discovered so far` : 'Not yet explored'}
                    >
                      {c.name}
                    </Chip>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        tone="primary"
        title="Start a live swarm run?"
        description={`This launches a live, budget-governed run across ${selectedCount} ${
          selectedCount === 1 ? 'country' : 'countries'
        } using ${provider === 'claude' ? 'Claude' : 'DeepSeek'} for discovery. It spends real provider + LLM budget until the daily cap or 12h stop.`}
        confirmLabel="Start run"
        loading={starting}
        onConfirm={() => void doStart()}
      />
    </Card>
  );
}
