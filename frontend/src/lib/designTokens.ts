/**
 * INFINRG · INFINITE ENERGY — typed design tokens (Phase 5 · Slice 1.2)
 *
 * Mirrors the CSS variables declared in `src/app/globals.css` and the
 * Tailwind theme extension in `tailwind.config.ts`. Use these constants
 * when a token is needed in TypeScript (e.g. deck.gl layer colors,
 * Framer Motion durations, runtime style objects) instead of hard-coding
 * hex values or magic numbers.
 */

// ── Legacy utility classes (kept until Slice 14 for parity) ──────────
export const PANEL_BG      = 'bg-white/85 backdrop-blur-xl border border-white/60 shadow-lg';
export const PANEL_BG_DARK = 'bg-slate-900/90 backdrop-blur-md border border-slate-700/60 shadow-xl';
export const SECTION_HEADER = 'text-xs font-semibold text-slate-500 uppercase tracking-wider';
export const STATUS_DOT: Record<string, string> = {
  ok:       'bg-emerald-400',
  warning:  'bg-amber-400',
  critical: 'bg-red-400',
};

// ── Color tokens ─────────────────────────────────────────────────────
export const brand = {
  ink:    '#0A0A0A',
  paper:  '#FAFAF9',
  green: {
    50:  '#F5FAEC',
    100: '#EAF5D8',
    300: '#B8DD7E',
    500: '#76BC21',
    600: '#5FA31A',
    700: '#4A7C2A',
  },
  gradient: 'linear-gradient(94deg, #76BC21 0%, #4A7C2A 100%)',
} as const;

export const stone = {
  50:  '#FAFAF9',
  100: '#F5F5F4',
  200: '#E7E5E4',
  300: '#D6D3D1',
  500: '#78716C',
  700: '#44403C',
  900: '#1C1917',
  950: '#0C0A09',
} as const;

export const signal = {
  proceed:           '#76BC21',
  proceedSoft:       '#EAF5D8',
  halt:              '#E11D48',
  haltSoft:          '#FFE4E6',
  conditional:       '#F59E0B',
  conditionalSoft:   '#FEF3C7',
  info:              '#5B6CFF',
  infoSoft:          '#E8EBFF',
} as const;

// Aliased exports for deck.gl (needs [r,g,b] or [r,g,b,a] tuples)
export const colorRGB = {
  brandGreen500:     [118, 188, 33]   as [number, number, number],
  brandGreen700:     [74, 124, 42]    as [number, number, number],
  brandGreen100:     [234, 245, 216]  as [number, number, number],
  brandGreen300:     [184, 221, 126]  as [number, number, number],
  brandInk:          [10, 10, 10]     as [number, number, number],
  signalHalt:        [225, 29, 72]    as [number, number, number],
  signalConditional: [245, 158, 11]   as [number, number, number],
  signalInfo:        [91, 108, 255]   as [number, number, number],
  stone100:          [245, 245, 244]  as [number, number, number],
  stone300:          [214, 211, 209]  as [number, number, number],
  stone700:          [68, 64, 60]     as [number, number, number],
} as const;

// ── Radius ───────────────────────────────────────────────────────────
export const radius = {
  sm:   6,
  md:   10,
  lg:   16,
  full: 9999,
} as const;

// ── Motion ───────────────────────────────────────────────────────────
export const duration = {
  instant:   0,
  micro:     120,
  short:     200,
  medium:    320,
  long:      480,
  narrative: 800,
} as const;

export const easing = {
  outExpo:    'cubic-bezier(0.16, 1, 0.3, 1)',
  inOutQuart: 'cubic-bezier(0.77, 0, 0.175, 1)',
} as const;

/** Framer Motion spring presets per Phase 3 §A.7 */
export const spring = {
  snap:   { type: 'spring' as const, stiffness: 380, damping: 32, mass: 1 },
  glide:  { type: 'spring' as const, stiffness: 220, damping: 28, mass: 1 },
  settle: { type: 'spring' as const, stiffness: 140, damping: 24, mass: 1.1 },
} as const;

// ── Z-index ──────────────────────────────────────────────────────────
export const zIndex = {
  chrome:  25,
  slot:    30,
  topbar:  40,
  modal:   50,
  palette: 60,
  toast:   70,
} as const;

// ── Spacing scale (px) ───────────────────────────────────────────────
export const space = {
  px:     1,
  '0.5':  2,
  1:      4,
  2:      8,
  3:      12,
  4:      16,
  5:      20,
  6:      24,
  8:      32,
  12:     48,
  16:     64,
  24:     96,
} as const;

// ── Breakpoints (Tailwind defaults, locked) ──────────────────────────
export const breakpoint = {
  sm:    640,
  md:    768,
  lg:    1024,
  xl:    1280,
  '2xl': 1536,
} as const;

// ── Type-safe accessors ──────────────────────────────────────────────
export type BrandGreen    = keyof typeof brand.green;
export type StoneShade    = keyof typeof stone;
export type SignalIntent  = 'proceed' | 'halt' | 'conditional' | 'info';
export type SpringPreset  = keyof typeof spring;
export type DurationToken = keyof typeof duration;

/**
 * Verdict-to-signal mapping — the canonical association between
 * tribunal verdict words and the brand's signal palette.
 */
export const verdictSignal: Record<'PROCEED' | 'HALT' | 'CONDITIONAL', SignalIntent> = {
  PROCEED:     'proceed',
  HALT:        'halt',
  CONDITIONAL: 'conditional',
};
