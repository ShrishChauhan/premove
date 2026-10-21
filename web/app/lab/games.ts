import type { LichessGame } from "@/app/lab/positions";

/** The result of one games-export request. */
export type FetchResult =
  | { ok: true; status: number; ms: number; games: LichessGame[] }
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
 * @param max - The number of games to request.
 * @returns The parsed games, or the kind of failure.
 */
export async function fetchGames(username: string, max = 50): Promise<FetchResult> {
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
    response = await fetch(url, { headers: { Accept: "application/x-ndjson" } });
  } catch {
    // fetch hides the reason. A missing CORS header and an offline device look the same.
    return { ok: false, ms: performance.now() - start, error: "cors-or-network" };
  }
  if (!response.ok) {
    const error =
      response.status === 404 ? "not-found" : response.status === 429 ? "rate-limited" : "http";
    return { ok: false, status: response.status, ms: performance.now() - start, error };
  }
  const text = await response.text();
  const games = text
    .split("\n")
    .filter((line) => line.trim() !== "")
    .map((line) => JSON.parse(line) as LichessGame);
  return { ok: true, status: response.status, ms: performance.now() - start, games };
}
