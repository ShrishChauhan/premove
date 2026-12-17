import { expect, type Locator, type Page, type Route, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// The /session page with the real Stockfish WASM and a mocked sessions API. The page only
// calls the mocked routes, so no sign-in is needed. Engine runs can differ, so every outcome
// rests on stored moves, and the which-blunder move hangs the queen.
const SESSION_ID = "11111111-1111-1111-1111-111111111111";
const id = (n: number) => `00000000-0000-0000-0000-00000000000${n}`;

const ITEMS = [
  // 1. Re8+ Rxe8 2. Rxe8#.
  {
    item_id: id(1),
    epd: "3r2k1/5ppp/8/8/8/8/4RPPP/4R1K1 w - -",
    kind: "puzzle",
    role: "warm_up",
    rating: 1200,
    solution_uci: ["e2e8", "d8e8", "e1e8"],
    source: "lichess_puzzle",
    themes: [],
    concepts: ["back-rank-mate"],
  },
  {
    item_id: id(2),
    epd: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -",
    kind: "better_move",
    role: "core",
    rating: null,
    solution_uci: ["e2e4"],
    source: "user_game",
    themes: [],
    concepts: [],
  },
  // After 1. e4 d5, the game move Qg4 hangs the queen to Bxg4.
  {
    item_id: id(3),
    epd: "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq -",
    kind: "which_blunder",
    role: "core",
    rating: null,
    solution_uci: ["d1g4"],
    source: "user_game",
    themes: [],
    concepts: [],
  },
  // Rxd8+ takes a hanging queen.
  {
    item_id: id(4),
    epd: "3q2k1/5p1p/6p1/8/8/8/5PPP/3R2K1 w - -",
    kind: "anything_here",
    role: "stretch",
    rating: null,
    solution_uci: ["d1d8"],
    source: "user_game",
    themes: [],
    concepts: [],
  },
  // Qc8 mates.
  {
    item_id: id(5),
    epd: "k7/8/1K6/2Q5/8/8/8/8 w - -",
    kind: "better_move",
    role: "close",
    rating: null,
    solution_uci: ["c5c8"],
    source: "user_game",
    themes: [],
    concepts: [],
  },
];

// No item gets a wrong move, so no refutation shows (design row D3 counts).
const NONE = { refutations: 0, punishments_found: 0 };
const EXPECTED = [
  { item_id: id(1), correct: true, hints_used: 0, skipped: false, ...NONE },
  { item_id: id(2), correct: false, hints_used: 1, skipped: false, ...NONE },
  { item_id: id(3), correct: true, hints_used: 0, skipped: false, ...NONE },
  { item_id: id(4), correct: false, hints_used: 0, skipped: true, ...NONE },
  { item_id: id(5), correct: true, hints_used: 0, skipped: false, ...NONE, score: 1 },
];

// The focus cue in lib/session/focus.ts.
const FOCUS_CUE = "When they move, ask: what does it attack?";

type Attempt = { item_id: string; time_ms: number } & Record<string, unknown>;
type Event = { call: "start" | "complete" } | { call: "attempt"; body: Attempt; status: number };

function json(route: Route, status: number, body: unknown) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

// Mocks the games API. The import plan gets a 429, a quiet skip. No game is pending.
async function mockGames(page: Page) {
  const calls: string[] = [];
  await emptyExport(page);
  await page.route("**/api/games/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    calls.push(`${route.request().method()} ${path}`);
    if (path.endsWith("/games/import")) return json(route, 429, { detail: "Too soon" });
    if (path.endsWith("/games/pending")) return json(route, 200, []);
    return json(route, 404, { detail: "Not found" });
  });
  return calls;
}

// The player's collection: back-rank mate is new. Item 1 shows its card.
const COLLECTION = {
  categories: [{ category: "tactics", unlocked: 0, available: 1 }],
  cards: [
    {
      key: "back-rank-mate",
      category: "tactics",
      title: "Back-rank mate",
      summary: "A rook or queen mates a king trapped behind its own pawns.",
      example_san: null,
      unlocked: false,
      first_met_at: null,
    },
  ],
};

// Mocks the sessions, concepts and games APIs. The first save of item 2 fails with 500.
async function mockApi(page: Page, today: unknown) {
  const games = await mockGames(page);
  await page.route("**/api/concepts", (route) => json(route, 200, COLLECTION));
  const events: Event[] = [];
  const state = { item3BeforeRetry: false };
  let item2Calls = 0;
  await page.route("**/api/sessions/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/today")) return json(route, 200, today);
    if (path.endsWith("/end-card")) return json(route, 200, { arm: "plain", tomorrow: null });
    if (path.endsWith("/start")) {
      events.push({ call: "start" });
      return json(route, 200, { session_id: SESSION_ID, status: "started" });
    }
    if (path.endsWith("/complete")) {
      events.push({ call: "complete" });
      return json(route, 200, { session_id: SESSION_ID, status: "completed" });
    }
    const body = route.request().postDataJSON() as Attempt;
    let status = 201;
    if (body.item_id === id(2) && ++item2Calls === 1) {
      // The failed save ends only once item 3 or a later screen shows. A save that blocked
      // play would hang here, and the retry comes after it.
      const later = page.getByText(/^Item [345] of 5$/).or(page.getByText("Session done"));
      await expect(later).toBeVisible({ timeout: 60_000 });
      state.item3BeforeRetry = true;
      status = 500;
    }
    events.push({ call: "attempt", body, status });
    return json(route, status, { session_id: SESSION_ID, status: "started" });
  });
  return { events, state, games };
}

