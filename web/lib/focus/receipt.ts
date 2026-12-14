import { type components, createApiClient } from "@premove/api-client";

/** One moment from a real game where the focus cue came up, with its sample line. */
export type GameReceipt = components["schemas"]["GameReceipt"];

/**
 * Calls `GET /focus/receipt` from the browser. The browser sends the session cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The receipt, or null when there is none, the user is signed out or the call
 *   fails. The home card then shows nothing. Never throws.
 */
export async function getReceipt(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<GameReceipt | null> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.GET("/focus/receipt");
    return data?.receipt ?? null;
  } catch {
    return null;
  }
}
