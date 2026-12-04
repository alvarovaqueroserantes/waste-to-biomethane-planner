'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { LayoutDashboard, MapPin, History, Moon, Sun, Zap, PieChart, Bot } from 'lucide-react';
import { useDashboardStore } from '@/store/useDashboardStore';

// TD-014 — the legacy `cockpit`, `region_a-mill`, `chat`, `tribunal` page
// routes were folded into 308 server-side redirects in `next.config.mjs`,
// so the only places this `ActivePage` type is now reached are the
// real pages: `home`, `site`, `runs`, and the optional `feedstock-map`
// experiment route. The legacy entries (kept as a string-union tail)
// are preserved purely for type-compat with any external caller that
// still passes the old slug — the runtime branch maps them all to the
// `site` nav highlight regardless.
type ActivePage = 'home' | 'site' | 'runs' | 'feedstock-map' | 'portfolio' | 'swarm';
type NavPage = 'home' | 'site' | 'runs' | 'portfolio' | 'swarm';

interface AppNavProps {
  activePage: ActivePage;
}

const NAV_LINKS: { label: string; href: string; page: NavPage; Icon: React.ElementType; desc: string }[] = [
  { label: 'Command Center', href: '/', page: 'home', Icon: LayoutDashboard, desc: 'Overview & workflows' },
  { label: 'Decision Room', href: '/site', page: 'site', Icon: MapPin, desc: 'Site analysis & discovery' },
  { label: 'Portfolio', href: '/portfolio', page: 'portfolio', Icon: PieChart, desc: 'Multi-anchor capital allocation' },
  { label: 'Swarm Insights', href: '/swarm', page: 'swarm', Icon: Bot, desc: 'Autonomous 24/7 discovery' },
  { label: 'Run History', href: '/runs', page: 'runs', Icon: History, desc: 'Pipeline runs & logs' },
];

function activeNavPage(activePage: ActivePage): NavPage {
  if (activePage === 'runs') return 'runs';
  if (activePage === 'portfolio') return 'portfolio';
  if (activePage === 'swarm') return 'swarm';
  if (activePage === 'site' || activePage === 'feedstock-map') return 'site';
  return 'home';
}

interface RunInfo { status: string }
interface LlmStatus { providerLabel: string; status: 'ok' | 'warning' | 'error'; statusLabel: string }

function ThemeToggle() {
  const [dark, setDark] = useState(false);
  useEffect(() => {
    setDark(document.documentElement.classList.contains('dark'));
  }, []);
  const toggle = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle('dark', next);
    try { localStorage.setItem('wtb:theme', next ? 'dark' : 'light'); } catch {}
  };
  return (
    <button
      onClick={toggle}
      className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
      title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
    >
      {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
    </button>
  );
}

export function AppNav({ activePage }: AppNavProps) {
  const [runCount, setRunCount] = useState<number | null>(null);
  const [llmStatus, setLlmStatus] = useState<LlmStatus | null>(null);
  const activeRunRef = useDashboardStore((state) => state.activeRunRef);
  const currentPage = activeNavPage(activePage);

  useEffect(() => {
    fetch('/api/runs')
      .then(r => r.json())
      .then((d: { runs?: RunInfo[] }) => setRunCount((d.runs ?? []).filter(r => r.status === 'completed').length))
      .catch(() => setRunCount(0));

    fetch('/api/llm-status')
      .then(r => r.json())
      .then((d: LlmStatus) => setLlmStatus(d))
      .catch(() => setLlmStatus({ providerLabel: 'LLM error', status: 'error', statusLabel: 'Error' }));
  }, []);

  return (
    <nav className="w-full sticky top-0 z-50 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-700 h-14 flex items-center px-6 gap-4 shrink-0">
      {/* Brand */}
      <Link href="/" className="flex items-center gap-2.5 mr-6 group">
        <div className="w-7 h-7 rounded-lg bg-slate-900 dark:bg-slate-700 flex items-center justify-center group-hover:bg-indigo-600 transition-colors">
          <Zap className="w-3.5 h-3.5 text-white" />
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm font-bold text-slate-900 dark:text-slate-100 whitespace-nowrap tracking-tight">WTB Intelligence</span>
          <span className="hidden sm:block text-[10px] font-semibold text-slate-400 bg-slate-100 dark:bg-slate-800 dark:text-slate-400 rounded-full px-2 py-0.5 leading-none">v6 · MARL</span>
        </div>
      </Link>

      {/* Nav links */}
      <div className="flex items-center gap-0.5 flex-1">
        {NAV_LINKS.map(({ label, href, page, Icon }) => (
          <Link
            key={page}
            href={href}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-all duration-150
              ${currentPage === page
                ? 'text-slate-900 dark:text-slate-100 bg-slate-100 dark:bg-slate-800 font-semibold'
                : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800'
              }`}
          >
            <Icon className={`w-3.5 h-3.5 ${currentPage === page ? 'text-indigo-600' : 'text-slate-400'}`} />
            {label}
          </Link>
        ))}
      </div>

      {/* Right side */}
      <div className="flex items-center gap-3">
        {activeRunRef && (
          <div className="hidden lg:flex items-center gap-1.5 px-2.5 py-1 bg-indigo-50 border border-indigo-100 rounded-full">
            <span className="w-1.5 h-1.5 rounded-full bg-indigo-500" />
            <span className="text-[10px] font-mono text-indigo-700 font-semibold">{activeRunRef.split('-').pop()}</span>
          </div>
        )}

        {runCount !== null && runCount > 0 && (
          <Link href="/runs" className="hidden sm:flex items-center gap-1 text-xs text-slate-400 dark:text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 transition-colors">
            <span className="font-semibold text-slate-600 dark:text-slate-400">{runCount}</span>
            <span>run{runCount !== 1 ? 's' : ''}</span>
          </Link>
        )}

        <ThemeToggle />

        <div className="flex items-center gap-1.5 border-l border-slate-100 dark:border-slate-700 pl-3">
          <span
            className={`w-2 h-2 rounded-full ${
              llmStatus?.status === 'error' ? 'bg-rose-500'
              : llmStatus?.status === 'warning' ? 'bg-amber-500'
              : 'bg-emerald-500 animate-pulse'
            }`}
          />
          <span className="text-xs text-slate-400 dark:text-slate-500 font-medium hidden sm:block">
            {llmStatus?.providerLabel ?? 'LLM'}
          </span>
        </div>
      </div>
    </nav>
  );
}
