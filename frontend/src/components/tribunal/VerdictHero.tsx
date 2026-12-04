'use client';

import { CheckCircle2, XCircle, AlertCircle, RefreshCw } from 'lucide-react';
import type { InvestmentVerdict } from '@/types/dashboard';

interface Props {
  verdict: InvestmentVerdict | null;
  onRunTribunal?: () => void;
  tribunalRunning?: boolean;
}

const VERDICT_CONFIG = {
  PROCEED:     {
    gradient: 'from-emerald-900 via-emerald-800 to-emerald-700',
    glow: 'shadow-emerald-900/40',
    label: 'PROCEED',
    sub: 'Investment recommended',
    Icon: CheckCircle2,
    iconColor: 'text-emerald-300',
  },
  CONDITIONAL: {
    gradient: 'from-amber-900 via-amber-800 to-amber-700',
    glow: 'shadow-amber-900/40',
    label: 'CONDITIONAL',
    sub: 'Investment with conditions',
    Icon: AlertCircle,
    iconColor: 'text-amber-300',
  },
  HALT:        {
    gradient: 'from-red-900 via-red-800 to-red-700',
    glow: 'shadow-red-900/40',
    label: 'HALT',
    sub: 'Investment not recommended',
    Icon: XCircle,
    iconColor: 'text-red-300',
  },
};

export function VerdictHero({ verdict, onRunTribunal, tribunalRunning }: Props) {
  if (!verdict) {
    return (
      <div className="bg-slate-800 rounded-2xl p-8 flex flex-col items-center gap-5 text-center">
        <div className="w-16 h-16 rounded-2xl bg-slate-700 flex items-center justify-center">
          <AlertCircle className="w-8 h-8 text-slate-400" />
        </div>
        <div>
          <h2 className="text-xl font-black text-white mb-1">Investment Tribunal</h2>
          <p className="text-slate-400 text-sm max-w-sm">
            No verdict yet. Run the tribunal to start the adversarial CFO vs Risk debate and generate an investment recommendation.
          </p>
        </div>
        {onRunTribunal && (
          <button
            onClick={onRunTribunal}
            disabled={tribunalRunning}
            className="flex items-center gap-2 px-6 py-2.5 bg-indigo-600 text-white text-sm font-semibold rounded-xl
              hover:bg-indigo-500 disabled:opacity-50 transition-all active:scale-95"
          >
            {tribunalRunning ? (
              <><span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" /> Running…</>
            ) : (
              <>Run Tribunal</>
            )}
          </button>
        )}
      </div>
    );
  }

  const cfg = VERDICT_CONFIG[verdict.consensus as keyof typeof VERDICT_CONFIG] ?? VERDICT_CONFIG.CONDITIONAL;
  const { Icon } = cfg;

  return (
    <div className={`bg-gradient-to-br ${cfg.gradient} rounded-2xl p-8 shadow-2xl ${cfg.glow}`}>
      <div className="flex flex-col md:flex-row items-center md:items-start gap-6">
        {/* Verdict */}
        <div className="text-center md:text-left shrink-0">
          <p className="text-white/60 text-[10px] font-semibold uppercase tracking-widest mb-3">Investment Verdict</p>
          <div className="flex items-center gap-3 mb-2">
            <Icon className={`w-10 h-10 ${cfg.iconColor} shrink-0`} />
            <span className="text-5xl md:text-6xl font-black text-white tracking-tight">{cfg.label}</span>
          </div>
          <p className="text-white/70 text-sm">{cfg.sub}</p>
        </div>

        {/* Divider */}
        <div className="hidden md:block w-px bg-white/20 self-stretch" />

        {/* Meta grid */}
        <div className="flex-1 grid grid-cols-2 md:grid-cols-3 gap-3 w-full">
          <div className="bg-white/10 rounded-xl p-3 text-center">
            <p className="text-white/50 text-[10px] uppercase tracking-widest mb-1">Consensus</p>
            <p className="text-white font-bold text-sm">{verdict.consensusReached ? 'Reached' : 'Resolved'}</p>
          </div>
          <div className="bg-white/10 rounded-xl p-3 text-center">
            <p className="text-white/50 text-[10px] uppercase tracking-widest mb-1">Debate Rounds</p>
            <p className="text-white font-bold text-sm">{verdict.roundsCompleted}</p>
          </div>
          <div className="bg-white/10 rounded-xl p-3 text-center">
            <p className="text-white/50 text-[10px] uppercase tracking-widest mb-1">CFO Position</p>
            <p className="text-white font-bold text-sm">{verdict.cfoFinalPosition}</p>
          </div>
          <div className="bg-white/10 rounded-xl p-3 text-center md:col-span-2">
            <p className="text-white/50 text-[10px] uppercase tracking-widest mb-1">Risk Position</p>
            <p className="text-white font-bold text-sm">{verdict.riskFinalPosition}</p>
          </div>
          {onRunTribunal && (
            <div className="flex items-center justify-center">
              <button
                onClick={onRunTribunal}
                disabled={tribunalRunning}
                className="flex items-center gap-1.5 px-4 py-2 bg-white/20 hover:bg-white/30 text-white text-xs font-semibold rounded-xl
                  border border-white/20 disabled:opacity-50 transition-all active:scale-95"
              >
                {tribunalRunning
                  ? 'Running…'
                  : <><RefreshCw className="w-3.5 h-3.5" /> Re-run</>
                }
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
