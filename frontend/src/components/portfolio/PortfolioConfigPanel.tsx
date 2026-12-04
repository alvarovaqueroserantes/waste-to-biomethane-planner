'use client';

import { Plus, Trash2 } from 'lucide-react';
import type { AnchorProjection, PortfolioSolver } from '@/lib/api/portfolio';

export interface PortfolioConfigState {
  anchors: AnchorProjection[];
  budgetEur: number;
  riskAversion: number;
  correlationRho: number;
  solver: PortfolioSolver;
  frontierSampleCount: number;
  frontierMin: number;
  frontierMax: number;
}

export interface PortfolioConfigPanelProps {
  value: PortfolioConfigState;
  onChange: (next: PortfolioConfigState) => void;
  onRun: () => void;
  loading: boolean;
  disabled?: boolean;
}

const SAMPLE_ANCHORS: AnchorProjection[] = [
  { run_ref: 'cityk_01', label: 'CityK — palm cluster', expected_roi_pct: 14, roi_sigma_pct: 5, capex_eur: 25_000_000 },
  { run_ref: 'cityf_02', label: 'CityF — food waste hub', expected_roi_pct: 22, roi_sigma_pct: 10, capex_eur: 18_000_000 },
  { run_ref: 'citye_03', label: 'CityE — poultry corridor', expected_roi_pct: 8, roi_sigma_pct: 2, capex_eur: 12_000_000 },
];

const SOLVER_LABELS: Record<PortfolioSolver, string> = {
  mean_variance: 'Mean-Variance (Markowitz QP)',
  binary_greedy: 'Binary Greedy (build/skip)',
};

