import { expect, type Page, type Route, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// Row G13: the loss review offer on the games list, both arms, with a mocked API. The API
// decides the flag and the arm. The review arm gets `review` on the first page, the control
// arm gets null.
const GAME_ID = "33333333-3333-3333-3333-333333333333";
const SESSION_ID = "44444444-4444-4444-4444-444444444444";

const LOSS = {
  id: GAME_ID,
  played_at: "2026-12-16T18:00:00Z",
  speed: "blitz",
  color: "white",
  result: "loss",
  tiles: [{ ply: 41, move_number: 21, san: "Kh1", seam: null }],
};

const REVIEW = {
  day: "2026-12-17",
  session_id: SESSION_ID,
  status: "scheduled",
  items: [
    {
      item_id: "00000000-0000-0000-0000-0000000000b1",
      epd: "6k1/2p2ppp/2r5/8/8/8/5PPP/R5K1 w - -",
      kind: "better_move",
      role: "core",
      rating: null,
      solution_uci: ["a1a8"],
      source: "user_game",
      themes: [],
      concepts: [],
    },
  ],
};

function json(route: Route, status: number, body: unknown) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

// Mocks the games, concepts and sessions APIs. Returns the review bodies the page posts.
async function mockApi(page: Page, arm: "review" | "control") {
  await emptyExport(page);
  await page.route("**/api/games/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/games/strips")) {
      const review = arm === "review" ? { game_id: GAME_ID } : null;
      return json(route, 200, { shown: true, games: [LOSS], seams: [], review });
    }
    if (path.endsWith("/games/pending")) return json(route, 200, []);
    return json(route, 429, { detail: "Too soon" });
  });
  await page.route("**/api/concepts", (route) => json(route, 200, { categories: [], cards: [] }));
  const posted: unknown[] = [];
  await page.route("**/api/sessions/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/loss-review")) {
      posted.push(route.request().postDataJSON());
      return arm === "review"
        ? json(route, 200, REVIEW)
        : json(route, 404, { detail: "No review to offer" });
    }
    return json(route, 200, { session_id: SESSION_ID, status: "started" });
  });
  return posted;
}

test("the review arm offers the loss review and opens it", async ({ page }) => {
  test.setTimeout(120_000);
  const posted = await mockApi(page, "review");
  await page.goto("/games");

  await expect(page.getByText("Your last game was a loss.")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("link", { name: "Review the critical moment, 2 minutes" }).click();

  await expect(page).toHaveURL(new RegExp(`/train\\?review=${GAME_ID}$`));
  await expect(page.getByText("Review: your loss, 1 position")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("button", { name: "Start" })).toBeVisible();
  expect(posted).toEqual([{ game_id: GAME_ID }]);
});

test("the control arm sees the games with no offer", async ({ page }) => {
  test.setTimeout(120_000);
  const posted = await mockApi(page, "control");
  await page.goto("/games");

  await expect(page.getByRole("list", { name: /^Moves, blitz/ })).toBeVisible({
    timeout: 60_000,
  });
  await expect(page.getByText("Your last game was a loss.")).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Review the critical moment/ })).toHaveCount(0);
  expect(posted).toEqual([]);
});
