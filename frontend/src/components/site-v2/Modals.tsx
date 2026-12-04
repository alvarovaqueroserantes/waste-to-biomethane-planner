'use client';

/**
 * INFINRG · Phase 5 — Modal sheets (Slot F)
 *
 * Memo · Executive · Tribunal · Chat. Each one renders the rich data
 * the dashboard payload exposes — KPI cards, structured policy
 * decisions, markdown memo, agent verdicts. No raw JSON dumps.
 */
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Sheet, SheetContent, SheetHeader, SheetBody, SheetTitle,
} from '@/components/ui-v2/Sheet';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui-v2/Tabs';
import { Card, CardKicker, CardTitle, CardDescription } from '@/components/ui-v2/Card';
import { Button } from '@/components/ui-v2/Button';
import { EmptyState } from '@/components/ui-v2/EmptyState';
import { Chip } from '@/components/ui-v2/Chip';
import { TribunalQuorum } from '@/components/brand/TribunalQuorum';
import { VerdictRune, type Verdict } from '@/components/brand/VerdictRune';
import { useSiteV2Store } from '@/lib/site/selectionStore';
import type { SiteDashboardResponse } from '@/lib/siteDashboardAdapter';
import { MessageSquare, TrendingUp, Coins, Wallet, Factory, Sparkles, Gauge } from 'lucide-react';

export function ModalSheets({ dashboard }: { dashboard?: SiteDashboardResponse }) {
  const { activeModal, closeModal } = useSiteV2Store();
  return (
    <>
      <MemoModal     open={activeModal === 'memo'}     onClose={closeModal} dashboard={dashboard} />
      <ExecModal     open={activeModal === 'exec'}     onClose={closeModal} dashboard={dashboard} />
      <TribunalModal open={activeModal === 'tribunal'} onClose={closeModal} dashboard={dashboard} />
      <ChatModal     open={activeModal === 'chat'}     onClose={closeModal} dashboard={dashboard} />
    </>
  );
}

