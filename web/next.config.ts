import { fileURLToPath } from "node:url";

import type { NextConfig } from "next";

// Repo root. npm workspaces put packages and node_modules there.
const repoRoot = fileURLToPath(new URL("..", import.meta.url));

const nextConfig: NextConfig = {
  // Hide the framework name from response headers.
  poweredByHeader: false,
  cacheComponents: true,
  partialPrefetching: true,
  // The Dockerfile sets NEXT_OUTPUT=standalone. `next start` and Playwright use the normal build.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  outputFileTracingRoot: repoRoot,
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
