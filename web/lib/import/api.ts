import { type components, createApiClient } from "@premove/api-client";

/** The Lichess export window for the next browser import. */
export type ImportPlan = components["schemas"]["ImportPlan"];

/**
 * The plan, or why there is none. `skip` covers a 429 (imported in the last 5 minutes) and a
 * 404 (no Lichess account). Both end the import quietly.
 */
export type PlanResult = { ok: true; plan: ImportPlan } | "skip" | "signed-out" | "error";

/** How an upload ended. `skip` covers a 429 and a 404, as for the plan. */
export type UploadResult = { ok: true; newGames: number } | "skip" | "signed-out" | "error";

type CallOptions = { signal?: AbortSignal };

const QUIET = [404, 429];

/**
 * Calls `GET /games/import` from the browser. The browser sends the session cookie.
 *
 * @param options - The cancel signal.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The plan, `"skip"`, `"signed-out"` for a 401, or `"error"`. Rethrows an abort.
 */
export async function fetchImportPlan(
  options: CallOptions,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<PlanResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/games/import", { signal: options.signal });
    if (data) return { ok: true, plan: data };
    if (response.status === 401) return "signed-out";
    return QUIET.includes(response.status) ? "skip" : "error";
  } catch (error) {
    if (options.signal?.aborted) throw error;
    return "error";
  }
}

/**
 * Calls `POST /games/import` with the raw Lichess export lines, in one request.
 *
 * @param lines - The export lines. An empty list still moves the last import time.
 * @param options - The cancel signal.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The number of new games, `"skip"`, `"signed-out"` or `"error"`. Rethrows an abort.
 */
export async function uploadLines(
  lines: string[],
  options: CallOptions,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<UploadResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.POST("/games/import", {
      body: { lines },
      signal: options.signal,
    });
    if (data) return { ok: true, newGames: data.new_games };
    if (response.status === 401) return "signed-out";
    return QUIET.includes(response.status) ? "skip" : "error";
  } catch (error) {
    if (options.signal?.aborted) throw error;
    return "error";
  }
}
