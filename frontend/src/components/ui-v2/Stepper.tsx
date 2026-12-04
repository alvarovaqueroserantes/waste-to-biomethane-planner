'use client';

/**
 * INFINRG · Phase 5 Slice 3.3 — Stepper
 *
 * Replaces the legacy `WorkflowRail` (5 status states, 4 steps for the
 * Decision Room: Source / Verify / Debate / Sign).
 *
 * Visual:
 *   24px circle indicator on the left, vertical connecting line gradient
 *   for completed sections, stone-200 for upcoming.
 *
 *   idle      → stone-200 ring
 *   ready     → brand-green-300 ring
 *   running   → brand-gradient with pulse
 *   done      → brand-green-500 fill + check
 *   blocked   → stone-500 fill + lock
 *   error     → signal-halt fill + X
 */
import {
  type ReactNode,
  type KeyboardEvent,
  Fragment,
} from 'react';
import { Check, Lock, X as XIcon } from 'lucide-react';
import { cn } from '@/lib/utils';

export type StepStatus = 'idle' | 'ready' | 'running' | 'done' | 'blocked' | 'error';

export interface StepperStep {
  id: string;
  title: string;
  description?: ReactNode;
  status: StepStatus;
  /** Optional disabled-reason tooltip text when status is 'blocked' or 'idle'. */
  reason?: string;
}

export interface StepperProps {
  steps: StepperStep[];
  activeStepId?: string;
  onStepClick?: (step: StepperStep) => void;
  className?: string;
}

const indicatorClasses: Record<StepStatus, string> = {
  idle:    'bg-surface-sheet border-2 border-stone-300 text-text-muted',
  ready:   'bg-surface-sheet border-2 border-brand-green-300 text-brand-green-700',
  running:
    'bg-brand-gradient text-text-inverse border-2 border-transparent motion-safe:animate-pulse',
  done:    'bg-brand-green-500 text-text-inverse border-2 border-brand-green-500',
  blocked: 'bg-stone-500 text-text-inverse border-2 border-stone-500',
  error:   'bg-signal-halt text-text-inverse border-2 border-signal-halt',
};

function StepIndicator({ status, index }: { status: StepStatus; index: number }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'relative z-10 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-caption-sm font-semibold transition-colors duration-micro',
        indicatorClasses[status],
      )}
    >
      {status === 'done' && <Check size={14} strokeWidth={2} />}
      {status === 'blocked' && <Lock size={12} strokeWidth={2} />}
      {status === 'error' && <XIcon size={14} strokeWidth={2} />}
      {(status === 'idle' || status === 'ready' || status === 'running') && (
        <span>{index + 1}</span>
      )}
    </span>
  );
}

export function Stepper({
  steps,
  activeStepId,
  onStepClick,
  className,
}: StepperProps) {
  const handleKey = (e: KeyboardEvent<HTMLButtonElement>, step: StepperStep) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onStepClick?.(step);
    }
  };

  return (
    <ol
      className={cn('relative flex flex-col gap-0.5', className)}
      aria-label="Workflow steps"
    >
      {steps.map((step, i) => {
        const isActive = step.id === activeStepId;
        const isLast = i === steps.length - 1;
        const completed = step.status === 'done';

        // Connector color: gradient for completed-to-anywhere, stone for upcoming
        const connectorClass = completed
          ? 'bg-brand-gradient'
          : 'bg-stone-200';

        return (
          <Fragment key={step.id}>
            <li className="relative flex items-start gap-3">
              <div className="relative flex flex-col items-center">
                <StepIndicator status={step.status} index={i} />
                {!isLast ? (
                  <span
                    aria-hidden="true"
                    className={cn('mt-0.5 w-0.5 flex-1 min-h-[16px]', connectorClass)}
                    style={{ minHeight: '16px' }}
                  />
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => onStepClick?.(step)}
                onKeyDown={(e) => handleKey(e, step)}
                className={cn(
                  'flex-1 rounded-sm px-1 py-0.5 text-left transition-colors duration-micro',
                  'focus-visible:outline-none focus-visible:shadow-focus-green',
                  isActive && 'bg-brand-green-50',
                )}
                aria-current={isActive ? 'step' : undefined}
                aria-disabled={step.status === 'blocked' ? 'true' : undefined}
                title={step.reason}
              >
                <p className="text-body-sm font-medium text-text-primary">{step.title}</p>
                {step.description ? (
                  <div className="mt-0.5 text-caption-sm text-text-muted">{step.description}</div>
                ) : null}
              </button>
            </li>
            {!isLast ? <span className="h-1" aria-hidden="true" /> : null}
          </Fragment>
        );
      })}
    </ol>
  );
}
