import { randomUUID } from "node:crypto";

import { expect, test } from "@playwright/test";

import { archiveGame, archiveUrl, mockChesscom, playerUrl } from "./chesscom-api";
import { emptyExport } from "./lichess-export";

// Google sign-in against fake-google.mjs, then a Chess.com link and the browser import. The
// API and the web app are real. api.chess.com is mocked, never called from CI.
const USERNAME = "E2E_Player";
const PLAYER = playerUrl(USERNAME);
const ARCHIVE = archiveUrl(USERNAME);

test("sign in with Google, link Chess.com from the home prompt, import its games", async ({
  page,
}) => {
  await emptyExport(page);
  const chesscom = await mockChesscom(page, USERNAME, [archiveGame(randomUUID(), USERNAME)]);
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
  expect(uploaded.status()).toBe(201);
  expect(await uploaded.json()).toEqual({ new_games: 1, skipped: 0 });
  expect(chesscom).toEqual([PLAYER, `${PLAYER}/games/archives`, ARCHIVE]);
  // A linked user sees no prompt.
  await expect(page.getByTestId("link-chesscom")).toHaveCount(0);
});
