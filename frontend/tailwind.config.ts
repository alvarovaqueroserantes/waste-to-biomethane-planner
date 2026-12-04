import type { Config } from 'tailwindcss';

/**
 * INFINRG · INFINITE ENERGY — Tailwind theme extension (Phase 5 · Slice 1.1)
 *
 * Every chromatic value reads from a CSS variable defined in globals.css so
 * theming, dark mode, and tenant-skinning all flow through one file.
 * Tokens align 1:1 with Phase 3 §A and the design-tokens.ts module.
 */
const config: Config = {
  darkMode: ['class', '[data-theme="dark"]'],
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans:     ['var(--font-sans)', 'Inter', 'system-ui', 'sans-serif'],
        display:  ['var(--font-display)', 'Inter Tight', 'Inter', 'system-ui', 'sans-serif'],
        mono:     ['var(--font-mono)', 'JetBrains Mono', 'ui-monospace', 'monospace'],
        serif:    ['var(--font-serif)', 'Lora', 'Georgia', 'serif'],
        humanist: ['var(--font-humanist)', 'Plus CityK Sans', 'Inter', 'system-ui', 'sans-serif'],
      },
      fontSize: {
        'caption-xs': ['0.6875rem', { lineHeight: '0.875rem',  letterSpacing: '0.04em' }],
        'caption-sm': ['0.75rem',   { lineHeight: '1rem',      letterSpacing: '0.02em' }],
        'body-sm':    ['0.8125rem', { lineHeight: '1.125rem',  letterSpacing: '0' }],
        'body-md':    ['0.875rem',  { lineHeight: '1.25rem',   letterSpacing: '0' }],
        'body-lg':    ['1rem',      { lineHeight: '1.5rem',    letterSpacing: '0' }],
        'title-sm':   ['1.125rem',  { lineHeight: '1.5rem',    letterSpacing: '-0.005em' }],
        'title-md':   ['1.25rem',   { lineHeight: '1.75rem',   letterSpacing: '-0.01em' }],
        'title-lg':   ['1.5rem',    { lineHeight: '2rem',      letterSpacing: '-0.015em' }],
        'display-xs': ['1.75rem',   { lineHeight: '2.25rem',   letterSpacing: '-0.02em' }],
        'display-sm': ['2.25rem',   { lineHeight: '2.625rem',  letterSpacing: '-0.025em' }],
        'display-md': ['3rem',      { lineHeight: '3.375rem',  letterSpacing: '-0.03em' }],
        'display-lg': ['4rem',      { lineHeight: '4.25rem',   letterSpacing: '-0.035em' }],
        'display-2xl':['5.5rem',    { lineHeight: '5.75rem',   letterSpacing: '-0.04em' }],
        'mono-sm':    ['0.75rem',   { lineHeight: '1.125rem',  letterSpacing: '0' }],
        'mono-md':    ['0.8125rem', { lineHeight: '1.25rem',   letterSpacing: '0' }],
      },
      colors: {
        // Legacy (kept until Slice 14)
        background: 'var(--background)',
        foreground: 'var(--foreground)',

        // Brand
        brand: {
          ink:    'var(--wtb-brand-ink)',
          paper:  'var(--wtb-brand-paper)',
          green: {
            50:  'var(--wtb-brand-green-50)',
            100: 'var(--wtb-brand-green-100)',
            300: 'var(--wtb-brand-green-300)',
            500: 'var(--wtb-brand-green-500)',
            600: 'var(--wtb-brand-green-600)',
            700: 'var(--wtb-brand-green-700)',
          },
        },

        // Override stone (warm neutral spine)
        stone: {
          50:  'var(--wtb-stone-50)',
          100: 'var(--wtb-stone-100)',
          200: 'var(--wtb-stone-200)',
          300: 'var(--wtb-stone-300)',
          500: 'var(--wtb-stone-500)',
          700: 'var(--wtb-stone-700)',
          900: 'var(--wtb-stone-900)',
          950: 'var(--wtb-stone-950)',
        },

        // Signal
        signal: {
          proceed:     'var(--wtb-signal-proceed)',
          'proceed-soft': 'var(--wtb-signal-proceed-soft)',
          halt:        'var(--wtb-signal-halt)',
          'halt-soft': 'var(--wtb-signal-halt-soft)',
          conditional: 'var(--wtb-signal-conditional)',
          'conditional-soft': 'var(--wtb-signal-conditional-soft)',
          info:        'var(--wtb-signal-info)',
          'info-soft': 'var(--wtb-signal-info-soft)',
        },

        // Semantic
        surface: {
          canvas:   'var(--wtb-surface-canvas)',
          sheet:    'var(--wtb-surface-sheet)',
          elevated: 'var(--wtb-surface-elevated)',
          sunken:   'var(--wtb-surface-sunken)',
        },
        text: {
          primary:   'var(--wtb-text-primary)',
          secondary: 'var(--wtb-text-secondary)',
          muted:     'var(--wtb-text-muted)',
          inverse:   'var(--wtb-text-inverse)',
        },
        border: {
          subtle: 'var(--wtb-border-subtle)',
          strong: 'var(--wtb-border-strong)',
          focus:  'var(--wtb-border-focus)',
        },
      },
      backgroundImage: {
        'brand-gradient': 'var(--wtb-brand-gradient)',
        'overlay-sheet':  'var(--wtb-overlay-sheet)',
        'overlay-card':   'var(--wtb-overlay-card)',
        'overlay-pill':   'var(--wtb-overlay-pill)',
        'overlay-scrim':  'var(--wtb-overlay-scrim)',
      },
      borderRadius: {
        sm:   'var(--wtb-radius-sm)',
        md:   'var(--wtb-radius-md)',
        lg:   'var(--wtb-radius-lg)',
        full: 'var(--wtb-radius-full)',
      },
      boxShadow: {
        float: 'var(--wtb-shadow-float)',
        modal: 'var(--wtb-shadow-modal)',
        'focus-green': 'var(--wtb-shadow-focus-green)',
        'focus-info':  'var(--wtb-shadow-focus-info)',
      },
      transitionDuration: {
        instant:   'var(--wtb-duration-instant)',
        micro:     'var(--wtb-duration-micro)',
        short:     'var(--wtb-duration-short)',
        medium:    'var(--wtb-duration-medium)',
        long:      'var(--wtb-duration-long)',
        narrative: 'var(--wtb-duration-narrative)',
      },
      transitionTimingFunction: {
        'out-expo':     'var(--wtb-ease-out-expo)',
        'in-out-quart': 'var(--wtb-ease-in-out-quart)',
      },
      zIndex: {
        chrome:  'var(--wtb-z-chrome)',
        slot:    'var(--wtb-z-slot)',
        topbar:  'var(--wtb-z-topbar)',
        modal:   'var(--wtb-z-modal)',
        palette: 'var(--wtb-z-palette)',
        toast:   'var(--wtb-z-toast)',
      },
    },
  },
  plugins: [],
};

export default config;
