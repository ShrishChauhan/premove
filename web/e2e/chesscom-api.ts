import { expect, type Page } from "@playwright/test";

// Chess.com sends this header. The browser blocks the mocked reply without it.
const CORS = { "access-control-allow-origin": "*" };

/** One Chess.com archive game, in the PubAPI shape. */
export type ArchiveGame = Record<string, unknown>;

/**
 * The PubAPI profile URL of a player.
 *
 * @param username - The Chess.com username, any case.
 * @returns The profile URL, lowercased as the app asks for it.
 */
export function playerUrl(username: string): string {
  return `https://api.chess.com/pub/player/${username.toLowerCase()}`;
}

/**
 * The URL of the player's one mocked archive month.
 *
 * @param username - The Chess.com username, any case.
 * @returns The December 2026 archive URL.
 */
export function archiveUrl(username: string): string {
  return `${playerUrl(username)}/games/2026/12`;
}

/**
 * A short win for `username` as White, in the Chess.com archive shape.
 *
 * @param uuid - The game uuid.
 * @param username - The Chess.com username of White.
 * @returns The archive game.
 */
export function archiveGame(uuid: string, username: string): ArchiveGame {
  const pgn =
    `[Event "Live Chess"]\n[White "${username}"]\n[Black "e2e-opponent"]\n\n` +
    "1. e4 {[%clk 0:02:59]} 1... e5 {[%clk 0:03:01]} 2. Qh5 {[%clk 0:02:57]} " +
    "2... Nc6 {[%clk 0:02:58.5]} 3. Bc4 {[%clk 0:02:54]} 3... Nf6 {[%clk 0:02:57]} " +
    "4. Qxf7# {[%clk 0:02:51]} 1-0";
  return {
    uuid,
    url: "https://www.chess.com/game/live/150000000001",
    pgn,
    time_control: "180+2",
    time_class: "blitz",
    rated: true,
    rules: "chess",
    initial_setup: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    end_time: Math.floor(Date.now() / 1000),
    white: { username, rating: 1512, result: "win", uuid: "w" },
    black: { username: "e2e-opponent", rating: 1498, result: "checkmated", uuid: "b" },
  };
}

/**
 * Answers the PubAPI for one player: the profile, the archive list and one archive month.
 * Any other URL gets a 404. api.chess.com is never called from CI.
 *
 * @param page - The page to route.
 * @param username - The Chess.com username, any case.
 * @param games - The games of the archive month, oldest first, as Chess.com lists them.
 * @returns The URLs the page asked for.
 */
export async function mockChesscom(
  page: Page,
  username: string,
  games: ArchiveGame[],
): Promise<string[]> {
  const urls: string[] = [];
  const player = playerUrl(username);
  const bodies: Record<string, unknown> = {
    [player]: { username: username.toLowerCase() },
    [`${player}/games/archives`]: { archives: [archiveUrl(username)] },
    [archiveUrl(username)]: { games },
  };
  await page.route("https://api.chess.com/**", (route) => {
    const url = route.request().url();
    urls.push(url);
    const body = bodies[url];
    return route.fulfill({
      status: body ? 200 : 404,
      headers: CORS,
      contentType: "application/json",
      body: JSON.stringify(body ?? { message: "not found" }),
    });
  });
  return urls;
}

/**
 * Links a Chess.com username on the account page. A fill before hydration can be lost, so
 * the fill and the click retry until the linked name shows.
 *
 * @param page - A page on `/account`, signed in with no Chess.com link.
 * @param username - The Chess.com username.
 */
export async function linkOnAccountPage(page: Page, username: string): Promise<void> {
  await expect(async () => {
    await page.getByLabel("Chess.com username").fill(username);
    await page.getByRole("button", { name: "Link username" }).click();
    await expect(page.getByTestId("chesscom-linked")).toHaveText(`Chess.com: ${username}`, {
      timeout: 3_000,
    });
  }).toPass({ timeout: 30_000 });
}
