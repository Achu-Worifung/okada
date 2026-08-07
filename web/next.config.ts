import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Prerender every route to plain HTML at build time. Nothing here needs a Node
  // process at runtime: there are no route handlers, no server actions and no
  // dynamic segments, and the dashboard talks to the API from the browser. That
  // makes the whole site a folder of files, served from a CDN by DigitalOcean
  // App Platform's static tier — no server to run, patch or scale.
  output: "export",
  // Static hosts resolve `/track` by looking for `/track/index.html`, so emit
  // directory-style paths rather than sibling `track.html` files.
  trailingSlash: true,
  // Every visual on this site is markup, CSS or inline SVG — there are no raster
  // assets to optimise. See components/app-screens/ for the rendered app UI.
  images: { remotePatterns: [] },
};

export default nextConfig;
