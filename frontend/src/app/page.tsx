'use client';

/**
 * INFINRG · Landing — editorial scroll narrative
 *
 * Same brand palette (INFINRG sage greens). Redesigned to the executive
 * one-pager aesthetic: humanist serif (Lora) for headings, humanist sans
 * (Plus CityK Sans) for body, generous whitespace, subtle elevation,
 * hand-crafted SVG flow diagrams (no Mermaid), fade-in on scroll, hover
 * lift on cards.
 *
 * Audience: smart, busy non-technical reader. Every label is plain
 * English; every section opens with a "what you're looking at" sentence.
 */
import Link from 'next/link';
import {
  ArrowRight,
  Map as MapIcon,
  Layers,
  Gavel,
  Activity,
} from 'lucide-react';
import { LandingTopBar } from '@/components/shell/LandingTopBar';
import { useRunCatalog } from '@/lib/runs/useRunCatalog';
import { Reveal } from '@/components/landing/Reveal';
import { FourPhaseFlow } from '@/components/landing/FourPhaseFlow';
import { PipelineDiagram } from '@/components/landing/PipelineDiagram';
import { TribunalDiagram } from '@/components/landing/TribunalDiagram';
import { InfinrgMark } from '@/components/brand/InfinrgMark';

/* ─────────────────────────────────────────────────────────────────
   Typography helpers — keep the page locally-styled so the rest of
   the app continues to use Inter / Inter Tight as before.
   ───────────────────────────────────────────────────────────────── */
const serif = "'var(--font-serif)', 'Lora', Georgia, serif";
const humanist = "'var(--font-humanist)', 'Plus CityK Sans', system-ui, sans-serif";

