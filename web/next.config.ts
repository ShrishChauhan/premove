import { fileURLToPath } from "node:url";

import type { NextConfig } from "next";

// Repo root. npm workspaces put packages and node_modules there.
const repoRoot = fileURLToPath(new URL("..", import.meta.url));

const nextConfig: NextConfig = {
  // Hide the framework name from response headers.
  poweredByHeader: false,
  // Dev only: phone checks load the dev server over Wi-Fi (home, campus or hotspot
  // addresses) or a Cloudflare quick tunnel (docs/how-to/test-locally.md).
  allowedDevOrigins:
    process.env.NODE_ENV === "development"
      ? ["192.168.*.*", "10.*.*.*", "172.*.*.*", "*.trycloudflare.com"]
      : undefined,
  cacheComponents: true,
  partialPrefetching: true,
  // The Dockerfile sets NEXT_OUTPUT=standalone. `next start` and Playwright use the normal build.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  outputFileTracingRoot: repoRoot,
  // The service worker must never come from a cache, so a new version reaches users at once.
  async headers() {
    return [
      {
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Service-Worker-Allowed", value: "/" },
        ],
      },
    ];
  },
  // One origin for the browser: /api/* goes to the API, so the sign-in cookie
  // lives on the web origin and the API needs no CORS. Rewrites are fixed at
  // build time, so API_URL must be set when `next build` runs.
  async rewrites() {
    const apiUrl = process.env.API_URL ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${apiUrl}/:path*` }];
  },
  // The workspace packages ship TypeScript source.
  transpilePackages: ["@premove/api-client", "@premove/chess-core"],
  turbopack: {
    root: repoRoot,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
