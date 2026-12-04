/**
 * INFINRG · Phase 5 Slice 4.5 — InfinrgMonogram
 *
 * Single-glyph mark for the favicon, FAB, slot A icon. The "N" with an
 * energy bar — abstractly references the wordmark's NRG portion. Two-tone
 * green gradient. Drawn to read at 16px and scale up cleanly.
 *
 * Geometry: a square N built from a vertical-left bar, a diagonal stroke
 * crossing into a vertical-right bar; an underbar (the "energy" line)
 * runs horizontally across the bottom in brand-green-700.
 */
import type { SVGProps } from 'react';

export function InfinrgMonogram({
  size = 24,
  className,
  title = 'INFINRG',
  ...rest
}: SVGProps<SVGSVGElement> & { size?: number; title?: string }) {
  return (
    <svg
      role="img"
      aria-label={title}
      width={size}
      height={size}
      viewBox="0 0 32 32"
      className={className}
      {...rest}
    >
      <defs>
        <linearGradient id="infinrg-mono-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%"  stopColor="var(--wtb-brand-green-500, #76BC21)" />
          <stop offset="100%" stopColor="var(--wtb-brand-green-700, #4A7C2A)" />
        </linearGradient>
      </defs>
      {/* Left bar */}
      <rect x={4}  y={6}  width={4} height={16} rx={1} fill="url(#infinrg-mono-grad)" />
      {/* Right bar */}
      <rect x={24} y={6}  width={4} height={16} rx={1} fill="url(#infinrg-mono-grad)" />
      {/* Diagonal stroke (the "N" crossbar) */}
      <polygon
        points="8,6 12,6 24,22 20,22"
        fill="url(#infinrg-mono-grad)"
      />
      {/* Energy bar at base */}
      <rect
        x={4}  y={26}
        width={24}  height={2}
        rx={1}
        fill="var(--wtb-brand-green-700, #4A7C2A)"
      />
    </svg>
  );
}