export default function LandingPage() {
  const { runs } = useRunCatalog();
  const verdicts = runs.filter((r) =>
    ['PROCEED', 'HALT', 'CONDITIONAL', 'COMPLETED'].includes((r.status ?? '').toUpperCase()),
  ).length;

  return (
    <div style={{ fontFamily: humanist }} className="bg-white text-stone-900">
      <LandingTopBar />

      {/* ───── Hero ───── */}
      <section
        className="relative overflow-hidden border-b border-stone-200"
        style={{
          background:
            'radial-gradient(1200px 480px at 80% -10%, #EAF5D8 0%, rgba(234,245,216,0) 60%), linear-gradient(180deg, #FFFFFF 0%, #FAFAF9 100%)',
        }}
      >
        <div className="mx-auto grid max-w-[1180px] grid-cols-1 gap-14 px-6 py-24 lg:grid-cols-[1fr_360px] lg:gap-20 lg:py-32">
          <Reveal>
            <p
              className="text-[11px] font-semibold uppercase tracking-[0.24em] text-brand-green-700"
              style={{ fontFamily: humanist }}
            >
              Spatial intelligence · for biomethane partnerships
            </p>
            <h1
              className="mt-6 text-balance text-stone-900"
              style={{
                fontFamily: serif,
                fontSize: 'clamp(2.75rem, 6vw, 4.75rem)',
                lineHeight: 1.06,
                letterSpacing: '-0.02em',
                fontWeight: 500,
              }}
            >
              Locate the next biomethane corridor — with reasoning you can defend.
            </h1>
            <p
              className="mt-7 max-w-[40rem] text-stone-700"
              style={{ fontFamily: humanist, fontSize: '1.125rem', lineHeight: 1.65 }}
            >
              INFINRG is the decision cockpit for industrial biomethane. It sources sites,
              verifies them against real evidence, debates them adversarially, and signs an
              investment memo your partnership can defend. One workspace. One auditable
              trail. Four steps from a Google Maps URL to a signed verdict.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Link
                href="/site"
                className="inline-flex items-center gap-2 rounded-full bg-brand-green-700 px-5 py-3 text-[15px] font-medium text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-green-600 hover:shadow-md"
                style={{ fontFamily: humanist }}
              >
                Open the Decision Room
                <ArrowRight size={16} strokeWidth={1.75} />
              </Link>
              <Link
                href="/runs"
                className="inline-flex items-center gap-2 rounded-full border border-stone-300 bg-white px-5 py-3 text-[15px] font-medium text-stone-800 transition-all duration-200 hover:-translate-y-0.5 hover:border-stone-400 hover:bg-stone-50"
                style={{ fontFamily: humanist }}
              >
                See past runs
              </Link>
            </div>
          </Reveal>

          <Reveal delay={140}>
            <div className="lg:pt-3">
              <div
                className="rounded-2xl border border-stone-200 bg-white p-7 transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[0_8px_28px_rgba(56,142,60,0.10)]"
                style={{ boxShadow: '0 2px 12px rgba(0,0,0,0.05)' }}
              >
                <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-stone-500">
                  Decisions signed
                </p>
                <p
                  className="mt-3 text-stone-900 tabular-nums-strict"
                  style={{ fontFamily: serif, fontSize: '3.5rem', lineHeight: 1, fontWeight: 500, letterSpacing: '-0.02em' }}
                >
                  {verdicts}
                </p>
                <p className="mt-2 text-[14px] text-stone-600">across {runs.length} run{runs.length === 1 ? '' : 's'} in this workspace</p>
                <div className="mt-6 h-px w-12 bg-brand-green-300" aria-hidden="true" />
                <p className="mt-4 text-[13.5px] leading-relaxed text-stone-600">
                  Every memo is downloadable. Every dissent is recorded. Every number is stress-tested.
                </p>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ───── What it does — capability cards ───── */}
      <section className="border-b border-stone-200 bg-white">
        <div className="mx-auto max-w-[1180px] px-6 py-24">
          <Reveal>
            <SectionKicker>What it does</SectionKicker>
            <SectionTitle>
              Four capabilities, one cockpit.
            </SectionTitle>
            <SectionLede>
              The platform combines spatial intelligence, adversarial review, and
              auditable economics into one operator surface — so the decision your
              committee signs is one your partners can defend.
            </SectionLede>
          </Reveal>

          <div className="mt-14 grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-4">
            {CAPABILITIES.map((c, i) => (
              <Reveal key={c.title} delay={i * 80}>
                <Capability {...c} />
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ───── The 4-phase workflow ───── */}
      <section className="border-b border-stone-200 bg-[#FAFAF9]">
        <div className="mx-auto max-w-[1180px] px-6 py-24">
          <Reveal>
            <SectionKicker>The workflow</SectionKicker>
            <SectionTitle>Source. Verify. Debate. Sign.</SectionTitle>
            <SectionLede>
              Every run walks the same four steps. The platform never advances on
              autopilot when judgement is required — you decide between phases; the
              software shows you why each option is on the table.
            </SectionLede>
          </Reveal>

          <Reveal delay={120}>
            <div className="mt-14">
              <FourPhaseFlow />
            </div>
          </Reveal>
        </div>
      </section>

      {/* ───── Inside the optimisation pipeline ───── */}
      <section className="border-b border-stone-200 bg-white">
        <div className="mx-auto grid max-w-[1180px] grid-cols-1 gap-16 px-6 py-24 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
          <Reveal>
            <SectionKicker>Inside the pipeline</SectionKicker>
            <SectionTitle>How candidates become a business case.</SectionTitle>
            <SectionLede>
              Once you approve the candidates the platform should consider, the
              optimisation pipeline runs in seven stages. Each one is observable in the
              cockpit. None of them are a black box.
            </SectionLede>
            <ul className="mt-8 space-y-3">
              {PIPELINE_BENEFITS.map((b) => (
                <li key={b} className="flex items-start gap-3">
                  <span
                    aria-hidden="true"
                    className="mt-2 inline-block h-1.5 w-1.5 rounded-full bg-brand-green-700"
                  />
                  <span className="text-[15px] leading-relaxed text-stone-700" style={{ fontFamily: humanist }}>
                    {b}
                  </span>
                </li>
              ))}
            </ul>
          </Reveal>
          <Reveal delay={120}>
            <div
              className="rounded-2xl border border-stone-200 bg-[#FAFAF9] p-6 lg:p-8"
              style={{ boxShadow: '0 2px 12px rgba(0,0,0,0.04)' }}
            >
              <PipelineDiagram />
            </div>
          </Reveal>
        </div>
      </section>

      {/* ───── AI Tribunal ───── */}
      <section className="border-b border-stone-200 bg-[#FAFAF9]">
        <div className="mx-auto grid max-w-[1180px] grid-cols-1 gap-16 px-6 py-24 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
          <Reveal>
            <div
              className="rounded-2xl border border-stone-200 bg-white p-6 lg:p-8"
              style={{ boxShadow: '0 2px 12px rgba(0,0,0,0.04)' }}
            >
              <TribunalDiagram />
            </div>
          </Reveal>
          <Reveal delay={120}>
            <SectionKicker>The verdict</SectionKicker>
            <SectionTitle>Adversarial review. On the record.</SectionTitle>
            <SectionLede>
              Four specialists argue the case from four perspectives — finance, risk,
              process chemistry, and supply-chain logistics. The AI Tribunal records
              every dissent and signs exactly one of three verdicts.
            </SectionLede>
            <div className="mt-7 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <VerdictCard tone="proceed" title="Proceed" body="The numbers and the structure both hold. Sign the memo." />
              <VerdictCard tone="warn"    title="Conditional" body="There is a path. The memo lists the conditions to clear it." />
              <VerdictCard tone="stop"    title="Halt"   body="The dissent is recorded. Move on without sunk effort." />
            </div>
          </Reveal>
        </div>
      </section>

      {/* ───── Key benefits ───── */}
      <section className="border-b border-stone-200 bg-white">
        <div className="mx-auto max-w-[1180px] px-6 py-24">
          <Reveal>
            <SectionKicker>Why it matters</SectionKicker>
            <SectionTitle>Faster decisions. Defensible reasoning.</SectionTitle>
          </Reveal>
          <div className="mt-14 grid grid-cols-1 gap-10 lg:grid-cols-3">
            {BENEFITS.map((b, i) => (
              <Reveal key={b.title} delay={i * 80}>
                <div className="space-y-3">
                  <div className="h-px w-12 bg-brand-green-300" aria-hidden="true" />
                  <h3
                    className="text-stone-900"
                    style={{ fontFamily: serif, fontSize: '1.55rem', lineHeight: 1.18, fontWeight: 500, letterSpacing: '-0.01em' }}
                  >
                    {b.title}
                  </h3>
                  <p className="text-[15.5px] leading-relaxed text-stone-700" style={{ fontFamily: humanist }}>
                    {b.body}
                  </p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ───── Close CTA ───── */}
      <section className="border-b border-stone-200 bg-white">
        <div className="mx-auto max-w-[1180px] px-6 py-20">
          <Reveal>
            <div
              className="overflow-hidden rounded-2xl border border-brand-green-300 bg-[#F5FAEC] p-10 lg:p-14"
              style={{ boxShadow: '0 2px 16px rgba(56,142,60,0.10)' }}
            >
              <div className="flex flex-col items-start justify-between gap-6 lg:flex-row lg:items-center">
                <div className="max-w-[42rem]">
                  <SectionKicker>Start a run</SectionKicker>
                  <h3
                    className="mt-3 text-stone-900"
                    style={{ fontFamily: serif, fontSize: 'clamp(1.75rem, 3vw, 2.5rem)', lineHeight: 1.15, fontWeight: 500, letterSpacing: '-0.015em' }}
                  >
                    Anchor a corridor. Walk the four steps. Sign the memo.
                  </h3>
                  <p
                    className="mt-3 text-[15.5px] leading-relaxed text-stone-700"
                    style={{ fontFamily: humanist }}
                  >
                    Drop a Google Maps URL or pick a scenario from the Decision Room.
                  </p>
                </div>
                <Link
                  href="/site"
                  className="inline-flex items-center gap-2 rounded-full bg-brand-green-700 px-6 py-3.5 text-[15px] font-medium text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-brand-green-600 hover:shadow-md"
                  style={{ fontFamily: humanist }}
                >
                  Open Decision Room
                  <ArrowRight size={16} strokeWidth={1.75} />
                </Link>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ───── Footer ───── */}
      <footer className="bg-white">
        <div className="mx-auto flex max-w-[1180px] flex-col items-start gap-4 px-6 py-12 sm:flex-row sm:items-center sm:justify-between">
          <InfinrgMark size={22} showTagline />
          <p className="text-[13px] text-stone-500" style={{ fontFamily: humanist }}>
            Biomethane Planner · the decision cockpit for biomethane partnerships.
          </p>
        </div>
      </footer>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────── */
/*  Section helpers                                                   */
/* ────────────────────────────────────────────────────────────────── */
function SectionKicker({ children }: { children: React.ReactNode }) {
  return (
    <p
      className="text-[11px] font-semibold uppercase tracking-[0.22em] text-brand-green-700"
      style={{ fontFamily: humanist }}
    >
      {children}
    </p>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <h2
      className="mt-4 text-balance text-stone-900"
      style={{
        fontFamily: serif,
        fontSize: 'clamp(1.85rem, 3.8vw, 2.75rem)',
        lineHeight: 1.12,
        letterSpacing: '-0.018em',
        fontWeight: 500,
        maxWidth: '38rem',
      }}
    >
      {children}
    </h2>
  );
}

function SectionLede({ children }: { children: React.ReactNode }) {
  return (
    <p
      className="mt-5 max-w-[42rem] text-stone-700"
      style={{ fontFamily: humanist, fontSize: '1.0625rem', lineHeight: 1.65 }}
    >
      {children}
    </p>
  );
}

/* ────────────────────────────────────────────────────────────────── */
/*  Capability card                                                   */
/* ────────────────────────────────────────────────────────────────── */
const CAPABILITIES: Array<{ Icon: typeof MapIcon; title: string; body: string }> = [
  {
    Icon: MapIcon,
    title: 'Spatial intelligence',
    body:
      'Sources, hubs, ports, and supply arcs overlaid on a vector map you can fly through. Every marker is clickable; every evidence link is preserved.',
  },
  {
    Icon: Layers,
    title: 'Pipeline traceability',
    body:
      'Every stage of the run is observable, replayable, and exportable. The platform shows you what it ran, why, and what the inputs were.',
  },
  {
    Icon: Gavel,
    title: 'Adversarial review',
    body:
      'CFO, Risk, Chemistry, and Logistics specialists argue the case. The AI Tribunal resolves and signs. The memo records the why.',
  },
  {
    Icon: Activity,
    title: 'Stress-tested numbers',
    body:
      'Monte-Carlo. P10 / P50 / P90 ranges on every headline number. The model never hides its uncertainty.',
  },
];

function Capability({ Icon, title, body }: { Icon: typeof MapIcon; title: string; body: string }) {
  return (
    <div
      className="group relative h-full rounded-2xl border border-stone-200 bg-white p-7 transition-all duration-300 hover:-translate-y-1 hover:border-brand-green-300 hover:shadow-[0_8px_24px_rgba(56,142,60,0.08)]"
      style={{ boxShadow: '0 2px 12px rgba(0,0,0,0.05)' }}
    >
      <div className="flex items-center justify-between">
        <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-[#F5FAEC] text-brand-green-700 transition-colors duration-200 group-hover:bg-[#EAF5D8]">
          <Icon size={18} strokeWidth={1.5} />
        </span>
        <span className="h-px w-8 bg-stone-200" aria-hidden="true" />
      </div>
      <h3
        className="mt-6 text-stone-900"
        style={{ fontFamily: serif, fontSize: '1.3125rem', lineHeight: 1.2, fontWeight: 500, letterSpacing: '-0.005em' }}
      >
        {title}
      </h3>
      <p
        className="mt-3 text-[14.5px] leading-relaxed text-stone-600"
        style={{ fontFamily: humanist }}
      >
        {body}
      </p>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────── */
/*  Pipeline benefits + Tribunal verdict + final copy                 */
/* ────────────────────────────────────────────────────────────────── */
const PIPELINE_BENEFITS = [
  'Every stage is named in plain English in the cockpit — no acronyms without context.',
  'The optimiser explains why each hub was picked and which feedstock it routes.',
  'P10 / P50 / P90 ranges accompany every NPV, IRR, and payback figure.',
  'The full trace is downloadable as a memo, a JSON, or a spreadsheet.',
];

const BENEFITS = [
  {
    title: 'Speed without losing rigour',
    body:
      'A single operator walks from anchor to memo in hours, not weeks. The audit trail is built as the work happens — there is nothing to write up after.',
  },
  {
    title: 'A decision a committee can sign',
    body:
      'Every dissent is recorded. Every number has a confidence range. Your partners receive the same memo you did, with full visibility into what was considered and what was rejected.',
  },
  {
    title: 'Calm by default. Powerful on demand.',
    body:
      'The Decision Room starts as a map and a workflow. Density appears only where it earns its place — modals for the memo, the executive view, and the tribunal. No clutter.',
  },
];

function VerdictCard({
  tone, title, body,
}: { tone: 'proceed' | 'warn' | 'stop'; title: string; body: string }) {
  const styles =
    tone === 'proceed'
      ? { fg: '#1B5E20', bg: '#EAF5D8', border: '#B8DD7E' } :
    tone === 'warn'
      ? { fg: '#7A4F00', bg: '#FEF3C7', border: '#F59E0B' } :
      { fg: '#9F1239', bg: '#FFE4E6', border: '#E11D48' };
  return (
    <div
      className="rounded-xl border p-4 transition-all duration-200 hover:-translate-y-0.5"
      style={{ borderColor: styles.border, backgroundColor: styles.bg, boxShadow: '0 1px 8px rgba(0,0,0,0.03)' }}
    >
      <p
        className="text-[11px] font-semibold uppercase tracking-[0.18em]"
        style={{ color: styles.fg, opacity: 0.75, fontFamily: humanist }}
      >
        Verdict
      </p>
      <p
        className="mt-2 text-stone-900"
        style={{ fontFamily: serif, fontSize: '1.25rem', lineHeight: 1.2, fontWeight: 500, color: styles.fg }}
      >
        {title}
      </p>
      <p
        className="mt-2 text-[13.5px] leading-relaxed"
        style={{ color: styles.fg, opacity: 0.85, fontFamily: humanist }}
      >
        {body}
      </p>
    </div>
  );
}