function square(page: Page, name: string): Locator {
  return page.getByRole("button", { name: new RegExp(`^${name}( |$)`) });
}

// Clicks wait until the board takes moves, so they also wait for the engine search.
async function play(page: Page, uci: string) {
  await square(page, uci.slice(0, 2)).click({ timeout: 60_000 });
  await square(page, uci.slice(2, 4)).click();
}

// A correct critical item may ask the why check. Engine runs differ, so answer it when shown.
async function answerWhy(page: Page, next: Locator) {
  const why = page.getByRole("group", { name: "Why" });
  await expect(why.or(next)).toBeVisible({ timeout: 60_000 });
  if (await why.isVisible()) await why.getByRole("button").first().click();
  await expect(next).toBeVisible({ timeout: 60_000 });
}

test("plays a full session and saves every attempt in order", async ({ page }) => {
  test.setTimeout(240_000);
  const { events, state, games } = await mockApi(page, {
    day: "2026-11-26",
    session_id: SESSION_ID,
    status: "scheduled",
    items: ITEMS,
  });
  await page.goto("/session");
  await page.getByRole("button", { name: "Start" }).click({ timeout: 60_000 });

  await expect(page.getByText("Item 1 of 5")).toBeVisible();
  await play(page, "e2e8");
  await play(page, "e1e8");
  // Item 1 carries a new concept, so its card shows before item 2.
  const card = page.getByRole("region", { name: "Concept met" });
  await answerWhy(page, card);
  await expect(card.getByRole("heading", { name: "Back-rank mate" })).toBeVisible();
  await card.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByText("Item 2 of 5")).toBeVisible();

  await page.getByRole("button", { name: "Show a hint" }).click({ timeout: 60_000 });
  await expect(page.getByTestId("hint")).toBeVisible({ timeout: 60_000 });
  await play(page, "e2e4");

  await expect(page.getByText("Item 3 of 5")).toBeVisible();
  const choices = page.getByRole("group", { name: "Choices" });
  await choices.getByRole("button", { name: "Qg4", exact: true }).click({ timeout: 60_000 });

  await expect(page.getByText("Item 4 of 5")).toBeVisible();
  await page.getByRole("button", { name: "Skip" }).click({ timeout: 60_000 });

  await expect(page.getByText("Item 5 of 5")).toBeVisible();
  await play(page, "c5c8");
  await answerWhy(page, page.getByRole("heading", { name: "Session done" }));

  await expect(page.getByTestId("next-game-focus")).toHaveText(FOCUS_CUE);
  await expect(page.getByTestId("save-state")).toHaveText("Results saved", { timeout: 30_000 });
  await expect(page.getByTestId("concepts-met")).toHaveText("Concepts met: Back-rank mate");

  // The open imported once (429, quiet). The end screen asked for pending games once.
  await expect.poll(() => games.filter((c) => c.endsWith("/games/pending"))).toHaveLength(1);
  expect(games.filter((c) => c === "GET /api/games/import")).toHaveLength(1);
  expect(games.filter((c) => c.startsWith("POST"))).toEqual([]);

  expect(state.item3BeforeRetry).toBe(true);
  expect(events[0]).toEqual({ call: "start" });
  expect(events.filter((e) => e.call === "start")).toHaveLength(1);
  expect(events.filter((e) => e.call === "complete")).toHaveLength(1);
  expect(events.at(-1)).toEqual({ call: "complete" });

  const attempts = events.flatMap((e) => (e.call === "attempt" ? [e] : []));
  expect(attempts.map((a) => a.status)).toEqual([201, 500, 201, 201, 201, 201]);
  const sent = attempts.map(({ body }) =>
    Object.fromEntries(Object.entries(body).filter(([key]) => key !== "time_ms")),
  );
  expect(sent).toEqual([EXPECTED[0], EXPECTED[1], ...EXPECTED.slice(1)]);
  for (const { body } of attempts) {
    expect(Number.isInteger(body.time_ms)).toBe(true);
    expect(body.time_ms).toBeGreaterThanOrEqual(0);
    expect(body.time_ms).toBeLessThanOrEqual(3_600_000);
  }
});

test("an empty day shows the empty text and starts no engine", async ({ page }) => {
  const engineLoads: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/engine/")) engineLoads.push(request.url());
  });
  const { games } = await mockApi(page, {
    day: "2026-11-26",
    session_id: null,
    status: "empty",
    items: [],
  });
  await page.goto("/session");
  await expect(
    page.getByText("No session today yet. Play a few rated games, then come back."),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Home" })).toBeVisible();
  // The open still imports, Lichess then Chess.com, with no engine.
  await expect
    .poll(() => games)
    .toEqual(["GET /api/games/import", "GET /api/games/import/chesscom"]);
  expect(engineLoads).toEqual([]);
});
