'use client';

/**
 * INFINRG · Phase 5 Slice 6 — LandingHero
 *
 * Display headline + URL/coord paster + scenario chips. Submitting starts
 * a real pipeline run via /api/site/runs and routes to /site?runRef.
 */
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link as LinkIcon, ArrowRight, Loader2 } from 'lucide-react';
import { Input } from '@/components/ui-v2/Input';
import { Button } from '@/components/ui-v2/Button';
import { Chip } from '@/components/ui-v2/Chip';
import { startSiteRun } from '@/lib/api/site';
import { queryKeys } from '@/lib/query/queryKeys';
import { toast } from '@/components/ui-v2/Toast';
import type { ScenarioSummary } from '@/lib/defaultScenario';

const HEADLINE = 'Locate the next biomethane corridor.';

function parseLatLon(s: string): { lat: number; lon: number } | null {
  const trimmed = s.trim();
  if (!trimmed) return null;
  const at = trimmed.match(/@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/);
  if (at) return { lat: Number(at[1]), lon: Number(at[2]) };
  const q = trimmed.match(/q=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/);
  if (q) return { lat: Number(q[1]), lon: Number(q[2]) };
  const pair = trimmed.match(/^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (pair) return { lat: Number(pair[1]), lon: Number(pair[2]) };
  return null;
}

export interface LandingHeroProps {
  scenarios?: ScenarioSummary[];
}

export function LandingHero({ scenarios = [] }: LandingHeroProps) {
  const router = useRouter();
  const qc = useQueryClient();
  const [url, setUrl] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [show, setShow] = useState(false);

  useEffect(() => {
    const t = window.setTimeout(() => setShow(true), 60);
    return () => window.clearTimeout(t);
  }, []);

  const startMutation = useMutation({
    mutationFn: async (input: { mapsUrl?: string; scenarioId?: string }) => {
      const scenario =
        scenarios.find((s) => s.scenarioId === input.scenarioId) ?? scenarios[0];
      if (!scenario) throw new Error('No scenarios available.');

      let lat: number | undefined;
      let lon: number | undefined;
      let sourceType = 'lat_lon';
      let sourceValue = input.mapsUrl ?? '';

      if (input.mapsUrl) {
        const ll = parseLatLon(input.mapsUrl);
        if (!ll) throw new Error('Could not parse the URL — paste a Google Maps link or "lat,lon".');
        lat = ll.lat;
        lon = ll.lon;
        sourceType = input.mapsUrl.startsWith('http') ? 'maps_url' : 'lat_lon';
      } else if (scenario.defaultAnchorSite) {
        lat = scenario.defaultAnchorSite.lat;
        lon = scenario.defaultAnchorSite.lon;
        sourceValue = `${lat},${lon}`;
      } else {
        throw new Error('Scenario has no default anchor — paste coords or a Maps URL.');
      }

      return startSiteRun({
        mode: 'anchored_single_site',
        scenarioId: scenario.scenarioId,
        site: {
          label: scenario.defaultAnchorLabel ?? null,
          lat,
          lon,
          source_type: sourceType,
          source_value: sourceValue,
        },
        searchRadiusKm: scenario.defaultSearchRadiusKm ?? 50,
        providers: { maps: true, web: true, rag: true, llm: true },
        options: { runSiteScout: true, runThermo: true, runTribunal: true },
      });
    },
    onSuccess: (res) => {
      toast.success('Run started', res.runRef);
      void qc.invalidateQueries({ queryKey: queryKeys.runs.all });
      if (res.runRef) {
        router.push(`/site?runRef=${encodeURIComponent(res.runRef)}`);
      } else {
        router.push('/site');
      }
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : 'Could not start the run.';
      setError(msg);
      toast.error('Could not start run', msg);
    },
  });

  const submit = (payload: { mapsUrl?: string; scenarioId?: string }) => {
    setError(null);
    startMutation.mutate(payload);
  };

  return (
    <section className="flex flex-col gap-7">
      <h1
        className="font-display text-display-md sm:text-display-lg xl:text-display-xl text-text-primary [text-wrap:balance] leading-[1.04] tracking-[-0.03em] break-words"
        aria-label={HEADLINE}
        style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}
      >
        <span aria-hidden="true">
          {HEADLINE.split(' ').map((word, wi, words) => (
            <span key={wi} className="inline-block whitespace-nowrap">
              {word.split('').map((c, i) => (
                <span
                  key={i}
                  className="inline-block transition-[transform,opacity] motion-reduce:transition-none"
                  style={{
                    transform: show ? 'translateY(0)' : 'translateY(0.5rem)',
                    opacity: show ? 1 : 0,
                    transitionDuration: '700ms',
                    transitionTimingFunction: 'cubic-bezier(0.16, 1, 0.3, 1)',
                    transitionDelay: `${Math.min((wi * 6 + i) * 14, 540)}ms`,
                  }}
                >
                  {c}
                </span>
              ))}
              {wi < words.length - 1 ? <span> </span> : null}
            </span>
          ))}
        </span>
      </h1>

      <p className="max-w-[42rem] text-body-lg text-text-secondary">
        Drop a Maps URL. Pick a scenario. Watch the platform source, verify, debate, sign.
      </p>

      <form
        className="flex w-full max-w-[44rem] flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!url.trim()) {
            setError('Paste a Google Maps URL or "lat,lon" — or pick a scenario below.');
            return;
          }
          submit({ mapsUrl: url.trim() });
        }}
      >
        <div className="flex flex-col items-stretch gap-2 sm:flex-row sm:items-start">
          <div className="flex-1">
            <Input
              aria-label="Google Maps URL or coordinates"
              placeholder="Paste a Maps URL or “lat,lon”"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              prefix={<LinkIcon size={16} strokeWidth={1.5} />}
              error={error ?? undefined}
              size="lg"
              disabled={startMutation.isPending}
            />
          </div>
          <Button
            type="submit"
            size="lg"
            disabled={startMutation.isPending}
            iconRight={
              startMutation.isPending ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <ArrowRight size={16} />
              )
            }
          >
            {startMutation.isPending ? 'Starting…' : 'Anchor run'}
          </Button>
        </div>

        {scenarios.length > 0 ? (
          <div
            className="flex flex-wrap items-center gap-2"
            role="radiogroup"
            aria-label="Scenarios"
          >
            <span className="text-caption-sm text-text-muted">— or pick a scenario</span>
            {scenarios.slice(0, 4).map((s) => (
              <Chip
                key={s.scenarioId}
                interactive
                variant="brand"
                size="md"
                onClick={() => submit({ scenarioId: s.scenarioId })}
                disabled={startMutation.isPending}
                role="radio"
                aria-checked={false}
              >
                {s.label}
              </Chip>
            ))}
          </div>
        ) : null}
      </form>
    </section>
  );
}
