import createClient from "openapi-fetch";

import type { paths } from "./schema";

export type { components, paths } from "./schema";

/**
 * Create a typed client for the Premove API.
 *
 * Types come from `openapi.json` through `npm run generate`.
 *
 * @param baseUrl - API base URL, for example `http://127.0.0.1:8000`.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns An `openapi-fetch` client for the API paths.
 */
export function createApiClient(baseUrl: string, fetch?: typeof globalThis.fetch) {
  return createClient<paths>({ baseUrl, ...(fetch ? { fetch } : {}) });
}
