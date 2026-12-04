'use client';

/**
 * INFINRG · Phase 5 Slice 8 — StartRunSheet
 *
 * Modal sheet that lets the user start a run from /site. Three inputs:
 *   - Scenario (radio chip)
 *   - Anchor latitude/longitude (or Maps URL paster)
 *   - Search radius (km)
 *
 * POSTs to /api/site/runs and on success: invalidates runs catalog,
 * updates the active runRef, and the SiteShell auto-loads the new run.
 */
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Loader2, Link as LinkIcon, MapPin, Crosshair } from 'lucide-react';
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetBody,
  SheetFooter,
} from '@/components/ui-v2/Sheet';
import { Button } from '@/components/ui-v2/Button';
import { Input } from '@/components/ui-v2/Input';
import { Chip } from '@/components/ui-v2/Chip';
import { Card, CardKicker } from '@/components/ui-v2/Card';
import { startSiteRun, getScenarios } from '@/lib/api/site';
import type { ScenarioSummary } from '@/lib/defaultScenario';
import { queryKeys } from '@/lib/query/queryKeys';
import { toast } from '@/components/ui-v2/Toast';
import { useSiteV2Store } from '@/lib/site/selectionStore';

function parseLatLon(input: string): { lat: number; lon: number } | null {
  // Accepts "lat,lon", "lat lon", or a Google Maps URL of the form
  // .../@<lat>,<lon>,<zoom>z or ?q=<lat>,<lon>
  const trimmed = input.trim();
  if (!trimmed) return null;
  const atMatch = trimmed.match(/@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/);
  if (atMatch) return { lat: Number(atMatch[1]), lon: Number(atMatch[2]) };
  const qMatch = trimmed.match(/q=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/);
  if (qMatch) return { lat: Number(qMatch[1]), lon: Number(qMatch[2]) };
  const pair = trimmed.match(/^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (pair) return { lat: Number(pair[1]), lon: Number(pair[2]) };
  return null;
}

export interface StartRunSheetProps {
  open: boolean;
  onClose: () => void;
}

export function StartRunSheet({ open, onClose }: StartRunSheetProps) {
  const router = useRouter();
  const qc = useQueryClient();
  const setActiveRunRef = useSiteV2Store((s) => s.setActiveRunRef);

  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenarioId, setScenarioId] = useState<string | null>(null);
  const [coords, setCoords] = useState('');
  const [radiusKm, setRadiusKm] = useState(50);
  const [coordsError, setCoordsError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    getScenarios()
      .then((res) => {
        if (cancelled) return;
        setScenarios(res.scenarios);
        if (res.scenarios.length > 0) setScenarioId(res.defaultScenarioId ?? res.scenarios[0].scenarioId);
      })
      .catch(() => {
        if (!cancelled) setScenarios([]);
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  // Auto-fill coords from selected scenario default
  useEffect(() => {
    if (!scenarioId) return;
    const s = scenarios.find((x) => x.scenarioId === scenarioId);
    if (s?.defaultAnchorSite && !coords.trim()) {
      setCoords(`${s.defaultAnchorSite.lat},${s.defaultAnchorSite.lon}`);
    }
    if (s?.defaultSearchRadiusKm) setRadiusKm(s.defaultSearchRadiusKm);
  }, [scenarioId, scenarios]); // eslint-disable-line react-hooks/exhaustive-deps

  const mutation = useMutation({
    mutationFn: async () => {
      const ll = parseLatLon(coords);
      if (!ll) throw new Error('Could not parse coordinates or Maps URL.');
      const scenario = scenarios.find((s) => s.scenarioId === scenarioId);
      return startSiteRun({
        mode: 'anchored_single_site',
        scenarioId: scenarioId,
        site: {
          label: scenario?.defaultAnchorLabel ?? null,
          lat: ll.lat,
          lon: ll.lon,
          source_type: coords.startsWith('http') ? 'maps_url' : 'lat_lon',
          source_value: coords,
        },
        searchRadiusKm: radiusKm,
        providers: { maps: true, web: true, rag: true, llm: true },
        options: { runSiteScout: true, runThermo: true, runTribunal: true },
      });
    },
    onSuccess: (res) => {
      toast.success('Run started', res.runRef ?? 'Pipeline scheduled');
      void qc.invalidateQueries({ queryKey: queryKeys.runs.all });
      if (res.runRef) {
        setActiveRunRef(res.runRef);
        router.push(`/site?runRef=${encodeURIComponent(res.runRef)}`);
      }
      onClose();
    },
    onError: (err) => {
      toast.error('Could not start run', err instanceof Error ? err.message : 'Unknown error');
    },
  });

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setCoordsError(null);
    if (!parseLatLon(coords)) {
      setCoordsError('Use "lat,lon" or paste a Google Maps URL.');
      return;
    }
    mutation.mutate();
  };

  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent position="right" size="lg" className="flex flex-col">
        <SheetHeader className="border-b-0 pb-2">
          <div>
            <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
              Start a run
            </p>
            <SheetTitle>Anchor a corridor.</SheetTitle>
            <p className="mt-2 font-humanist text-[14px] leading-relaxed text-text-secondary">
              Pick a scenario or drop a Google Maps URL. The platform sources,
              verifies, debates, and signs.
            </p>
          </div>
        </SheetHeader>
        <form onSubmit={onSubmit} className="flex flex-1 flex-col">
          <SheetBody className="flex flex-col gap-6">
            <section>
              <CardKicker>Scenario</CardKicker>
              <div
                role="radiogroup"
                aria-label="Scenario"
                className="mt-2 flex flex-wrap gap-1.5"
              >
                {scenarios.length === 0 ? (
                  <p className="text-body-sm text-text-muted">Loading scenarios…</p>
                ) : (
                  scenarios.map((s) => (
                    <Chip
                      key={s.scenarioId}
                      interactive
                      role="radio"
                      aria-checked={scenarioId === s.scenarioId}
                      selected={scenarioId === s.scenarioId}
                      onClick={() => setScenarioId(s.scenarioId)}
                      size="md"
                    >
                      {s.label}
                    </Chip>
                  ))
                )}
              </div>
              {scenarios.find((s) => s.scenarioId === scenarioId)?.description ? (
                <p className="mt-2 text-caption-sm text-text-muted">
                  {scenarios.find((s) => s.scenarioId === scenarioId)?.description}
                </p>
              ) : null}
            </section>

            <section>
              <Input
                label={
                  <span className="inline-flex items-center gap-1.5">
                    <MapPin size={12} strokeWidth={1.5} /> Anchor coordinates
                  </span>
                }
                hint='Paste "lat,lon" (e.g. 10.5,20.5) or a Google Maps URL containing the marker.'
                value={coords}
                onChange={(e) => setCoords(e.target.value)}
                placeholder="10.5,20.5"
                prefix={<LinkIcon size={14} strokeWidth={1.5} />}
                error={coordsError ?? undefined}
                size="md"
              />
            </section>

            <section>
              <Input
                label={
                  <span className="inline-flex items-center gap-1.5">
                    <Crosshair size={12} strokeWidth={1.5} /> Search radius (km)
                  </span>
                }
                type="number"
                min={5}
                max={250}
                value={radiusKm}
                onChange={(e) => setRadiusKm(Math.max(1, Math.min(250, Number(e.target.value))))}
                size="md"
              />
            </section>

            <Card variant="flat" padding="md" className="bg-stone-100">
              <CardKicker>Providers</CardKicker>
              <p className="mt-1 text-caption-sm text-text-muted">
                Maps · Web · RAG · LLM — all enabled by default. The Tribunal runs at the
                end of the pipeline.
              </p>
            </Card>
          </SheetBody>
          <SheetFooter>
            <Button type="button" variant="ghost" size="md" onClick={onClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="md"
              loading={mutation.isPending}
              iconRight={mutation.isPending ? <Loader2 size={14} className="animate-spin" /> : undefined}
            >
              Start run
            </Button>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  );
}
