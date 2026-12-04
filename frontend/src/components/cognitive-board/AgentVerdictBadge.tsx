import { COLORS_CSS } from '@/lib/colorConstants';
import type { VerdictType, AgentStatus } from '@/types/dashboard';

interface AgentVerdictBadgeProps {
  label: string;
  recommendation: VerdictType;
  status: AgentStatus;
  fullWidth?: boolean;
}

const STATUS_DOT: Record<AgentStatus, string> = {
  ok:       'bg-emerald-400',
  warning:  'bg-amber-400',
  critical: 'bg-red-400',
};

export function AgentVerdictBadge({ label, recommendation, status, fullWidth }: AgentVerdictBadgeProps) {
  const verdictColor = COLORS_CSS[recommendation] ?? 'text-slate-700 bg-slate-50 border-slate-200';

  return (
    <div className={`flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-slate-100 ${fullWidth ? 'col-span-2' : ''}`}>
      <div className="flex items-center gap-1.5 min-w-0">
        <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${STATUS_DOT[status]}`} />
        <span className="text-xs text-slate-600 truncate">{label}</span>
      </div>
      <span className={`text-xs font-bold px-2 py-0.5 rounded border shrink-0 ${verdictColor}`}>
        {recommendation}
      </span>
    </div>
  );
}
