import { type components, createApiClient } from "@premove/api-client";

/** The import window for the next browser import of one site. */
export type ImportPlan = components["schemas"]["ImportPlan"];

/** A site the browser imports games from. */
export type Site = "lichess" | "chesscom";

/**
 * The plan, or why there is none. `skip` covers a 429 (imported in the last 5 minutes) and a
 * 404 (no account on that site). Both end the import quietly.
 */
export type PlanResult = { ok: true; plan: ImportPlan } | "skip" | "signed-out" | "error";

/** How an upload ended. `skip` covers a 429 and a 404, as for the plan. */
export type UploadResult = { ok: true; newGames: number } | "skip" | "signed-out" | "error";

type CallOptions = { signal?: AbortSignal; site?: Site };

const QUIET = [404, 429];

/**
 * Calls `GET /games/import` or `GET /games/import/chesscom` from the browser. The browser sends
 * the session cookie.
 *
 * @param options - The cancel signal and the site. Lichess by default.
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
    const { signal } = options;
    const { data, response } =
      options.site === "chesscom"
        ? await client.GET("/games/import/chesscom", { signal })
        : await client.GET("/games/import", { signal });
    if (data) return { ok: true, plan: data };
    if (response.status === 401) return "signed-out";
    return QUIET.includes(response.status) ? "skip" : "error";
  } catch (error) {
    if (options.signal?.aborted) throw error;
    return "error";
  }
}

/**
 * Calls `POST /games/import` (or `/games/import/chesscom`) with the raw game lines, in one
 * request.
 *
 * @param lines - The game lines. An empty list still moves the last import time.
 * @param options - The cancel signal and the site. Lichess by default.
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
    const init = { body: { lines }, signal: options.signal };
    const { data, response } =
      options.site === "chesscom"
        ? await client.POST("/games/import/chesscom", init)
        : await client.POST("/games/import", init);
    if (data) return { ok: true, newGames: data.new_games };
    if (response.status === 401) return "signed-out";
    return QUIET.includes(response.status) ? "skip" : "error";
  } catch (error) {
    if (options.signal?.aborted) throw error;
    return "error";
  }
}
