import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /sessions/{session_id}/end-card` (design row D18). */
export type EndCard = components["schemas"]["EndCard"];

/**
 * Calls `GET /sessions/{session_id}/end-card` from the browser. The browser sends the cookie.
 *
 * @param sessionId - The completed session.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The end card, or null for a 404, any other failure or no network. Never throws.
 */
export async function getEndCard(
  sessionId: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<EndCard | null> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.GET("/sessions/{session_id}/end-card", {
      params: { path: { session_id: sessionId } },
    });
    return data ?? null;
  } catch {
    return null;
  }
}
