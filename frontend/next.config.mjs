/** @type {import('next').NextConfig} */
const nextConfig = {
  transpilePackages: ['maplibre-gl'],

  // TD-014 — legacy frontend redirects.
  // These used to live as five-line `redirect('/site')` shims inside
  // `src/app/{cockpit,chat,tribunal,region_a-mill}/page.tsx`. Next.js's
  // `redirects()` config is the canonical location for permanent
  // route rewrites: it produces a true 308 status on the server (better
  // for SEO and bookmarks than the client-side `redirect()` helper)
  // and removes four otherwise-empty route directories from the tree.
  async redirects() {
    return [
      { source: '/cockpit', destination: '/site', permanent: true },
      { source: '/cockpit/:path*', destination: '/site', permanent: true },
      { source: '/chat', destination: '/site', permanent: true },
      { source: '/chat/:path*', destination: '/site', permanent: true },
      { source: '/tribunal', destination: '/site', permanent: true },
      { source: '/tribunal/:path*', destination: '/site', permanent: true },
      { source: '/region_a-mill', destination: '/site', permanent: true },
      { source: '/region_a-mill/:path*', destination: '/site', permanent: true },
    ];
  },
};

export default nextConfig;
