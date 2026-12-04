'use client';

export type StatusVariant = 'ok' | 'running' | 'error' | 'pending' | 'warning' | 'idle';

interface StatusBadgeProps {
  variant: StatusVariant;
  label?: string;
  className?: string;
}

const CONFIG: Record<StatusVariant, { dot: string; text: string; bg: string }> = {
  ok:      { dot: 'bg-emerald-500',          text: 'text-emerald-700', bg: 'bg-emerald-50 border-emerald-200' },
  running: { dot: 'bg-amber-500 animate-pulse', text: 'text-amber-700', bg: 'bg-amber-50 border-amber-200' },
  error:   { dot: 'bg-rose-500',             text: 'text-rose-700',    bg: 'bg-rose-50 border-rose-200' },
  pending: { dot: 'bg-slate-400',            text: 'text-slate-600',   bg: 'bg-slate-50 border-slate-200' },
  warning: { dot: 'bg-amber-400',            text: 'text-amber-700',   bg: 'bg-amber-50 border-amber-200' },
  idle:    { dot: 'bg-slate-300',            text: 'text-slate-500',   bg: 'bg-slate-50 border-slate-200' },
};

export function StatusBadge({ variant, label, className = '' }: StatusBadgeProps) {
  const c = CONFIG[variant];
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border text-xs font-medium ${c.text} ${c.bg} ${className}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${c.dot}`} />
      {label}
    </span>
  );
}
