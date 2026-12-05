import { randomUUID } from "node:crypto";

import { expect, type Page, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// Google sign-in against fake-google.mjs, then a Chess.com link and the browser import. The
// API and the web app are real. api.chess.com is mocked, never called from CI.
const USERNAME = "E2E_Player";
const PLAYER = `https://api.chess.com/pub/player/${USERNAME.toLowerCase()}`;
const ARCHIVE = `${PLAYER}/games/2026/12`;

// Chess.com sends this header. The browser blocks the mocked reply without it.
const CORS = { "access-control-allow-origin": "*" };

// A short win for the linked player, in the Chess.com archive shape.
function archiveGame(uuid: string) {
  const pgn =
    `[Event "Live Chess"]\n[White "${USERNAME}"]\n[Black "e2e-opponent"]\n\n` +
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
    white: { username: USERNAME, rating: 1512, result: "win", uuid: "w" },
    black: { username: "e2e-opponent", rating: 1498, result: "checkmated", uuid: "b" },
  };
}

// Answers the player check, the archive list and one archive. Returns the URLs asked for.
async function mockChesscom(page: Page): Promise<string[]> {
  const urls: string[] = [];
  const bodies: Record<string, unknown> = {
    [PLAYER]: { username: USERNAME.toLowerCase() },
    [`${PLAYER}/games/archives`]: { archives: [ARCHIVE] },
    [ARCHIVE]: { games: [archiveGame(randomUUID())] },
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

test("sign in with Google, link Chess.com from the home prompt, import its games", async ({
  page,
}) => {
  await emptyExport(page);
  const chesscom = await mockChesscom(page);
  // A fresh Google account each run, so the user starts with no linked site.
  const sub = `e2e-${randomUUID().replace(/-/g, "")}`;
  await page
    .context()
    .addCookies([{ name: "fake_google_sub", value: sub, url: "http://127.0.0.1:8091" }]);

  await page.goto("/");
  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Google" }).click();

  await expect(page).toHaveURL("/");
  await expect(page.getByText(`Signed in as ${sub}@example.com`)).toBeVisible();
  const prompt = page.getByTestId("link-chesscom");
  await expect(prompt).toContainText("Premove is not affiliated with Chess.com.");

  await prompt.getByRole("link", { name: "Link your Chess.com username" }).click();
  await expect(page).toHaveURL("/account");
  await page.getByLabel("Chess.com username").fill(USERNAME);
  await page.getByRole("button", { name: "Link username" }).click();
  await expect(page.getByTestId("chesscom-linked")).toHaveText(`Chess.com: ${USERNAME}`);

  // Home imports on open: the plan, the archives from the browser, then one upload.
  const upload = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/games/import/chesscom",
  );
  await page.goto("/");
  const uploaded = await upload;
  expect(uploaded.status()).toBe(200);
  expect(await uploaded.json()).toEqual({ new_games: 1, skipped: 0 });
  expect(chesscom).toEqual([PLAYER, `${PLAYER}/games/archives`, ARCHIVE]);
  // A linked user sees no prompt.
  await expect(page.getByTestId("link-chesscom")).toHaveCount(0);
});
