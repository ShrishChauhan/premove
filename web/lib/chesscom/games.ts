import { parseChesscomGame } from "@premove/chess-core";

import type { FetchError, FetchResult, LinesResult } from "@/lib/lichess/games";

/** Most monthly archives one import reads (plan Decision 6). */
export const MAX_ARCHIVES = 24;

const BASE = "https://api.chess.com/pub/player";

/** Whether a Chess.com player exists, or the kind of failure. */
export type PlayerResult = "found" | FetchError;

type Json = { ok: true; body: unknown } | { ok: false; status?: number; error: FetchError };

async function getJson(
  url: string,
  signal: AbortSignal | undefined,
  fetch: typeof globalThis.fetch,
): Promise<Json> {
  let response: Response;
  try {
    // No special headers. The 2026-12-01 browser test needed none.
    response = await fetch(url, { signal });
  } catch (error) {
    if (signal?.aborted) throw error;
    return { ok: false, error: "cors-or-network" };
  }
  if (!response.ok) {
    const error =
      response.status === 404 ? "not-found" : response.status === 429 ? "rate-limited" : "http";
    return { ok: false, status: response.status, error };
  }
  try {
    return { ok: true, body: await response.json() };
  } catch (error) {
    if (signal?.aborted) throw error;
    return { ok: false, status: response.status, error: "http" };
  }
}

const playerUrl = (username: string) => `${BASE}/${encodeURIComponent(username.toLowerCase())}`;

/**
 * Checks that a Chess.com player exists, from the browser. The server makes no Chess.com call.
 *
 * @param username - The Chess.com username.
 * @param options - Request options.
 * @param options.signal - Cancels the request.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns `"found"`, or the kind of failure. `"not-found"` means no such player.
 * @throws An `AbortError` when `signal` aborts.
 */
export async function playerExists(
  username: string,
  options: { signal?: AbortSignal } = {},
  fetch: typeof globalThis.fetch = globalThis.fetch,
): Promise<PlayerResult> {
  const result = await getJson(playerUrl(username), options.signal, fetch);
  return result.ok ? "found" : result.error;
}

// The first instant after an archive month, from its URL ending `/YYYY/MM`. NaN if unknown.
function monthEndMs(archiveUrl: string): number {
  const match = /\/(\d{4})\/(\d{2})$/.exec(archiveUrl);
  if (!match) return Number.NaN;
  // Date.UTC months count from 0, so the 1-based month gives the next month's start.
  return Date.UTC(Number(match[1]), Number(match[2]), 1);
}

function listField(body: unknown, key: string): unknown[] | undefined {
  if (typeof body !== "object" || body === null) return undefined;
  const list = (body as Record<string, unknown>)[key];
  return Array.isArray(list) ? list : undefined;
}

function endMs(game: unknown): number {
  const end = (game as { end_time?: unknown } | null)?.end_time;
  return typeof end === "number" ? end * 1000 : Number.NaN;
}

/**
 * Reads a player's recent games from the Chess.com monthly archives, for the browser import.
 *
 * Requests run one at a time, newest archive first. Reading stops at `max` games, at the
 * first archive month that ends before `since`, or after `MAX_ARCHIVES` archives. A failed
 * archive fails the whole read, so the next open retries the same window.
 *
 * @param username - The Chess.com username.
 * @param options - The import window.
 * @param options.max - The most games to return.
 * @param options.since - Only games that ended at or after this time, in epoch milliseconds.
 * @param options.signal - Cancels the read.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns One JSON line per game, newest first, or the kind of failure.
 * @throws An `AbortError` when `signal` aborts.
 */
export async function fetchArchiveLines(
  username: string,
  options: { max: number; since?: number; signal?: AbortSignal },
  fetch: typeof globalThis.fetch = globalThis.fetch,
): Promise<LinesResult> {
  const { max, since = 0, signal } = options;
  const index = await getJson(`${playerUrl(username)}/games/archives`, signal, fetch);
  if (!index.ok) return index;
  const archives = listField(index.body, "archives");
  if (!archives) return { ok: false, error: "http" };
  const newest = archives
    .filter((url): url is string => typeof url === "string")
    .reverse()
    .slice(0, MAX_ARCHIVES);

  const lines: string[] = [];
  for (const url of newest) {
    if (lines.length >= max || monthEndMs(url) <= since) break;
    const archive = await getJson(url, signal, fetch);
    if (!archive.ok) return archive;
    const games = listField(archive.body, "games");
    if (!games) return { ok: false, error: "http" };
    // An archive lists games oldest first.
    for (const game of [...games].reverse()) {
      if (lines.length >= max) break;
      if (endMs(game) >= since) lines.push(JSON.stringify(game));
    }
  }
  return { ok: true, lines };
}

/**
 * Reads and parses a player's recent Chess.com games, for the guest report in the browser.
 *
 * Gives the same result as the Lichess `fetchGames`, so the report flow takes either.
 *
 * @param username - The Chess.com username.
 * @param options - Request options.
 * @param options.max - The most games to read. 50 by default, as for Lichess.
 * @param options.signal - Cancels the read.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @returns The games chess-core could parse, or the kind of failure. `skipped` counts the rest.
 * @throws An `AbortError` when `signal` aborts.
 */
export async function fetchChesscomGames(
  username: string,
  options: { max?: number; signal?: AbortSignal } = {},
  fetch: typeof globalThis.fetch = globalThis.fetch,
): Promise<FetchResult> {
  const { max = 50, signal } = options;
  const start = performance.now();
  const result = await fetchArchiveLines(username, { max, signal }, fetch);
  const ms = performance.now() - start;
  if (!result.ok) return { ...result, ms };
  const games = result.lines
    .map((line) => parseChesscomGame(JSON.parse(line)))
    .filter((game) => "players" in game);
  // Every request answered 200, or the read would have failed.
  return { ok: true, status: 200, ms, games, skipped: result.lines.length - games.length };
}
