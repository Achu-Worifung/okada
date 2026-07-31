import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Every visual on this site is markup, CSS or inline SVG — there are no raster
  // assets to optimise. See components/app-screens/ for the rendered app UI.
  images: { remotePatterns: [] },
};

export default nextConfig;
