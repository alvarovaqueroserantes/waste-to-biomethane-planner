'use client';

import { Bot, Terminal, Cpu, Activity, ShieldCheck, type LucideIcon } from 'lucide-react';
import { cn } from '@/lib/utils';
import { AgentVerdictBadge } from './AgentVerdictBadge';

interface JobEvent {
  eventId?: string;
  eventType?: string;
  message?: string;
  createdAt?: string;
}

interface CognitiveBoardProps {
  events: JobEvent[];
  activeAgent?: string; // e.g. "SiteScout", "CFO", "Risk"
  verdicts: {
    cfo?: string | null;
    risk?: string | null;
    final?: string | null;
  };
  className?: string;
}

export function CognitiveBoard({ events, activeAgent, verdicts, className }: CognitiveBoardProps) {
  return (
    <div className={cn("flex flex-col h-full rounded-[32px] border border-slate-200 bg-white overflow-hidden shadow-sm", className)}>
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/50 p-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-white">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-black uppercase tracking-widest text-slate-900">Cognitive Trace</h2>
            <p className="text-[10px] font-bold text-slate-400 capitalize">{activeAgent || 'Idle'} Agent Active</p>
          </div>
        </div>
        <div className="flex -space-x-2">
          <AgentNode icon={Bot} active={activeAgent === 'SiteScout'} />
          <AgentNode icon={Cpu} active={activeAgent === 'CFO'} />
          <AgentNode icon={ShieldCheck} active={activeAgent === 'Risk'} />
        </div>
      </div>

      {/* Real-time Log */}
      <div className="flex-1 overflow-auto p-6 font-mono text-[11px] leading-relaxed text-slate-600">
        <div className="space-y-4">
          {events.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-20 text-slate-300">
              <Terminal className="h-8 w-8 mb-4 opacity-20" />
              <p>Waiting for agentic sequence...</p>
            </div>
          ) : (
            events.map((event, i) => (
              <div key={event.eventId || i} className="flex gap-3 animate-in fade-in slide-in-from-left-2 duration-300">
                <span className="text-slate-300 shrink-0 select-none">[{i.toString().padStart(2, '0')}]</span>
                <p>
                  <span className={cn(
                    "font-bold uppercase mr-2",
                    event.eventType?.includes('error') ? "text-rose-500" : "text-slate-900"
                  )}>
                    {event.eventType || 'TRACE'}:
                  </span>
                  {event.message}
                </p>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Verdict Summary Footer */}
      <div className="border-t border-slate-100 bg-slate-50/50 p-6">
         <div className="grid grid-cols-2 gap-4">
            <VerdictMini label="CFO" verdict={verdicts.cfo} />
            <VerdictMini label="Risk" verdict={verdicts.risk} />
         </div>
      </div>
    </div>
  );
}

function AgentNode({ icon: Icon, active }: { icon: LucideIcon, active: boolean }) {
  return (
    <div className={cn(
      "flex h-8 w-8 items-center justify-center rounded-full border-2 transition-all duration-300",
      active ? "bg-slate-900 border-slate-900 text-white scale-110 z-10" : "bg-white border-slate-100 text-slate-300"
    )}>
      <Icon className="h-4 w-4" />
    </div>
  );
}

function VerdictMini({ label, verdict }: { label: string, verdict?: string | null }) {
  return (
    <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-3 py-2">
      <span className="text-[10px] font-black uppercase tracking-widest text-slate-400">{label}</span>
      <AgentVerdictBadge verdict={verdict} className="px-1.5 py-0" />
    </div>
  );
}
