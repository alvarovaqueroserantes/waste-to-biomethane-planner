/**
 * INFINRG · Phase 5 Slice 4.5 — TribunalQuorum
 *
 * Three-dot circular arrangement representing the tribunal assembly.
 * Used as the cognitive-board entry affordance and inside the Tribunal
 * Theater modal header. Three dots == quorum reached; cascading colors
 * reflect the verdict (proceed/halt/conditional or neutral).
 */
import type { SVGProps } from 'react';

export type TribunalState = 'idle' | 'deliberating' | 'proceed' | 'halt' | 'conditional';

const stateTones: Record<TribunalState, [string, string, string]> = {
  idle:           ['var(--wtb-stone-300, #D6D3D1)',  'var(--wtb-stone-300, #D6D3D1)',  'var(--wtb-stone-300, #D6D3D1)'],
  deliberating:   ['var(--wtb-brand-green-300, #B8DD7E)', 'var(--wtb-brand-green-500, #76BC21)', 'var(--wtb-brand-green-700, #4A7C2A)'],
  proceed:        ['var(--wtb-brand-green-500, #76BC21)', 'var(--wtb-brand-green-500, #76BC21)', 'var(--wtb-brand-green-500, #76BC21)'],
  halt:           ['var(--wtb-signal-halt, #E11D48)',  'var(--wtb-signal-halt, #E11D48)',  'var(--wtb-signal-halt, #E11D48)'],
  conditional:    ['var(--wtb-signal-conditional, #F59E0B)', 'var(--wtb-signal-conditional, #F59E0B)', 'var(--wtb-signal-conditional, #F59E0B)'],
};

export interface TribunalQuorumProps extends SVGProps<SVGSVGElement> {
  size?: number;
  state?: TribunalState;
  title?: string;
}

export function TribunalQuorum({
  size = 20,
  state = 'idle',
  title = 'Tribunal',
  className,
  ...rest
}: TribunalQuorumProps) {
  const [a, b, c] = stateTones[state];
  const animate = state === 'deliberating';
  return (
    <svg
      role="img"
      aria-label={title}
      width={size}
      height={size}
      viewBox="0 0 20 20"
      className={className}
      {...rest}
    >
      <circle cx={10} cy={4}  r={2.4} fill={a}>
        {animate ? <animate attributeName="opacity" values="0.5;1;0.5" dur="1.2s" repeatCount="indefinite" /> : null}
      </circle>
      <circle cx={4}  cy={14} r={2.4} fill={b}>
        {animate ? <animate attributeName="opacity" values="0.5;1;0.5" dur="1.2s" begin="0.4s" repeatCount="indefinite" /> : null}
      </circle>
      <circle cx={16} cy={14} r={2.4} fill={c}>
        {animate ? <animate attributeName="opacity" values="0.5;1;0.5" dur="1.2s" begin="0.8s" repeatCount="indefinite" /> : null}
      </circle>
    </svg>
  );
}
