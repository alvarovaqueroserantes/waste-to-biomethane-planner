'use client';

import { useEffect } from 'react';
import { useDashboardStore } from '@/store/useDashboardStore';

export function Toast() {
  const toast      = useDashboardStore((s) => s.toast);
  const clearToast = useDashboardStore((s) => s.clearToast);

  useEffect(() => {
    if (!toast) return;
    const ms = toast.duration ?? 3000;
    const id = setTimeout(clearToast, ms);
    return () => clearTimeout(id);
  }, [toast, clearToast]);

  if (!toast) return null;

  const colors: Record<string, string> = {
    success: 'bg-emerald-600 border-emerald-500',
    error:   'bg-red-600 border-red-500',
    info:    'bg-indigo-600 border-indigo-500',
  };

  return (
    <div
      className={`fixed bottom-20 left-1/2 -translate-x-1/2 z-[60]
        flex items-center gap-3 px-5 py-3 rounded-xl shadow-2xl border
        text-white text-sm font-medium
        ${colors[toast.type] ?? colors.info}`}
      role="status"
      aria-live="polite"
    >
      <span>{toast.message}</span>
      {toast.action && (
        <button
          onClick={() => { toast.action!.onClick(); clearToast(); }}
          className="ml-1 rounded-lg border border-white/30 bg-white/15 px-2.5 py-1 text-xs font-black uppercase tracking-widest hover:bg-white/25 transition"
        >
          {toast.action.label}
        </button>
      )}
      <button
        onClick={clearToast}
        className="opacity-60 hover:opacity-100 text-xs ml-1"
        aria-label="Dismiss"
      >
        ✕
      </button>
    </div>
  );
}
