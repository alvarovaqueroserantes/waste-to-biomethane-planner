'use client';

import { useState } from 'react';
import { ChevronDown, ChevronUp, ClipboardCopy, Loader2, MapPin, Send, Wrench } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { FieldOperationsTask } from '@/types/dashboard';

type TaskStatus = 'pending' | 'in_progress' | 'verified' | 'rejected';

const STATUS_CONFIG: Record<TaskStatus, { label: string; dot: string; row: string }> = {
  pending:     { label: 'Pending',     dot: 'bg-slate-400',   row: '' },
  in_progress: { label: 'In Progress', dot: 'bg-amber-400',   row: 'bg-amber-50/40 dark:bg-amber-900/10' },
  verified:    { label: 'Verified ✓',  dot: 'bg-emerald-500', row: 'bg-emerald-50/40 dark:bg-emerald-900/10' },
  rejected:    { label: 'Rejected ✗',  dot: 'bg-rose-500',    row: 'bg-rose-50/40 dark:bg-rose-900/10' },
};

type FeedbackState = 'idle' | 'submitting' | 'submitted' | 'error';

interface TaskFeedback {
  tonnage: string;
  notes: string;
  feedbackState: FeedbackState;
  rewardSignal?: number;
}

interface Props {
  tasks: FieldOperationsTask[];
  runRef?: string;
}

function mapsUrl(coordinates: string): string | null {
  const match = coordinates.match(/([-+]?\d+\.?\d*)[NS]?,?\s*([-+]?\d+\.?\d*)[EW]?/i);
  if (!match) return null;
  return `https://maps.google.com/?q=${match[1]},${match[2]}`;
}

