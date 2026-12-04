'use client';

import { cn } from '@/lib/utils';

interface AgentVerdictBadgeProps {
  verdict: string | null | undefined;
  className?: string;
}

export function AgentVerdictBadge({ verdict, className }: AgentVerdictBadgeProps) {
  const normalized = String(verdict || 'PENDING').toUpperCase();
  
  const styles = {
    PROCEED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    HALT: 'bg-rose-50 text-rose-700 border-rose-200',
    CONDITIONAL: 'bg-amber-50 text-amber-700 border-amber-200',
    PENDING: 'bg-slate-50 text-slate-500 border-slate-200',
  }[normalized] || 'bg-slate-50 text-slate-500 border-slate-200';

  return (
    <span className={cn(
      'inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-black uppercase tracking-widest transition-colors',
      styles,
      className
    )}>
      {normalized}
    </span>
  );
}
