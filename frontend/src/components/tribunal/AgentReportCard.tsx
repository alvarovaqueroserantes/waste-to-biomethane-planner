'use client';

import { useState } from 'react';
import { Database, Truck, FlaskConical, BookOpen, Bot, Brain, TrendingUp, ShieldAlert, ChevronDown, ChevronUp } from 'lucide-react';
import type { AgentVerdict } from '@/types/dashboard';

const AGENT_META: Record<string, { Icon: React.ElementType; label: string }> = {
  data_agent:            { Icon: Database,    label: 'Data & RAG Agent' },
  logistics_agent:       { Icon: Truck,       label: 'Logistics Agent' },
  chemistry_agent:       { Icon: FlaskConical, label: 'Chemistry Agent' },
  narrative_agent:       { Icon: BookOpen,    label: 'Narrative Agent' },
  debate_tribunal:       { Icon: Brain,       label: 'Debate Tribunal' },
  neuro_logistics_agent: { Icon: Brain,       label: 'Neuro-Logistics' },
  cfo_agent:             { Icon: TrendingUp,  label: 'CFO Agent' },
  risk_agent:            { Icon: ShieldAlert, label: 'Risk Agent' },
};

const STATUS_COLORS = {
  ok:       'bg-emerald-100 text-emerald-700 border-emerald-200',
  warning:  'bg-amber-100 text-amber-700 border-amber-200',
  critical: 'bg-red-100 text-red-700 border-red-200',
  skipped:  'bg-slate-100 text-slate-500 border-slate-200',
};

interface RawReport {
  agent_name?: string;
  status?: string;
  summary?: string;
  findings?: string[];
  recommendations?: string[];
  tool_calls_made?: number;
}

interface Props {
  agentKey: string;
  report: RawReport | AgentVerdict;
}

export function AgentReportCard({ agentKey, report }: Props) {
  const [open, setOpen] = useState(false);
  const meta   = AGENT_META[agentKey] ?? { Icon: Bot, label: agentKey };
  const { Icon } = meta;
  const raw    = report as RawReport;
  const status = raw.status ?? 'ok';
  const colorCls = STATUS_COLORS[status as keyof typeof STATUS_COLORS] ?? STATUS_COLORS.ok;
  const findings       = raw.findings       ?? [];
  const recommendations = raw.recommendations ?? [];
  const hasDetails     = findings.length > 0 || recommendations.length > 0;

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <button
        onClick={() => hasDetails && setOpen(v => !v)}
        className={`w-full px-4 py-3 flex items-center gap-3 text-left transition-colors ${hasDetails ? 'hover:bg-slate-50' : ''}`}
      >
        <div className="w-8 h-8 rounded-lg bg-slate-100 flex items-center justify-center shrink-0">
          <Icon className="w-4 h-4 text-slate-600" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-semibold text-slate-800">{meta.label}</span>
            <span className={`text-[9px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded border ${colorCls}`}>
              {status}
            </span>
            {raw.tool_calls_made != null && (
              <span className="text-[9px] text-slate-400">{raw.tool_calls_made} tool calls</span>
            )}
          </div>
          <p className="text-[10px] text-slate-500 mt-0.5 truncate">{raw.summary ?? 'No summary available'}</p>
        </div>
        {hasDetails && (
          open
            ? <ChevronUp className="w-3.5 h-3.5 text-slate-300 shrink-0" />
            : <ChevronDown className="w-3.5 h-3.5 text-slate-300 shrink-0" />
        )}
      </button>

      {open && hasDetails && (
        <div className="border-t border-slate-100 px-4 py-3 bg-slate-50 space-y-3">
          {findings.length > 0 && (
            <div>
              <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-widest mb-1.5">Findings</p>
              <ul className="space-y-1">
                {findings.map((f, i) => (
                  <li key={i} className="text-xs text-slate-600 flex gap-1.5">
                    <span className="text-slate-300 shrink-0 mt-0.5">•</span>
                    <span>{f}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {recommendations.length > 0 && (
            <div>
              <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-widest mb-1.5">Recommendations</p>
              <ul className="space-y-1">
                {recommendations.map((r, i) => (
                  <li key={i} className="text-xs text-indigo-700 flex gap-1.5">
                    <span className="text-indigo-300 shrink-0 mt-0.5">→</span>
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
