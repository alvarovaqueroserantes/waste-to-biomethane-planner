'use client';

interface Props {
  running: boolean;
  params?: Record<string, number>;
}

export function ToolExecutionCard({ running, params }: Props) {
  if (!running && !params) return null;

  return (
    <div className={`mx-auto max-w-2xl my-2 rounded-xl border px-4 py-3 flex items-center gap-3 transition-all ${
      running
        ? 'bg-amber-50 border-amber-200'
        : 'bg-slate-50 border-slate-200'
    }`}>
      {running ? (
        <>
          <span className="w-3.5 h-3.5 rounded-full bg-amber-400 animate-pulse shrink-0" />
          <div>
            <p className="text-xs font-semibold text-amber-700">Running: recalculate_financials</p>
            {params && (
              <p className="text-[10px] text-amber-600 mt-0.5">
                {Object.entries(params).map(([k, v]) => `${k}: ${v}`).join(' · ')}
              </p>
            )}
          </div>
        </>
      ) : (
        <>
          <span className="text-slate-400 text-base">✓</span>
          <div>
            <p className="text-xs font-semibold text-slate-600">recalculate_financials — complete</p>
            {params && (
              <p className="text-[10px] text-slate-400 mt-0.5">
                {Object.entries(params).map(([k, v]) => `${k}: ${v}`).join(' · ')}
              </p>
            )}
          </div>
        </>
      )}
    </div>
  );
}
