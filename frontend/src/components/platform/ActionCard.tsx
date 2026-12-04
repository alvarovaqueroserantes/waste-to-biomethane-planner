'use client';

import { StatusBadge, StatusVariant } from './StatusBadge';

interface ActionCardProps {
  title: string;
  badge: string;
  description: string;
  statusVariant: StatusVariant;
  statusText: string;
  buttonLabel: React.ReactNode;
  onAction: () => void;
  disabled?: boolean;
  loading?: boolean;
  children?: React.ReactNode;
}

export function ActionCard({
  title,
  badge,
  description,
  statusVariant,
  statusText,
  buttonLabel,
  onAction,
  disabled = false,
  loading = false,
  children,
}: ActionCardProps) {
  const isDisabled = disabled || loading;

  return (
    <div className="flex flex-col bg-white border border-slate-200 rounded-2xl shadow-sm p-5 gap-4 hover:shadow-md transition-shadow">
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
          <span className="text-[10px] font-medium text-indigo-600 bg-indigo-50 border border-indigo-100 rounded-full px-2 py-0.5 mt-1 inline-block">
            {badge}
          </span>
        </div>
        <StatusBadge variant={statusVariant} label={statusText} />
      </div>

      {/* Description */}
      <p className="text-xs text-slate-500 leading-relaxed">{description}</p>

      {/* Extra content slot */}
      {children && <div className="text-xs text-slate-600">{children}</div>}

      {/* Action button */}
      <button
        onClick={onAction}
        disabled={isDisabled}
        className={`w-full py-2 px-4 rounded-xl text-sm font-semibold transition-all flex items-center justify-center gap-2
          ${isDisabled
            ? 'bg-slate-100 text-slate-400 cursor-not-allowed'
            : 'bg-indigo-600 text-white hover:bg-indigo-700 active:scale-[0.98]'
          }`}
      >
        {loading ? (
          <><span className="w-3.5 h-3.5 border-2 border-white/30 border-t-white rounded-full animate-spin" /> Running…</>
        ) : buttonLabel}
      </button>
    </div>
  );
}
