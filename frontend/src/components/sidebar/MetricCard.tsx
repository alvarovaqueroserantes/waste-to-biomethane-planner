interface MetricCardProps {
  label: string;
  value: string;
  unit?: string;
  highlight?: boolean;
  muted?: boolean;
  variant?: 'default' | 'large';
}

export function MetricCard({ label, value, unit, highlight, muted, variant = 'default' }: MetricCardProps) {
  return (
    <div className={`rounded-lg border px-3 py-2.5 ${
      highlight
        ? 'bg-indigo-50 border-indigo-100'
        : 'bg-slate-50 border-slate-100'
    }`}>
      <p className="text-xs text-slate-400 mb-0.5 truncate">{label}</p>
      <p className={`${variant === 'large' ? 'text-xl font-bold' : 'text-sm font-semibold'} leading-tight ${
        muted ? 'text-slate-300' :
        highlight ? 'text-indigo-700' : 'text-slate-800'
      }`}>
        {value}
      </p>
      {unit && (
        <p className="text-xs text-slate-400 mt-0.5">{unit}</p>
      )}
    </div>
  );
}
