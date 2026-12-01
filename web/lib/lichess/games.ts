import { type Game, parseGames } from "@premove/chess-core";

/** The result of one games-export request. */
export type FetchResult =
  | { ok: true; status: number; ms: number; games: Game[]; skipped: number }
  | {
      ok: false;
      status?: number;
      ms: number;
      error: FetchError;
    };

/** The kinds of failure of one export request. */
export type FetchError = "cors-or-network" | "not-found" | "rate-limited" | "http";

/** The raw lines of one export request, or the kind of failure. */
export type LinesResult =
  { ok: true; lines: string[] } | { ok: false; status?: number; error: FetchError };

/**
 * Builds the Lichess games-export URL. The browser report and the browser import share it.
 *
 * @param username - The Lichess username.
 * @param options - The export window.
 * @param options.max - The number of games to request.
 * @param options.since - Only games played after this time, in epoch milliseconds.
 * @returns The URL.
 */
export function exportUrl(username: string, options: { max: number; since?: number }): string {
  const params = new URLSearchParams({
    max: String(options.max),
    clocks: "true",
    evals: "true",
    opening: "true",
    division: "true",
    accuracy: "true",
    finished: "true",
  });
  if (options.since !== undefined) params.set("since", String(options.since));
  return `https://lichess.org/api/games/user/${encodeURIComponent(username)}?${params}`;
}

type Download =
  { ok: true; status: number; text: string } | { ok: false; status?: number; error: FetchError };

async function download(
  url: string,
  signal: AbortSignal | undefined,
  fetch: typeof globalThis.fetch,
): Promise<Download> {
  let response: Response;
  try {
    response = await fetch(url, { headers: { Accept: "application/x-ndjson" }, signal });
  } catch (error) {
    if (signal?.aborted) throw error;
    // fetch hides the reason. A missing CORS header and an offline device look the same.
    return { ok: false, error: "cors-or-network" };
  }
  if (!response.ok) {
    const error =
      response.status === 404 ? "not-found" : response.status === 429 ? "rate-limited" : "http";
    return { ok: false, status: response.status, error };
  }
  // An abort while the body downloads rejects here with the AbortError.
  return { ok: true, status: response.status, text: await response.text() };
}

/**
 * Downloads a user's recent games from the Lichess export, from the browser.
 *
 * @param username - The Lichess username.
 * @param options - Request options.
 * @param options.max - The number of games to request.
 * @param options.signal - Cancels the request.
 * @returns The games chess-core could parse, or the kind of failure.
 * @throws An `AbortError` when `signal` aborts.
 */
export async function fetchGames(
  username: string,
  options: { max?: number; signal?: AbortSignal } = {},
): Promise<FetchResult> {
  const { max = 50, signal } = options;
  const start = performance.now();
  const result = await download(exportUrl(username, { max }), signal, globalThis.fetch);
  const ms = performance.now() - start;
  if (!result.ok) return { ...result, ms };
  const { games, skipped } = parseGames(result.text);
  return { ok: true, status: result.status, ms, games, skipped: skipped.length };
}

/**
 * Downloads a user's export lines unparsed, for the browser import. The API parses them.
 *
 * @param username - The Lichess username.
 * @param options - Request options.
 * @param options.max - The number of games to request.
 * @param options.since - Only games played after this time, in epoch milliseconds.
 * @param options.signal - Cancels the request.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns The non-blank lines, or the kind of failure.
 * @throws An `AbortError` when `signal` aborts.
 */
export async function fetchLines(
  username: string,
  options: { max: number; since?: number; signal?: AbortSignal },
  fetch: typeof globalThis.fetch = globalThis.fetch,
): Promise<LinesResult> {
  const { max, since, signal } = options;
  const result = await download(exportUrl(username, { max, since }), signal, fetch);
  if (!result.ok) return result;
  const lines = result.text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  return { ok: true, lines };
}
