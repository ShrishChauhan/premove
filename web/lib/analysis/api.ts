import { type components, createApiClient } from "@premove/api-client";

import type { AnalysisUpload } from "@/lib/analysis/upload-body";

/** One stored game with no analysis yet, with its raw Lichess export line. */
export type PendingGame = components["schemas"]["PendingGame"];

/** The pending games, or why there are none. */
export type PendingResult = { ok: true; games: PendingGame[] } | "signed-out" | "error";

/**
 * How an upload ended. `stored` covers a game analyzed before (200). `skipped` means the API
 * refused this game (404, 409, 422), so the run moves on to the next one.
 */
export type UploadOutcome = "stored" | "skipped" | "signed-out" | "error";

type CallOptions = { signal?: AbortSignal };

/**
 * Calls `GET /games/pending` from the browser. The browser sends the session cookie.
 *
 * @param limit - How many games to ask for, 1 to 20.
 * @param options - The cancel signal.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The games, `"signed-out"` for a 401, or `"error"`. Rethrows an abort.
 */
export async function fetchPending(
  limit: number,
  options: CallOptions,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<PendingResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/games/pending", {
      params: { query: { limit } },
      signal: options.signal,
    });
    if (data) return { ok: true, games: data };
    return response.status === 401 ? "signed-out" : "error";
  } catch (error) {
    if (options.signal?.aborted) throw error;
    return "error";
  }
}

/**
 * Calls `POST /games/{game_id}/analysis` from the browser.
 *
 * @param gameId - Our game id from the pending list.
 * @param body - The upload from `uploadBody`.
 * @param options - The cancel signal.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The outcome. Rethrows an abort.
 */
export async function uploadAnalysis(
  gameId: string,
  body: AnalysisUpload,
  options: CallOptions,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<UploadOutcome> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.POST("/games/{game_id}/analysis", {
      params: { path: { game_id: gameId } },
      body,
      signal: options.signal,
    });
    if (response.ok) return "stored";
    if (response.status === 401) return "signed-out";
    return [404, 409, 422].includes(response.status) ? "skipped" : "error";
  } catch (error) {
    if (options.signal?.aborted) throw error;
    return "error";
  }
}
