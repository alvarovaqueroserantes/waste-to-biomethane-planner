/**
 * INFINRG · Phase 5 Slice 4.5 — VerdictRune
 *
 * Three purpose-built glyphs for the tribunal verdict pills. Drawn to
 * read at 12px (the smallest size the verdict pill ships at) yet remain
 * crisp at 48px in the Memo hero.
 *
 *   PROCEED      → upward chevron inside a circle (positive momentum)
 *   HALT         → octagon-slash (stop sign abstraction)
 *   CONDITIONAL  → triangle-pause (caution + hold)
 */
import type { SVGProps } from 'react';

export type Verdict = 'PROCEED' | 'HALT' | 'CONDITIONAL';

export interface VerdictRuneProps extends SVGProps<SVGSVGElement> {
  verdict: Verdict;
  size?: number;
  /** Override fill colour (defaults to `currentColor`). */
  tone?: string;
}

export function VerdictRune({
  verdict,
  size = 12,
  tone = 'currentColor',
  className,
  ...rest
}: VerdictRuneProps) {
  const ariaLabel =
    verdict === 'PROCEED' ? 'Proceed' :
    verdict === 'HALT' ? 'Halt' :
    'Conditional';
  return (
    <svg
      role="img"
      aria-label={ariaLabel}
      width={size}
      height={size}
      viewBox="0 0 16 16"
      className={className}
      {...rest}
    >
      {verdict === 'PROCEED' ? (
        <>
          <circle cx={8} cy={8} r={7} fill="none" stroke={tone} strokeWidth={1.5} />
          <path
            d="M5 9 L8 6 L11 9"
            fill="none"
            stroke={tone}
            strokeWidth={1.8}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </>
      ) : verdict === 'HALT' ? (
        <>
          <polygon
            points="5,1 11,1 15,5 15,11 11,15 5,15 1,11 1,5"
            fill="none"
            stroke={tone}
            strokeWidth={1.5}
            strokeLinejoin="round"
          />
          <line
            x1={4}
            y1={12}
            x2={12}
            y2={4}
            stroke={tone}
            strokeWidth={1.8}
            strokeLinecap="round"
          />
        </>
      ) : (
        <>
          <polygon
            points="8,1 15,14 1,14"
            fill="none"
            stroke={tone}
            strokeWidth={1.5}
            strokeLinejoin="round"
          />
          <rect x={6.5} y={7} width={1.5} height={4} rx={0.4} fill={tone} />
          <rect x={9}   y={7} width={1.5} height={4} rx={0.4} fill={tone} />
        </>
      )}
    </svg>
  );
}