/* ────────────────────────────────────────────────────────────────── */
/*  Memo                                                              */
/* ────────────────────────────────────────────────────────────────── */
function MemoModal({
  open, onClose, dashboard,
}: { open: boolean; onClose: () => void; dashboard?: SiteDashboardResponse }) {
  const memo = dashboard?.tribunal?.memo;
  const exp = dashboard?.explainability;

  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent position="right" size="xl" className="flex flex-col">
        <SheetHeader>
          <div>
            <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
              Investment Memo
            </p>
            <SheetTitle>{dashboard?.site?.label ?? 'Decision dossier'}</SheetTitle>
          </div>
        </SheetHeader>
        <SheetBody className="space-y-5">
          {exp?.executiveSummary ? (
            <Card variant="flat" padding="lg">
              <CardKicker>Executive summary</CardKicker>
              <p className="mt-2 text-body-md leading-relaxed text-text-secondary">{exp.executiveSummary}</p>
            </Card>
          ) : null}

          {exp?.whyThisNetwork ? (
            <Card variant="flat" padding="lg">
              <CardKicker>Why this network</CardKicker>
              {exp.whyThisNetwork.headline ? (
                <CardTitle className="mt-2">{exp.whyThisNetwork.headline}</CardTitle>
              ) : null}
              {exp.whyThisNetwork.bullets && exp.whyThisNetwork.bullets.length > 0 ? (
                <ul className="mt-3 list-disc space-y-1 pl-5 text-body-md text-text-secondary">
                  {exp.whyThisNetwork.bullets.map((b, i) => <li key={i}>{b}</li>)}
                </ul>
              ) : null}
              {exp.whyThisNetwork.facilityCards && exp.whyThisNetwork.facilityCards.length > 0 ? (
                <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {exp.whyThisNetwork.facilityCards.map((fc, i) => (
                    <Card key={i} variant="flat" padding="md">
                      <CardKicker>{fc.phase}</CardKicker>
                      <CardTitle className="mt-1">{fc.facilityName}</CardTitle>
                      <CardDescription className="mt-2">{fc.captures}</CardDescription>
                      <p className="mt-2 text-caption-sm text-text-muted">{fc.whyItMatters}</p>
                      <p className="mt-1 text-caption-sm text-brand-green-700">{fc.businessImpact}</p>
                    </Card>
                  ))}
                </div>
              ) : null}
            </Card>
          ) : null}

          {memo ? (
            <Card variant="flat" padding="lg">
              <CardKicker>Memo</CardKicker>
              <article className="prose prose-stone prose-sm mt-3 max-w-none text-body-md leading-relaxed text-text-primary
                [&_h1]:font-display [&_h1]:text-display-xs [&_h1]:font-semibold [&_h1]:tracking-tight [&_h1]:text-text-primary
                [&_h2]:mt-5 [&_h2]:text-title-md [&_h2]:font-semibold [&_h2]:text-text-primary
                [&_h3]:mt-4 [&_h3]:text-title-sm [&_h3]:font-semibold [&_h3]:text-text-primary
                [&_p]:my-2 [&_p]:text-text-secondary
                [&_ul]:my-2 [&_ul]:list-disc [&_ul]:pl-5 [&_li]:text-text-secondary
                [&_strong]:text-text-primary
                [&_a]:text-brand-green-700 [&_a]:underline-offset-2 [&_a]:hover:underline
                [&_code]:rounded-sm [&_code]:bg-stone-100 [&_code]:px-1 [&_code]:font-mono [&_code]:text-caption-sm">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{memo}</ReactMarkdown>
              </article>
            </Card>
          ) : (
            <EmptyState
              icon={<Sparkles size={32} strokeWidth={1.25} />}
              title="No memo yet."
              description="The memo writes after the Tribunal signs the verdict."
            />
          )}

          {exp?.sensitivityNarratives && exp.sensitivityNarratives.length > 0 ? (
            <Card variant="flat" padding="lg">
              <CardKicker>Sensitivity</CardKicker>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-body-md text-text-secondary">
                {exp.sensitivityNarratives.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </Card>
          ) : null}

          {exp?.nextBestActions && exp.nextBestActions.length > 0 ? (
            <Card variant="flat" padding="lg">
              <CardKicker>Next best actions</CardKicker>
              <ol className="mt-2 list-decimal space-y-1 pl-5 text-body-md text-text-secondary">
                {exp.nextBestActions.map((a, i) => <li key={i}>{a}</li>)}
              </ol>
            </Card>
          ) : null}
        </SheetBody>
      </SheetContent>
    </Sheet>
  );
}