export function PortfolioConfigPanel({ value, onChange, onRun, loading, disabled }: PortfolioConfigPanelProps) {
  const updateAnchor = (idx: number, patch: Partial<AnchorProjection>) => {
    const next = value.anchors.map((a, i) => (i === idx ? { ...a, ...patch } : a));
    onChange({ ...value, anchors: next });
  };

  const removeAnchor = (idx: number) => {
    onChange({ ...value, anchors: value.anchors.filter((_, i) => i !== idx) });
  };

  const addAnchor = () => {
    const n = value.anchors.length + 1;
    onChange({
      ...value,
      anchors: [
        ...value.anchors,
        { run_ref: `anchor_${n}`, label: `Anchor ${n}`, expected_roi_pct: 12, roi_sigma_pct: 4, capex_eur: 10_000_000 },
      ],
    });
  };

  const loadSamples = () => onChange({ ...value, anchors: SAMPLE_ANCHORS });

  const canRun = !disabled && !loading && value.anchors.length > 0 && value.budgetEur > 0;

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex items-center justify-between">
        <div>
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Configuration</p>
          <h2 className="mt-1 text-lg font-black tracking-tight text-slate-950">Portfolio Inputs</h2>
        </div>
        <button
          type="button"
          onClick={loadSamples}
          className="rounded-xl border border-slate-200 px-3 py-1.5 text-[10px] font-black uppercase tracking-widest text-slate-600 transition hover:bg-slate-50"
        >
          Load samples
        </button>
      </div>

      {/* ── Anchors ─────────────────────────────────────────── */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">
            Anchor projections ({value.anchors.length})
          </p>
          <button
            type="button"
            onClick={addAnchor}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[10px] font-black uppercase tracking-widest text-slate-600 transition hover:bg-slate-50"
            aria-label="Add anchor"
          >
            <Plus className="h-3 w-3" /> Add
          </button>
        </div>
        {value.anchors.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-center text-xs text-slate-500">
            No anchors yet. Add one or click &ldquo;Load samples&rdquo;.
          </div>
        ) : (
          <div className="space-y-2">
            {value.anchors.map((anchor, idx) => (
              <div key={idx} className="grid grid-cols-12 items-center gap-2 rounded-2xl border border-slate-100 bg-slate-50 px-3 py-2">
                <input
                  className="col-span-3 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-mono text-slate-900 outline-none focus:border-slate-400"
                  value={anchor.run_ref}
                  onChange={(e) => updateAnchor(idx, { run_ref: e.target.value })}
                  placeholder="run_ref"
                  aria-label={`Run ref for anchor ${idx + 1}`}
                />
                <input
                  className="col-span-3 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-900 outline-none focus:border-slate-400"
                  value={anchor.label ?? ''}
                  onChange={(e) => updateAnchor(idx, { label: e.target.value })}
                  placeholder="Label"
                  aria-label={`Label for anchor ${idx + 1}`}
                />
                <NumberCell
                  value={anchor.expected_roi_pct}
                  onChange={(v) => updateAnchor(idx, { expected_roi_pct: v })}
                  label="μ %"
                  aria-label={`Expected ROI for anchor ${idx + 1}`}
                />
                <NumberCell
                  value={anchor.roi_sigma_pct}
                  onChange={(v) => updateAnchor(idx, { roi_sigma_pct: v })}
                  label="σ pp"
                  aria-label={`ROI sigma for anchor ${idx + 1}`}
                />
                <NumberCell
                  value={anchor.capex_eur}
                  onChange={(v) => updateAnchor(idx, { capex_eur: v })}
                  label="CAPEX €"
                  span={2}
                  aria-label={`CAPEX for anchor ${idx + 1}`}
                />
                <button
                  type="button"
                  onClick={() => removeAnchor(idx)}
                  className="col-span-1 inline-flex h-8 items-center justify-center rounded-lg text-slate-400 transition hover:bg-white hover:text-rose-500"
                  aria-label={`Remove anchor ${idx + 1}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── Parameters ─────────────────────────────────────── */}
      <div className="mt-6 grid gap-3 md:grid-cols-2">
        <ParamField
          label="Budget (€)"
          value={value.budgetEur}
          onChange={(v) => onChange({ ...value, budgetEur: v })}
          min={0}
          step={1_000_000}
          aria-label="Budget in euros"
        />
        <ParamField
          label="Risk aversion (λ)"
          value={value.riskAversion}
          onChange={(v) => onChange({ ...value, riskAversion: v })}
          min={0}
          step={0.05}
          aria-label="Risk aversion lambda"
        />
        <ParamField
          label="Correlation ρ"
          value={value.correlationRho}
          onChange={(v) => onChange({ ...value, correlationRho: v })}
          min={-1}
          max={1}
          step={0.05}
          aria-label="Correlation rho"
        />
        <div>
          <label className="mb-1 block text-[10px] font-black uppercase tracking-widest text-slate-400">Solver</label>
          <select
            value={value.solver}
            onChange={(e) => onChange({ ...value, solver: e.target.value as PortfolioSolver })}
            className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 outline-none focus:border-slate-400"
            aria-label="Solver"
          >
            {(Object.keys(SOLVER_LABELS) as PortfolioSolver[]).map((s) => (
              <option key={s} value={s}>{SOLVER_LABELS[s]}</option>
            ))}
          </select>
        </div>
      </div>

      {/* ── Frontier params (advanced) ─────────────────────── */}
      <details className="mt-4 rounded-2xl border border-slate-100 bg-slate-50 px-4 py-3">
        <summary className="cursor-pointer text-[10px] font-black uppercase tracking-widest text-slate-500">
          Efficient frontier parameters
        </summary>
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          <ParamField
            label="λ min"
            value={value.frontierMin}
            onChange={(v) => onChange({ ...value, frontierMin: v })}
            min={0}
            step={0.05}
            aria-label="Frontier risk aversion min"
          />
          <ParamField
            label="λ max"
            value={value.frontierMax}
            onChange={(v) => onChange({ ...value, frontierMax: v })}
            min={0}
            step={0.5}
            aria-label="Frontier risk aversion max"
          />
          <ParamField
            label="Samples"
            value={value.frontierSampleCount}
            onChange={(v) => onChange({ ...value, frontierSampleCount: v })}
            min={2}
            max={200}
            step={1}
            aria-label="Frontier sample count"
          />
        </div>
      </details>

      {/* ── Run button ─────────────────────────────────────── */}
      <button
        type="button"
        onClick={onRun}
        disabled={!canRun}
        className="mt-5 w-full rounded-2xl bg-slate-950 px-4 py-3 text-xs font-black uppercase tracking-widest text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-300"
      >
        {loading ? 'Optimizing…' : 'Run optimization'}
      </button>
    </div>
  );
}

const SPAN_CLASS: Record<1 | 2 | 3, string> = {
  1: 'col-span-1',
  2: 'col-span-2',
  3: 'col-span-3',
};

type NumberCellProps = {
  value: number;
  onChange: (v: number) => void;
  label: string;
  span?: 1 | 2 | 3;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'type'>;

function NumberCell({
  value,
  onChange,
  label,
  span = 1,
  ...rest
}: NumberCellProps) {
  return (
    <div className={SPAN_CLASS[span]}>
      <p className="mb-0.5 text-[9px] font-black uppercase tracking-widest text-slate-400">{label}</p>
      <input
        type="number"
        className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-900 outline-none focus:border-slate-400"
        value={Number.isFinite(value) ? value : 0}
        onChange={(e) => onChange(Number(e.target.value))}
        {...rest}
      />
    </div>
  );
}

type ParamFieldProps = {
  label: string;
  value: number;
  onChange: (v: number) => void;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'type'>;

function ParamField({
  label,
  value,
  onChange,
  ...rest
}: ParamFieldProps) {
  return (
    <div>
      <label className="mb-1 block text-[10px] font-black uppercase tracking-widest text-slate-400">{label}</label>
      <input
        type="number"
        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 outline-none focus:border-slate-400"
        value={Number.isFinite(value) ? value : 0}
        onChange={(e) => onChange(Number(e.target.value))}
        {...rest}
      />
    </div>
  );
}
