import { type components, createApiClient } from "@premove/api-client";

/** Today for a user with under 5 imported games (design row D24). */
export type ThinStart = components["schemas"]["ThinStart"];

/**
 * Calls `GET /focus/start` from the browser. The browser sends the session cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The start, or null at 5 or more games, signed out or when the call fails. The
 *   home card then shows nothing. Never throws.
 */
export async function getStart(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<ThinStart | null> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.GET("/focus/start");
    return data?.start ?? null;
  } catch {
    return null;
  }
}
