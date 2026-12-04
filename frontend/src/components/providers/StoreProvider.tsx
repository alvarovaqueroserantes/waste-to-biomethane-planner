'use client';

import { useEffect, useRef } from 'react';
import { useDashboardStore } from '@/store/useDashboardStore';
import type { DashboardPayload } from '@/types/dashboard';

export function StoreProvider({
  children,
  initialPayload,
}: {
  children: React.ReactNode;
  initialPayload: DashboardPayload | null;
}) {
  const initialized = useRef(false);
  const setPayload = useDashboardStore((s) => s.setPayload);

  useEffect(() => {
    if (!initialized.current && initialPayload) {
      setPayload(initialPayload);
      initialized.current = true;
    }
  }, [initialPayload, setPayload]);

  return <>{children}</>;
}
