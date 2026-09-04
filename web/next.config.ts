import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Runs as a Node process, not a folder of files. This is the one
  // irreversible cost of the pivot's web plan — a free CDN tier with nothing
  // to patch becomes a server to run and scale — and it buys three things a
  // static export cannot give at any price:
  //
  //   * subdomain tenancy, because `acme.<domain>` has to resolve to a themed
  //     console before any JavaScript runs, and a static file cannot read its
  //     own hostname at build time;
  //   * an httpOnly session cookie, so the browser holds nothing a script can
  //     steal — which is what makes Slice 5's opaque, revocable sessions
  //     actually pay off;
  //   * server-rendered branding, so a fleet's colours are in the first byte
  //     of HTML rather than arriving after a flash of ours.
  //
  // The marketing pages are unaffected: they have no dynamic segments and no
  // `generateStaticParams`, so Next still prerenders every one of them at
  // build time and serves them as static HTML.

  // Kept, not dropped. Every public URL is already indexed with a trailing
  // slash, and changing that would retire every one of them for a redirect.
  //
  // It applies to route handlers too: `POST /api/session` gets a 308 to
  // `/api/session/`. Browsers preserve the method and body across a 308, so it
  // works — but it doubles every write, so our own client
  // (lib/fleet-api.ts) calls these paths *with* the trailing slash and never
  // pays for the redirect.
  trailingSlash: true,
  // Every visual on this site is markup, CSS or inline SVG — there are no
  // raster assets to optimise. See components/app-screens/ for the rendered
  // app UI.
  images: { remotePatterns: [] },
};

export default nextConfig;
