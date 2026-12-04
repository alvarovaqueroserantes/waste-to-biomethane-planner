/**
 * INFINRG · Phase 5 Slice 12 — /portfolio redirect
 *
 * Portfolio is a mode of the Decision Room, not a peer screen. This
 * route 301-redirects to `/site?mode=portfolio` for URL stability.
 */
import { redirect, permanentRedirect } from 'next/navigation';

export default function PortfolioRedirect() {
  permanentRedirect('/site?mode=portfolio');
  // Unreachable — satisfies the renderer
  redirect('/site?mode=portfolio');
}
