'use client';

import { Component, type ErrorInfo, type ReactNode } from 'react';
import dynamic from 'next/dynamic';

const LazyCockpitMap = dynamic(
  () => import('@/components/map/CockpitMap').then((mod) => mod.CockpitMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full w-full items-center justify-center bg-white text-sm text-slate-400">
        Loading map...
      </div>
    ),
  },
);

type Props = {
  className?: string;
};

type State = {
  hasError: boolean;
  errorMessage: string | null;
};

class MapErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false, errorMessage: null };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, errorMessage: error.message };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    if (process.env.NODE_ENV !== 'production') {
      // eslint-disable-next-line no-console
      console.error('Map render failed', error, errorInfo);
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-white p-6 text-center">
          <p className="text-sm font-semibold text-slate-700">Map unavailable</p>
          <p className="max-w-md text-xs leading-5 text-slate-400">
            The spatial map chunk failed to load. Core discovery and run monitoring remain available.
          </p>
        </div>
      );
    }
    return this.props.children;
  }
}

export function SafeCockpitMap({ className }: Props) {
  return (
    <div className={className ?? 'relative h-full w-full'}>
      <MapErrorBoundary>
        <LazyCockpitMap />
      </MapErrorBoundary>
    </div>
  );
}
