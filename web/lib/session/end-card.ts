import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /sessions/{session_id}/end-card` (design row D18). */
export type EndCard = components["schemas"]["EndCard"];

/** The one-tap end rating (design row D18b). */
export type EndRating = components["schemas"]["EndRating"];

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

/**
 * Calls `POST /sessions/{session_id}/end-rating` from the browser (design row D18b).
 *
 * @param sessionId - The completed session.
 * @param rating - Good, fine or hard.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns True when the server saved it. False on any failure. Never throws.
 */
export async function postEndRating(
  sessionId: string,
  rating: EndRating,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<boolean> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.POST("/sessions/{session_id}/end-rating", {
      params: { path: { session_id: sessionId } },
      body: { rating },
    });
    return response.ok;
  } catch {
    return false;
  }
}
