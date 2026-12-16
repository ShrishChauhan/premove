import { expect, type Page, type Route, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// Row G4: the why check before the answer, both arms, with the real Stockfish WASM and a
// mocked sessions API. Ra8 mates. Black is a pawn up, so every other move is far worse, and
// no black piece hangs, no pawn can promote and Black has no threat. So the check always holds
// one true reason (mate) and two false ones.
const SESSION_ID = "22222222-2222-2222-2222-222222222222";
const ITEM_ID = "00000000-0000-0000-0000-0000000000a1";

function today(arm: "on" | "off") {
  return {
    day: "2026-12-16",
    session_id: SESSION_ID,
    status: "scheduled",
    items: [
      {
        item_id: ITEM_ID,
        epd: "6k1/2p2ppp/2r5/8/8/8/5PPP/R5K1 w - -",
        kind: "better_move",
        role: "core",
        rating: null,
        solution_uci: ["a1a8"],
        source: "user_game",
        themes: [],
        concepts: [],
        why_arm: arm,
      },
    ],
  };
}

function json(route: Route, status: number, body: unknown) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

// Mocks the games, concepts and sessions APIs. Returns the attempt bodies the page sends.
async function mockApi(page: Page, arm: "on" | "off") {
  await emptyExport(page);
  await page.route("**/api/games/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/games/pending")) return json(route, 200, []);
    return json(route, 429, { detail: "Too soon" });
  });
  await page.route("**/api/concepts", (route) => json(route, 200, { categories: [], cards: [] }));
  const attempts: Record<string, unknown>[] = [];
  await page.route("**/api/sessions/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/today")) return json(route, 200, today(arm));
    if (path.endsWith("/end-card")) return json(route, 200, { arm: "plain", tomorrow: null });
    if (path.endsWith("/complete")) {
      return json(route, 200, { session_id: SESSION_ID, status: "completed" });
    }
    if (path.endsWith("/attempts")) attempts.push(route.request().postDataJSON());
    return json(route, 200, { session_id: SESSION_ID, status: "started" });
  });
  return attempts;
}

async function play(page: Page, uci: string) {
  const square = (name: string) => page.getByRole("button", { name: new RegExp(`^${name}( |$)`) });
  await square(uci.slice(0, 2)).click({ timeout: 60_000 });
  await square(uci.slice(2, 4)).click();
}

test("the on arm asks the reason before the board opens", async ({ page }) => {
  test.setTimeout(120_000);
  const attempts = await mockApi(page, "on");
  await page.goto("/session");
  await page.getByRole("button", { name: "Start" }).click({ timeout: 60_000 });

  const reason = page.getByRole("group", { name: "Reason" });
  await expect(reason.getByRole("button")).toHaveCount(3, { timeout: 60_000 });
  await expect(page.getByRole("button", { name: /^a1( |$)/ })).toBeDisabled();
  await reason.getByRole("button", { name: "It gives mate" }).click();
  await expect(page.getByTestId("reason-line")).toHaveText(
    "Right. The best move gives mate. Now find it.",
  );
  await play(page, "a1a8");

  await expect(page.getByRole("heading", { name: "Session done" })).toBeVisible({
    timeout: 60_000,
  });
  await expect.poll(() => attempts).toHaveLength(1);
  expect(attempts[0]).toMatchObject({ item_id: ITEM_ID, correct: true, why_check: "right" });
});

test("the off arm opens the board with no question", async ({ page }) => {
  test.setTimeout(120_000);
  const attempts = await mockApi(page, "off");
  await page.goto("/session");
  await page.getByRole("button", { name: "Start" }).click({ timeout: 60_000 });

  await play(page, "a1a8");
  await expect(page.getByRole("group", { name: "Reason" })).toHaveCount(0);
  // The D5 check after the solve stays in the off arm.
  const why = page.getByRole("group", { name: "Why" });
  await why.getByRole("button").first().click({ timeout: 60_000 });

  await expect(page.getByRole("heading", { name: "Session done" })).toBeVisible({
    timeout: 60_000,
  });
  await expect.poll(() => attempts).toHaveLength(1);
  expect(attempts[0]).toMatchObject({ item_id: ITEM_ID, correct: true, why_check: "unpicked" });
});
