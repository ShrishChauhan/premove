import createClient from "openapi-fetch";

import type { paths } from "./schema";

export type { components, paths } from "./schema";

// Typed client for the Premove API. Types come from openapi.json via `npm run generate`.
// Pass `fetch` to replace the global fetch, for example in tests.
export function createApiClient(baseUrl: string, fetch?: typeof globalThis.fetch) {
  return createClient<paths>({ baseUrl, ...(fetch ? { fetch } : {}) });
}
