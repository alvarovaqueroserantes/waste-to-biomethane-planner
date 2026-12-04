/**
 * INFINRG · Phase 5 Slice 6 — HowItWorks
 *
 * Four cards: Source → Verify → Debate → Sign. INFINRG voice.
 * Layout: grid-cols-4 at xl, grid-cols-1 at md.
 */
import { Crosshair, ShieldCheck, MessagesSquare, FileCheck2 } from 'lucide-react';
import { Card, CardKicker, CardTitle, CardDescription } from '@/components/ui-v2/Card';

const steps = [
  {
    n: '01',
    label: 'Source',
    icon: Crosshair,
    title: 'Source',
    body:
      'Maps URL or scenario in. Candidates out — sourced from satellite, road, demographic, regulatory layers.',
  },
  {
    n: '02',
    label: 'Verify',
    icon: ShieldCheck,
    title: 'Verify',
    body:
      'Each candidate fact-checked. Sentinel-2 imagery, OSM topology, field-operations checklist.',
  },
  {
    n: '03',
    label: 'Debate',
    icon: MessagesSquare,
    title: 'Debate',
    body:
      'Four specialists, then a tribunal. Adversarial. On the record.',
  },
  {
    n: '04',
    label: 'Sign',
    icon: FileCheck2,
    title: 'Sign',
    body:
      'Memo, allocation, dossier. Auditable trail. Ready for the partnership.',
  },
] as const;

export function HowItWorks() {
  return (
    <section aria-labelledby="how-it-works-heading">
      <h2 id="how-it-works-heading" className="text-caption-xs font-medium uppercase tracking-[0.16em] text-text-muted">
        How it works
      </h2>
      <ol className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
        {steps.map(({ n, icon: Icon, title, body }) => (
          <li key={n}>
            <Card variant="flat" padding="lg" className="h-full">
              <div className="flex items-center justify-between">
                <CardKicker>{n}</CardKicker>
                <Icon size={18} strokeWidth={1.5} className="text-brand-green-700" />
              </div>
              <CardTitle className="mt-3">{title}</CardTitle>
              <CardDescription className="mt-2">{body}</CardDescription>
            </Card>
          </li>
        ))}
      </ol>
    </section>
  );
}
