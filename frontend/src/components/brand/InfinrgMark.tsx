/**
 * INFINRG · Phase 5 Slice 4.5 — InfinrgMark (wordmark)
 *
 * Recreates the logo: "INFI" in brand ink + "NRG" in a brand-gradient.
 * Geometric, all-caps, condensed feel, mid-stroke. Sub-tagline
 * "INFINITE ENERGY" is rendered as a separate component slot when needed.
 *
 * Sized by `size` (height in px). Defaults to 24 (slot A chrome).
 */
import type { SVGProps } from 'react';

const VIEWBOX_W = 220;
const VIEWBOX_H = 48;

export function InfinrgMark({
  size = 24,
  showTagline = false,
  className,
  title = 'INFINRG',
  ...rest
}: SVGProps<SVGSVGElement> & { size?: number; showTagline?: boolean; title?: string }) {
  const totalH = showTagline ? VIEWBOX_H + 14 : VIEWBOX_H;
  const aspect = VIEWBOX_W / totalH;
  return (
    <svg
      role="img"
      aria-label={title}
      width={size * aspect}
      height={size}
      viewBox={`0 0 ${VIEWBOX_W} ${totalH}`}
      className={className}
      {...rest}
    >
      <defs>
        <linearGradient id="infinrg-mark-grad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%"  stopColor="var(--wtb-brand-green-500, #76BC21)" />
          <stop offset="100%" stopColor="var(--wtb-brand-green-700, #4A7C2A)" />
        </linearGradient>
      </defs>
      <g
        fontFamily="var(--font-display, 'Inter Tight'), Inter, system-ui, sans-serif"
        fontWeight={600}
        fontSize={42}
        letterSpacing="0.02em"
        textAnchor="start"
      >
        <text x={0} y={36} fill="var(--wtb-brand-ink, #0A0A0A)">INFI</text>
        <text x={94} y={36} fill="url(#infinrg-mark-grad)">NRG</text>
      </g>
      {showTagline ? (
        <text
          x={0}
          y={VIEWBOX_H + 10}
          fontFamily="var(--font-sans, Inter), system-ui, sans-serif"
          fontWeight={500}
          fontSize={9}
          letterSpacing="0.32em"
          fill="var(--wtb-stone-500, #78716C)"
        >
          INFINITE ENERGY
        </text>
      ) : null}
    </svg>
  );
}
