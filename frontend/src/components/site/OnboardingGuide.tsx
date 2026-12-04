'use client';

import { Brain, MapPin, Play, Search } from 'lucide-react';

interface Step {
  icon: React.ElementType;
  label: string;
  title: string;
  description: string;
  actionLabel: string;
  color: string;
  iconBg: string;
}

const STEPS: Step[] = [
  {
    icon: MapPin,
    label: '01',
    title: 'Set Location',
    description: 'Paste a Google Maps URL or enter latitude and longitude coordinates for the plant site you want to analyse.',
    actionLabel: 'Enter Coordinates',
    color: 'border-sky-200 dark:border-sky-800/30 bg-sky-50/40 dark:bg-sky-900/20',
    iconBg: 'bg-sky-600',
  },
  {
    icon: Search,
    label: '02',
    title: 'Discover Sources',
    description: 'Run AI Discovery to find POME, poultry, and organic waste sources within the search radius using real-world data.',
    actionLabel: 'Run Discovery',
    color: 'border-violet-200 dark:border-violet-800/30 bg-violet-50/40 dark:bg-violet-900/20',
    iconBg: 'bg-violet-600',
  },
  {
    icon: Play,
    label: '03',
    title: 'Run Optimisation',
    description: 'Approve candidates and trigger the spatial pipeline: topology extraction, neural encoder, ALNS heuristic, and DCF model.',
    actionLabel: 'Run Pipeline',
    color: 'border-amber-200 dark:border-amber-800/30 bg-amber-50/40 dark:bg-amber-900/20',
    iconBg: 'bg-amber-600',
  },
  {
    icon: Brain,
    label: '04',
    title: 'AI Tribunal',
    description: 'Launch the CFO vs Risk Agent debate to produce a consensus investment verdict and executive memo.',
    actionLabel: 'Start Tribunal',
    color: 'border-emerald-200 dark:border-emerald-800/30 bg-emerald-50/40 dark:bg-emerald-900/20',
    iconBg: 'bg-emerald-600',
  },
];

interface OnboardingGuideProps {
  onScrollToConfig?: () => void;
}

export function OnboardingGuide({ onScrollToConfig }: OnboardingGuideProps) {
  return (
    <div className="flex min-h-[480px] flex-col items-center justify-center px-4 py-12">
      <p className="text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">Getting Started</p>
      <h2 className="mt-2 text-2xl font-black text-slate-900 dark:text-slate-100">Decision Room Workflow</h2>
      <p className="mt-2 max-w-md text-center text-sm leading-6 text-slate-500 dark:text-slate-400">
        No runs found. Follow the four steps below to create your first spatial intelligence run.
      </p>

      <div className="mt-10 grid w-full max-w-4xl gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((step, index) => {
          const Icon = step.icon;
          const isFirst = index === 0;
          return (
            <div
              key={step.label}
              className={`relative flex flex-col rounded-2xl border p-5 ${step.color}`}
            >
              {/* Step number connector */}
              {index < STEPS.length - 1 && (
                <div className="absolute -right-2 top-8 hidden h-0.5 w-4 bg-slate-200 dark:bg-slate-700 lg:block" />
              )}

              <div className={`flex h-10 w-10 items-center justify-center rounded-xl ${step.iconBg} shadow-sm`}>
                <Icon className="h-5 w-5 text-white" />
              </div>

              <p className="mt-4 text-[10px] font-black uppercase tracking-widest text-slate-400 dark:text-slate-500">{step.label}</p>
              <p className="mt-1 text-sm font-black text-slate-900 dark:text-slate-100">{step.title}</p>
              <p className="mt-2 flex-1 text-xs leading-5 text-slate-500 dark:text-slate-400">{step.description}</p>

              {isFirst && (
                <button
                  onClick={onScrollToConfig}
                  className="mt-4 inline-flex items-center justify-center rounded-xl bg-slate-900 dark:bg-slate-700 px-3 py-2 text-[10px] font-black uppercase tracking-widest text-white transition hover:bg-slate-800 dark:hover:bg-slate-600"
                >
                  {step.actionLabel}
                </button>
              )}
            </div>
          );
        })}
      </div>

      <p className="mt-8 text-xs text-slate-400 dark:text-slate-500">
        Use the <span className="font-bold text-slate-600 dark:text-slate-400">Analysis Configuration</span> panel in the top-right to set your coordinates, then click <span className="font-bold text-slate-600 dark:text-slate-400">AI Discovery</span>.
      </p>
    </div>
  );
}