/* ────────────────────────────────────────────────────────────────── */
/*  Executive view                                                    */
/* ────────────────────────────────────────────────────────────────── */
function asNumber(v: unknown): number | null {
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

function fmtMoney(value: unknown, unit = '€'): string {
  const n = asNumber(value);
  if (n == null) return '—';
  const abs = Math.abs(n);
  if (abs >= 1_000_000_000) return `${unit}${(n / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `${unit}${(n / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${unit}${(n / 1_000).toFixed(0)}k`;
  return `${unit}${n.toFixed(0)}`;
}

function fmtPct(value: unknown, digits = 1): string {
  const n = asNumber(value);
  if (n == null) return '—';
  return `${(Math.abs(n) <= 1 ? n * 100 : n).toFixed(digits)}%`;
}

function KPI({
  icon, label, value, sub,
}: { icon: React.ReactNode; label: string; value: string; sub?: string }) {
  return (
    <Card variant="flat" padding="md">
      <div className="flex items-center justify-between">
        <CardKicker>{label}</CardKicker>
        <span className="text-text-muted">{icon}</span>
      </div>
      <p className="mt-2 font-display text-display-xs text-text-primary tabular-nums-strict">{value}</p>
      {sub ? <p className="mt-1 text-caption-sm text-text-muted">{sub}</p> : null}
    </Card>
  );
}

function ExecModal({
  open, onClose, dashboard,
}: { open: boolean; onClose: () => void; dashboard?: SiteDashboardResponse }) {
  const fp = (dashboard?.optimizer?.financialProjection ?? {}) as Record<string, unknown>;
  const pareto = (fp.sensitivity_pareto ?? {}) as Record<string, unknown>;
  const irrPareto = (pareto.roi_percent ?? {}) as Record<string, unknown>;
  const npvPareto = (pareto.post_tax_profit_eur ?? {}) as Record<string, unknown>;

  const summary = (dashboard?.businessCase?.summary ?? {}) as Record<string, unknown>;
  const npv = (summary.npv_eur_fmt as string | undefined) ?? fmtMoney(summary.npv_eur ?? fp.npv);
  const irr = (summary.irr_percent_fmt as string | undefined) ?? fmtPct(summary.irr_percent ?? fp.irr);
  const payback = (summary.payback_years_fmt as string | undefined)
    ?? (asNumber(summary.payback_years) != null ? `${asNumber(summary.payback_years)?.toFixed(1)}y` : '—');
  const revenue = fmtMoney(summary.revenue_eur ?? fp.revenue);
  const capex = fmtMoney(summary.capex_eur ?? fp.capex);
  const opexY = fmtMoney(summary.opex_eur_year ?? fp.opex_per_year);

  const npvSub =
    asNumber(npvPareto.P10_pessimistic) != null && asNumber(npvPareto.P90_optimistic) != null
      ? `P10 ${fmtMoney(npvPareto.P10_pessimistic)} · P90 ${fmtMoney(npvPareto.P90_optimistic)}`
      : undefined;
  const irrSub =
    asNumber(irrPareto.P10_pessimistic) != null && asNumber(irrPareto.P90_optimistic) != null
      ? `P10 ${fmtPct(irrPareto.P10_pessimistic)} · P90 ${fmtPct(irrPareto.P90_optimistic)}`
      : undefined;

  const sources = dashboard?.map?.sources ?? [];
  const facilities = dashboard?.map?.facilities ?? [];
  const providers = dashboard?.providers ?? [];

  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent position="right" size="xl" className="flex flex-col">
        <SheetHeader>
          <div>
            <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
              Executive view
            </p>
            <SheetTitle>Snapshot for the partnership</SheetTitle>
          </div>
        </SheetHeader>
        <SheetBody>
          <Tabs defaultValue="overview">
            <TabsList>
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="financials">Financials</TabsTrigger>
              <TabsTrigger value="technical">Technical</TabsTrigger>
            </TabsList>

            <TabsContent value="overview" className="mt-4 space-y-3">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <KPI icon={<TrendingUp size={14} />} label="NPV (P50)" value={npv} sub={npvSub} />
                <KPI icon={<Gauge size={14} />}      label="IRR (P50)" value={irr} sub={irrSub} />
                <KPI icon={<Factory size={14} />}    label="Payback"   value={payback} />
                <KPI icon={<Coins size={14} />}      label="Revenue"   value={revenue} sub="annualised" />
                <KPI icon={<Wallet size={14} />}     label="CAPEX"     value={capex} />
                <KPI icon={<Wallet size={14} />}     label="OPEX / yr" value={opexY} />
              </div>

              {providers.length > 0 ? (
                <Card variant="flat" padding="md">
                  <CardKicker>Provider readiness</CardKicker>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {providers.map((p) => (
                      <Chip
                        key={p.provider}
                        variant={
                          p.status === 'ok' || p.status === 'ready' ? 'proceed' :
                          p.status === 'degraded' || p.status === 'warning' ? 'conditional' :
                          p.status === 'failed' || p.status === 'error' ? 'halt' :
                          'neutral'
                        }
                        size="sm"
                      >
                        {p.provider} · {p.status}
                      </Chip>
                    ))}
                  </div>
                </Card>
              ) : null}
            </TabsContent>

            <TabsContent value="financials" className="mt-4 space-y-3">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <KPI icon={<TrendingUp size={14} />} label="NPV P10"
                     value={fmtMoney(npvPareto.P10_pessimistic)} sub="pessimistic" />
                <KPI icon={<TrendingUp size={14} />} label="NPV P50"
                     value={fmtMoney(npvPareto.P50_expected)} sub="expected" />
                <KPI icon={<TrendingUp size={14} />} label="NPV P90"
                     value={fmtMoney(npvPareto.P90_optimistic)} sub="optimistic" />
                <KPI icon={<Gauge size={14} />} label="IRR P10"
                     value={fmtPct(irrPareto.P10_pessimistic)} sub="pessimistic" />
                <KPI icon={<Gauge size={14} />} label="IRR P50"
                     value={fmtPct(irrPareto.P50_expected)} sub="expected" />
                <KPI icon={<Gauge size={14} />} label="IRR P90"
                     value={fmtPct(irrPareto.P90_optimistic)} sub="optimistic" />
              </div>
            </TabsContent>

            <TabsContent value="technical" className="mt-4 space-y-3">
              <Card variant="flat" padding="md">
                <CardKicker>Sources mapped ({sources.length})</CardKicker>
                <ul className="mt-2 divide-y divide-border-subtle">
                  {sources.slice(0, 12).map((s) => (
                    <li key={s.id} className="flex items-center justify-between gap-3 py-2 text-body-sm">
                      <span className="truncate">{s.name}</span>
                      <span className="font-mono tabular-nums-strict text-text-muted">
                        {(s.capacityTons / 1000).toFixed(1)}k t/mo
                      </span>
                    </li>
                  ))}
                  {sources.length > 12 ? (
                    <li className="py-2 text-caption-sm text-text-muted">+{sources.length - 12} more</li>
                  ) : null}
                </ul>
              </Card>
              <Card variant="flat" padding="md">
                <CardKicker>Facilities ({facilities.length})</CardKicker>
                <ul className="mt-2 divide-y divide-border-subtle">
                  {facilities.map((f) => (
                    <li key={f.nodeId} className="flex items-center justify-between gap-3 py-2 text-body-sm">
                      <span className="truncate">{f.name}</span>
                      <span className="text-caption-sm text-text-muted">{f.role}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            </TabsContent>
          </Tabs>
        </SheetBody>
      </SheetContent>
    </Sheet>
  );
}

/* ────────────────────────────────────────────────────────────────── */
/*  Tribunal                                                          */
/* ────────────────────────────────────────────────────────────────── */
function TribunalModal({
  open, onClose, dashboard,
}: { open: boolean; onClose: () => void; dashboard?: SiteDashboardResponse }) {
  const tribunal = dashboard?.tribunal;
  const recRaw = (tribunal?.recommendation ?? '').toString().toUpperCase();
  const verdict = (['PROCEED', 'HALT', 'CONDITIONAL'] as const).includes(recRaw as Verdict)
    ? (recRaw as Verdict)
    : null;
  const quorumState =
    verdict === 'PROCEED' ? 'proceed' :
    verdict === 'HALT' ? 'halt' :
    verdict === 'CONDITIONAL' ? 'conditional' :
    'idle';

  const policies = (tribunal?.policyDecisions ?? []) as Record<string, unknown>[];

  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent position="right" size="xl" className="flex flex-col">
        <SheetHeader>
          <div className="flex items-center gap-3">
            <TribunalQuorum state={quorumState} size={26} />
            <div>
              <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
                Tribunal Theater
              </p>
              <SheetTitle>Adversarial deliberation</SheetTitle>
            </div>
          </div>
        </SheetHeader>
        <SheetBody>
          {verdict ? (
            <div className="space-y-4">
              <Card
                variant="flat"
                padding="lg"
                className={
                  verdict === 'PROCEED' ? 'bg-signal-proceed-soft' :
                  verdict === 'HALT' ? 'bg-signal-halt-soft' :
                  'bg-signal-conditional-soft'
                }
              >
                <div className="flex items-center gap-3">
                  <VerdictRune verdict={verdict} size={32} />
                  <div>
                    <p className="font-display text-display-sm text-text-primary">{verdict}</p>
                    <p className="text-body-sm text-text-secondary">
                      Rounds completed: <span className="tabular-nums-strict">{tribunal?.roundsCompleted ?? 0}</span> · Consensus:{' '}
                      {tribunal?.consensusReached ? 'reached' : 'split'}
                    </p>
                  </div>
                </div>
              </Card>

              {policies.length > 0 ? (
                <div className="space-y-2">
                  <CardKicker>Policy decisions</CardKicker>
                  {policies.map((p, i) => (
                    <PolicyCard key={i} policy={p} />
                  ))}
                </div>
              ) : null}

              {tribunal?.memo ? (
                <Card variant="flat" padding="md">
                  <CardKicker>Memo preview</CardKicker>
                  <p className="mt-2 line-clamp-6 text-body-sm leading-relaxed text-text-secondary">
                    {tribunal.memo}
                  </p>
                </Card>
              ) : null}
            </div>
          ) : (
            <EmptyState
              icon={<TribunalQuorum size={32} state="idle" />}
              title="Tribunal hasn't deliberated."
              description="Verdict and dissents appear here once the run completes."
            />
          )}
        </SheetBody>
      </SheetContent>
    </Sheet>
  );
}

function PolicyCard({ policy }: { policy: Record<string, unknown> }) {
  const title =
    (policy.title as string | undefined) ??
    (policy.name as string | undefined) ??
    (policy.policy as string | undefined) ??
    'Policy';
  const status = (policy.status as string | undefined) ?? (policy.outcome as string | undefined);
  const detail =
    (policy.detail as string | undefined) ??
    (policy.rationale as string | undefined) ??
    (policy.summary as string | undefined);
  const variant: 'proceed' | 'halt' | 'conditional' | 'neutral' =
    status === 'pass' || status === 'ok' || status === 'approved' ? 'proceed' :
    status === 'fail' || status === 'block' || status === 'rejected' ? 'halt' :
    status === 'warning' || status === 'conditional' ? 'conditional' :
    'neutral';
  return (
    <Card variant="flat" padding="md">
      <div className="flex items-start justify-between gap-3">
        <p className="text-body-sm font-medium text-text-primary">{title}</p>
        {status ? <Chip variant={variant} size="sm">{status}</Chip> : null}
      </div>
      {detail ? <p className="mt-1 text-caption-sm text-text-secondary">{detail}</p> : null}
    </Card>
  );
}

/* ────────────────────────────────────────────────────────────────── */
/*  Chat (placeholder shell — Slice 10 full wiring is future work)    */
/* ────────────────────────────────────────────────────────────────── */
function ChatModal({
  open, onClose, dashboard,
}: { open: boolean; onClose: () => void; dashboard?: SiteDashboardResponse }) {
  return (
    <Sheet open={open} onOpenChange={(o) => !o && onClose()}>
      <SheetContent position="right" size="lg" className="flex flex-col">
        <SheetHeader>
          <div>
            <p className="font-humanist text-[10px] font-semibold uppercase tracking-[0.22em] text-brand-green-700">
              Ask the platform
            </p>
            <SheetTitle>Chat</SheetTitle>
          </div>
        </SheetHeader>
        <SheetBody className="flex flex-col gap-3">
          <Card variant="flat" padding="md" className="bg-signal-info-soft/40">
            <p className="text-caption-sm text-text-secondary">
              <MessageSquare size={12} strokeWidth={1.5} className="-mt-0.5 mr-1 inline" />
              Context: {dashboard?.runRef ?? 'no run loaded'}
            </p>
          </Card>
          <EmptyState
            icon={<MessageSquare size={32} strokeWidth={1.25} />}
            title="Chat is ready."
            description="Streaming chat, tool execution cards, and scenario deltas mount here next. Ask about the run, the verdict, or the memo."
            actions={
              <>
                <Chip variant="brand" size="sm">Why PROCEED?</Chip>
                <Chip variant="brand" size="sm">Summarize memo</Chip>
                <Chip variant="brand" size="sm">Risk flags?</Chip>
              </>
            }
          />
          <div className="mt-auto flex items-end gap-2 rounded-md border border-border-subtle bg-surface-sheet p-2">
            <textarea
              rows={2}
              placeholder="Ask about the run, the verdict, or the memo…"
              className="flex-1 resize-none bg-transparent text-body-sm text-text-primary placeholder:text-text-muted focus:outline-none"
            />
            <Button size="sm" variant="primary">Send</Button>
          </div>
        </SheetBody>
      </SheetContent>
    </Sheet>
  );
}
