'use client';

/**
 * INFINRG · Phase 5 Slice 7 + 8.* — /site (Decision Room)
 *
 * SiteShell is rendered client-only via next/dynamic({ ssr: false }) to
 * avoid hydration mismatches caused by:
 *   - useSearchParams() (CSR bailout in App Router)
 *   - Zustand store reads of UI state
 *   - MapLibre/deck.gl modules that touch `window` on import
 */
import dynamic from 'next/dynamic';

const SiteShell = dynamic(
  () => import('@/components/site-v2/SiteShell').then((m) => m.SiteShell),
  {
    ssr: false,
    loading: () => (
      <div className="grid h-screen place-items-center bg-surface-canvas">
        <span className="block h-3 w-12 rounded-full bg-brand-gradient animate-pulse" />
      </div>
    ),
  },
);

export default function SitePage() {
  return <SiteShell />;
}
