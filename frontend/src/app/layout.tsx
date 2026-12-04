import type { Metadata } from 'next';
import { Inter, Inter_Tight, JetBrains_Mono, Lora, Plus_CityK_Sans } from 'next/font/google';
import 'maplibre-gl/dist/maplibre-gl.css';
import './globals.css';
import { AppProviders } from '@/components/providers/AppProviders';

/**
 * Typography — INFINRG
 *
 * Inter             → UI body / labels / chrome (Decision Room, /runs)
 * Inter Tight       → Display (verdict word, KPI numerals, memo hero)
 * JetBrains Mono    → Code, log viewer, run-refs
 * Lora              → Serif display for the marketing landing headings
 * Plus CityK Sans → Humanist sans for the marketing landing body
 *
 * `--font-inter` legacy alias kept until full retirement.
 */
const inter = Inter({
  subsets: ['latin'],
  variable: '--font-sans',
  display: 'swap',
});
const interTight = Inter_Tight({
  subsets: ['latin'],
  weight: ['200', '300', '400', '500'],
  variable: '--font-display',
  display: 'swap',
});
const jetbrainsMono = JetBrains_Mono({
  subsets: ['latin'],
  weight: ['400', '500'],
  variable: '--font-mono',
  display: 'swap',
});
const lora = Lora({
  subsets: ['latin'],
  weight: ['400', '500', '600'],
  variable: '--font-serif',
  display: 'swap',
});
const cityk = Plus_CityK_Sans({
  subsets: ['latin'],
  weight: ['400', '500', '600'],
  variable: '--font-humanist',
  display: 'swap',
});
const interLegacy = Inter({ subsets: ['latin'], variable: '--font-inter' });

export const metadata: Metadata = {
  title: 'INFINRG · Biomethane Planner',
  description: 'Locate the next biomethane corridor.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const fontVars = [
    inter.variable,
    interTight.variable,
    jetbrainsMono.variable,
    lora.variable,
    cityk.variable,
    interLegacy.variable,
  ].join(' ');

  return (
    // suppressHydrationWarning: the FOUC script below intentionally mutates the
    // <html> `data-theme` attribute + `dark` class before React hydrates (from
    // localStorage), so the client <html> legitimately differs from the SSR'd
    // "light" default. This suppresses the warning for THIS element's attributes
    // only (one level); ThemeProvider then owns the theme post-mount.
    <html lang="en" data-theme="light" className={fontVars} suppressHydrationWarning>
      <head>
        {/* Light is the default. Only apply a stored theme before first paint to
            avoid a flash. The key is versioned ('wtb:theme:v2') so any stale
            'dark' under the legacy 'wtb:theme' key is ignored — every visitor
            now lands on light/white unless they explicitly choose dark. */}
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem('wtb:theme:v2');if(t==='dark'){document.documentElement.setAttribute('data-theme','dark');document.documentElement.classList.add('dark');}}catch(e){}})();`,
          }}
        />
      </head>
      <body className="font-sans antialiased bg-surface-canvas text-text-primary">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
