import { type Game, parseGames } from "@premove/chess-core";

/** The result of one games-export request. */
export type FetchResult =
  | { ok: true; status: number; ms: number; games: Game[]; skipped: number }
  | {
      ok: false;
      status?: number;
      ms: number;
      error: "cors-or-network" | "not-found" | "rate-limited" | "http";
    };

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
  const params = new URLSearchParams({
    max: String(max),
    clocks: "true",
    evals: "true",
    opening: "true",
    division: "true",
    accuracy: "true",
    finished: "true",
  });
  const url = `https://lichess.org/api/games/user/${encodeURIComponent(username)}?${params}`;
  const start = performance.now();
  let response: Response;
  try {
    response = await fetch(url, { headers: { Accept: "application/x-ndjson" }, signal });
  } catch (error) {
    if (signal?.aborted) throw error;
    // fetch hides the reason. A missing CORS header and an offline device look the same.
    return { ok: false, ms: performance.now() - start, error: "cors-or-network" };
  }
  if (!response.ok) {
    const error =
      response.status === 404 ? "not-found" : response.status === 429 ? "rate-limited" : "http";
    return { ok: false, status: response.status, ms: performance.now() - start, error };
  }
  // An abort while the body downloads rejects here with the AbortError.
  const { games, skipped } = parseGames(await response.text());
  const ms = performance.now() - start;
  return { ok: true, status: response.status, ms, games, skipped: skipped.length };
}
