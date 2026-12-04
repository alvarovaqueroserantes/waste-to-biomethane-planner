'use client';

/**
 * INFINRG · Landing — Reveal
 *
 * IntersectionObserver-driven fade-in. Respects `prefers-reduced-motion`.
 * Children render immediately; only the entrance transition is gated.
 */
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { cn } from '@/lib/utils';

export interface RevealProps {
  children: ReactNode;
  as?: 'div' | 'section' | 'article' | 'aside' | 'header' | 'footer';
  /** Delay in milliseconds. */
  delay?: number;
  /** Distance the element rises while fading in (px). */
  offset?: number;
  className?: string;
  /** Override default 700ms duration. */
  durationMs?: number;
}

export function Reveal({
  children,
  as = 'div',
  delay = 0,
  offset = 16,
  className,
  durationMs = 700,
}: RevealProps) {
  const ref = useRef<HTMLElement | null>(null);
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (typeof window === 'undefined' || !('IntersectionObserver' in window)) {
      setShown(true);
      return;
    }
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      setShown(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            setShown(true);
            io.disconnect();
          }
        });
      },
      { threshold: 0.12, rootMargin: '0px 0px -80px 0px' },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const style: CSSProperties = {
    transform: shown ? 'translateY(0)' : `translateY(${offset}px)`,
    opacity: shown ? 1 : 0,
    transitionProperty: 'transform, opacity',
    transitionDuration: `${durationMs}ms`,
    transitionTimingFunction: 'cubic-bezier(0.16, 1, 0.3, 1)',
    transitionDelay: `${delay}ms`,
    willChange: 'transform, opacity',
  };

  const Tag = as as 'div';
  return (
    <Tag
      ref={ref as React.RefObject<HTMLDivElement>}
      className={cn('motion-reduce:transition-none', className)}
      style={style}
    >
      {children}
    </Tag>
  );
}
