'use client';

import { Calculator, Loader2 } from 'lucide-react';
import { useState } from 'react';

export interface WhatIfFormValues {
  gate_fee_delta_eur_ton: number | null;
  capex_delta_pct: number | null;
  feedstock_availability_delta_pct: number | null;
  prompt: string;
}

export function WhatIfPanel({
  disabledReason,
  loading,
  onRun,
}: {
  disabledReason?: string | null;
  loading?: boolean;
  onRun: (values: WhatIfFormValues) => void;
}) {
  const [gateFee, setGateFee] = useState('5');
  const [capex, setCapex] = useState('-3');
  const [availability, setAvailability] = useState('10');
  const [prompt, setPrompt] = useState('Test stronger feedstock availability and modest capex improvement.');

  const disabled = Boolean(disabledReason) || loading;

  return (
    <section className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5 shadow-sm dark:shadow-slate-900/50">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Fast What-If</p>
          <p className="mt-1 text-xs font-semibold text-slate-700 dark:text-slate-300">Deterministic micro-simulation for selected run</p>
        </div>
        <Calculator className="h-4 w-4 text-slate-300 dark:text-slate-600" />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Gate fee delta EUR/t" value={gateFee} onChange={setGateFee} />
        <Input label="Capex delta %" value={capex} onChange={setCapex} />
        <Input label="Feedstock availability %" value={availability} onChange={setAvailability} />
      </div>
      <textarea
        value={prompt}
        onChange={(event) => setPrompt(event.target.value)}
        className="mt-3 min-h-20 w-full resize-none rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-sm dark:text-slate-100 outline-none transition focus:border-slate-400"
      />
      {disabledReason && <p className="mt-2 text-xs font-semibold text-amber-700">{disabledReason}</p>}
      <button
        onClick={() => onRun({
          gate_fee_delta_eur_ton: Number.isFinite(Number(gateFee)) ? Number(gateFee) : null,
          capex_delta_pct: Number.isFinite(Number(capex)) ? Number(capex) : null,
          feedstock_availability_delta_pct: Number.isFinite(Number(availability)) ? Number(availability) : null,
          prompt,
        })}
        disabled={disabled}
        className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 dark:bg-slate-700 px-4 py-3 text-xs font-black uppercase tracking-widest text-white transition hover:bg-slate-800 dark:hover:bg-slate-600 disabled:cursor-not-allowed disabled:bg-slate-100 dark:disabled:bg-slate-800 disabled:text-slate-400 dark:disabled:text-slate-600"
      >
        {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Calculator className="h-4 w-4" />}
        Run What-If
      </button>
    </section>
  );
}

function Input({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block">
      <span className="text-[9px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{label}</span>
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1 h-10 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 text-sm font-semibold text-slate-900 dark:text-slate-100 outline-none transition focus:border-slate-400"
      />
    </label>
  );
}