export function FieldOperationsChecklist({ tasks, runRef }: Props) {
  const [open, setOpen] = useState(true);
  const [statuses, setStatuses] = useState<TaskStatus[]>(() => tasks.map(() => 'pending'));
  const [feedbacks, setFeedbacks] = useState<TaskFeedback[]>(() =>
    tasks.map(() => ({ tonnage: '', notes: '', feedbackState: 'idle' }))
  );

  if (!tasks.length) return null;

  const allVerified = statuses.every(s => s === 'verified');
  const anyRejected = statuses.some(s => s === 'rejected');

  function setStatus(idx: number, status: TaskStatus) {
    setStatuses(prev => prev.map((s, i) => (i === idx ? status : s)));
  }

  function updateFeedback(idx: number, patch: Partial<TaskFeedback>) {
    setFeedbacks(prev => prev.map((f, i) => (i === idx ? { ...f, ...patch } : f)));
  }

  async function submitFeedback(idx: number) {
    const status = statuses[idx];
    if (status === 'pending' || status === 'in_progress') return;

    const fb = feedbacks[idx];
    updateFeedback(idx, { feedbackState: 'submitting' });

    try {
      const body = {
        run_ref: runRef ?? 'unknown',
        task_index: idx,
        target: tasks[idx].target,
        coordinates: tasks[idx].coordinates,
        verified: status === 'verified',
        actual_tonnage_tpd: fb.tonnage ? parseFloat(fb.tonnage) : null,
        notes: fb.notes,
        submitted_by: 'analyst',
      };
      const res = await fetch('/api/v1/field-feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      updateFeedback(idx, { feedbackState: 'submitted', rewardSignal: data.reward_signal });
    } catch {
      updateFeedback(idx, { feedbackState: 'error' });
    }
  }

  function copyToClipboard() {
    const payload = tasks.map((t, i) => ({ ...t, status: statuses[i] }));
    navigator.clipboard.writeText(JSON.stringify(payload, null, 2)).catch(() => null);
  }

  return (
    <div className={cn(
      'overflow-hidden rounded-2xl border',
      allVerified
        ? 'border-emerald-300 dark:border-emerald-700'
        : anyRejected
          ? 'border-amber-300 dark:border-amber-700'
          : 'border-orange-200 dark:border-orange-800/40',
    )}>
      {/* Header */}
      <button
        onClick={() => setOpen(o => !o)}
        className={cn(
          'flex w-full items-center justify-between px-4 py-3 text-left transition-colors',
          allVerified
            ? 'bg-emerald-50 dark:bg-emerald-900/20'
            : anyRejected
              ? 'bg-amber-50 dark:bg-amber-900/20'
              : 'bg-orange-50 dark:bg-orange-900/15',
        )}
      >
        <div className="flex items-center gap-2">
          <Wrench className={cn(
            'h-4 w-4',
            allVerified ? 'text-emerald-600 dark:text-emerald-400'
              : anyRejected ? 'text-amber-600 dark:text-amber-400'
              : 'text-orange-600 dark:text-orange-400',
          )} />
          <span className="text-[10px] font-black uppercase tracking-widest text-slate-600 dark:text-slate-300">
            🛠️ Required Field Operations
          </span>
          <span className={cn(
            'rounded-full px-2 py-0.5 text-[9px] font-bold',
            allVerified ? 'bg-emerald-100 dark:bg-emerald-900/40 text-emerald-700 dark:text-emerald-300'
              : 'bg-orange-100 dark:bg-orange-900/40 text-orange-700 dark:text-orange-300',
          )}>
            {tasks.length} task{tasks.length !== 1 ? 's' : ''}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={e => { e.stopPropagation(); copyToClipboard(); }}
            title="Copy tasks as JSON"
            className="rounded-lg p-1 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 transition-colors"
          >
            <ClipboardCopy className="h-3.5 w-3.5" />
          </button>
          {open ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
        </div>
      </button>

      {anyRejected && !allVerified && (
        <div className="border-b border-amber-200 dark:border-amber-800/40 bg-amber-50 dark:bg-amber-900/15 px-4 py-2">
          <p className="text-[11px] font-semibold text-amber-700 dark:text-amber-400">
            ⚠️ Rejected tasks require re-analysis before capital commitment.
          </p>
        </div>
      )}

      {/* Table */}
      {open && (
        <div className="bg-white dark:bg-slate-900">
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="border-b border-slate-100 dark:border-slate-800">
                  <th className="px-3 py-2 text-left font-black uppercase tracking-widest text-slate-400 dark:text-slate-500 w-8">#</th>
                  <th className="px-3 py-2 text-left font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Target</th>
                  <th className="px-3 py-2 text-left font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Coordinates</th>
                  <th className="px-3 py-2 text-left font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Required Action</th>
                  <th className="px-3 py-2 text-left font-black uppercase tracking-widest text-slate-400 dark:text-slate-500 w-32">Status</th>
                  <th className="px-3 py-2 text-left font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Field Feedback</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50 dark:divide-slate-800/60">
                {tasks.map((task, idx) => {
                  const status = statuses[idx];
                  const cfg = STATUS_CONFIG[status];
                  const mapUrl = mapsUrl(task.coordinates);
                  const fb = feedbacks[idx];
                  const canSubmit = status === 'verified' || status === 'rejected';
                  return (
                    <tr key={idx} className={cn('transition-colors', cfg.row)}>
                      <td className="px-3 py-3 font-mono font-bold text-slate-500 dark:text-slate-400">{idx + 1}</td>
                      <td className="px-3 py-3 font-semibold text-slate-700 dark:text-slate-300 max-w-[140px]">
                        <span className="line-clamp-2">{task.target}</span>
                      </td>
                      <td className="px-3 py-3 text-slate-500 dark:text-slate-400 whitespace-nowrap">
                        {mapUrl ? (
                          <a
                            href={mapUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 hover:underline"
                          >
                            <MapPin className="h-3 w-3 flex-shrink-0" />
                            {task.coordinates}
                          </a>
                        ) : (
                          <span className="italic text-slate-400">{task.coordinates}</span>
                        )}
                      </td>
                      <td className="px-3 py-3 text-slate-600 dark:text-slate-400 leading-5 max-w-xs">
                        {task.action}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex items-center gap-1.5">
                          <span className={cn('h-2 w-2 rounded-full flex-shrink-0', cfg.dot)} />
                          <select
                            value={status}
                            onChange={e => setStatus(idx, e.target.value as TaskStatus)}
                            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-[10px] font-semibold text-slate-700 dark:text-slate-300 focus:outline-none focus:ring-1 focus:ring-blue-400"
                          >
                            {(Object.keys(STATUS_CONFIG) as TaskStatus[]).map(s => (
                              <option key={s} value={s}>{STATUS_CONFIG[s].label}</option>
                            ))}
                          </select>
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        {fb.feedbackState === 'submitted' ? (
                          <div className="flex items-center gap-1.5">
                            <span className="text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
                              ✓ Submitted
                            </span>
                            {fb.rewardSignal !== undefined && (
                              <span className={cn(
                                'rounded-full px-1.5 py-0.5 text-[9px] font-black',
                                fb.rewardSignal > 0
                                  ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400'
                                  : 'bg-rose-100 dark:bg-rose-900/30 text-rose-700 dark:text-rose-400',
                              )}>
                                {fb.rewardSignal > 0 ? '+' : ''}{fb.rewardSignal.toFixed(1)}
                              </span>
                            )}
                          </div>
                        ) : fb.feedbackState === 'error' ? (
                          <span className="text-[10px] text-rose-500">Submit failed</span>
                        ) : (
                          <div className="flex flex-col gap-1.5 min-w-[180px]">
                            <input
                              type="number"
                              placeholder="Actual t/day (optional)"
                              value={fb.tonnage}
                              onChange={e => updateFeedback(idx, { tonnage: e.target.value })}
                              className="rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-[10px] text-slate-700 dark:text-slate-300 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-blue-400 w-full"
                            />
                            <input
                              type="text"
                              placeholder="Notes (optional)"
                              value={fb.notes}
                              onChange={e => updateFeedback(idx, { notes: e.target.value })}
                              className="rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-[10px] text-slate-700 dark:text-slate-300 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-blue-400 w-full"
                            />
                            <button
                              disabled={!canSubmit || fb.feedbackState === 'submitting'}
                              onClick={() => submitFeedback(idx)}
                              className={cn(
                                'inline-flex items-center justify-center gap-1 rounded-lg px-2 py-1 text-[10px] font-bold transition-colors',
                                canSubmit
                                  ? 'bg-blue-600 hover:bg-blue-700 text-white'
                                  : 'bg-slate-100 dark:bg-slate-800 text-slate-400 cursor-not-allowed',
                              )}
                            >
                              {fb.feedbackState === 'submitting'
                                ? <><Loader2 className="h-3 w-3 animate-spin" /> Submitting…</>
                                : <><Send className="h-3 w-3" /> Submit</>}
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
