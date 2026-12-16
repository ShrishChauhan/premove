import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /games/strips`: a page of games with their tiles and seams. */
export type StripsAnswer = components["schemas"]["StripsAnswer"];

/** One analyzed game with its strip of move tiles. */
export type GameStrip = components["schemas"]["GameStrip"];

/** One analyzed owner move in a strip. `seam` names the seam that mends it, or is null. */
export type MoveTile = components["schemas"]["MoveTile"];

/** A Not yet moment and the later Held moment that mends it (design row D22). */
export type Seam = components["schemas"]["Seam"];

/** The page, or why there is none. */
export type StripsResult = { ok: true; answer: StripsAnswer } | "signed-out" | "error";

/** Games per page. A shorter page is the last one. Matches `seam_store.PAGE_GAMES`. */
export const PAGE_GAMES = 20;

const DAY = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" });

/**
 * Calls `GET /games/strips` from the browser. The browser sends the session cookie.
 *
 * @param before - Lists games played before this time. Omit it for the newest page.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The page, `"signed-out"` for a 401, or `"error"`. Never throws.
 */
export async function getStrips(
  before?: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<StripsResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const query = before ? { before } : {};
    const { data, response } = await client.GET("/games/strips", { params: { query } });
    if (data) return { ok: true, answer: data };
    return response.status === 401 ? "signed-out" : "error";
  } catch {
    return "error";
  }
}

/**
 * Calls `POST /games/{game_id}/open`: logs one open of a game from the list.
 *
 * @param gameId - The game.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns True when the open was logged. Never throws: a lost log must not block the page.
 */
export async function openGame(
  gameId: string,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<boolean> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { response } = await client.POST("/games/{game_id}/open", {
      params: { path: { game_id: gameId } },
    });
    return response.ok;
  } catch {
    return false;
  }
}

/**
 * What a screen reader hears for a tile, such as "Move 14, Ng5". A mended tile adds the day
 * of the game that mended it.
 * @param tile The tile.
 * @param seam Its seam, when it has one and the arm shows it.
 */
export function tileLabel(tile: MoveTile, seam?: Seam): string {
  const move = `Move ${tile.move_number}, ${tile.san}`;
  if (!seam) return move;
  return `${move}, mended in your ${DAY.format(new Date(seam.held.played_at))} game`;
}

/**
 * The side that just moved in a position after the move: the user's side.
 * @param fen The position after the move.
 */
export function ownerSide(fen: string): "white" | "black" {
  return fen.split(" ")[1] === "b" ? "white" : "black";
}

/**
 * The `before` time of the next page: the last game's time on a full page, else null.
 * @param games The games of the last page loaded.
 */
export function olderBefore(games: GameStrip[]): string | null {
  if (games.length < PAGE_GAMES) return null;
  return games.at(-1)?.played_at ?? null;
}

/**
 * The tile a key moves focus to along a strip, or null for a key that does not move it.
 * Arrows stop at the ends. Home and End jump to them.
 * @param index The focused tile.
 * @param key The key pressed.
 * @param count The tiles in the strip.
 */
export function nextTile(index: number, key: string, count: number): number | null {
  if (key === "ArrowRight") return Math.min(index + 1, count - 1);
  if (key === "ArrowLeft") return Math.max(index - 1, 0);
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}
