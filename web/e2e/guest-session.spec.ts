import { expect, type Locator, type Page, test } from "@playwright/test";

// A guest plays the first session from a seeded IndexedDB record, with the real Stockfish WASM.
// No cookie is sent, so the API answers today's session with 401. Engine runs can differ, so
// every outcome rests on stored moves, and the which-blunder move hangs the queen.
const CLIENT_ID = "6f1c1a52-6a43-4a6e-9a39-6e1f6f0c2b11";

function item(gameId: string, ply: number, kind: string, role: string, epd: string, uci: string) {
  const suffix = role === "close" ? ":close" : "";
  return {
    item_id: `${gameId}:${ply}:${kind}${suffix}`,
    epd,
    kind,
    role,
    rating: null,
    solution_uci: [uci],
    source: "user_game",
    themes: [],
    game_id: gameId,
    ply,
  };
}

// Qc8 mates.
const MATE = "k7/8/1K6/2Q5/8/8/8/8 w - -";
const ITEMS = [
  item("aaaaaaa1", 41, "better_move", "warm_up", MATE, "c5c8"),
  // After 1. e4 d5, the game move Qg4 hangs the queen to Bxg4.
  item(
    "bbbbbbb2",
    5,
    "which_blunder",
    "core",
    "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq -",
    "d1g4",
  ),
  // Rxd8+ takes a hanging queen.
  item("ccccccc3", 33, "anything_here", "core", "3q2k1/5p1p/6p1/8/8/8/5PPP/3R2K1 w - -", "d1d8"),
  item("aaaaaaa1", 41, "better_move", "close", MATE, "c5c8"),
];

const RECORD = {
  version: 1,
  clientId: CLIENT_ID,
  username: "FakeUser",
  createdAt: "2026-11-27T10:00:00.000Z",
  status: "scheduled",
  upload: "pending",
  items: ITEMS,
  attempts: [],
};

const EXPECTED = [
  { item_id: ITEMS[0]!.item_id, correct: true, hints_used: 0, skipped: false },
  { item_id: ITEMS[1]!.item_id, correct: true, hints_used: 0, skipped: false },
  { item_id: ITEMS[2]!.item_id, correct: false, hints_used: 0, skipped: true },
  { item_id: ITEMS[3]!.item_id, correct: true, hints_used: 0, skipped: false },
];

// Runs in the page: puts or reads the guest record. It opens the app's database at version 2
// and creates both stores, as `openDb` in lib/report/store.ts does.
function guestStore(value: unknown): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open("premove", 2);
    opening.onupgradeneeded = () => {
      for (const name of ["reports", "guest"]) {
        if (!opening.result.objectStoreNames.contains(name)) {
          opening.result.createObjectStore(name);
        }
      }
    };
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const tx = db.transaction("guest", "readwrite");
      const req =
        value === undefined
          ? tx.objectStore("guest").get("current")
          : tx.objectStore("guest").put(value, "current");
      tx.oncomplete = () => {
        db.close();
        resolve(req.result);
      };
      tx.onerror = () => reject(tx.error);
    };
  });
}

async function seed(page: Page, record: unknown) {
  await page.goto("/");
  await page.evaluate(guestStore, record);
}

async function readRecord(page: Page) {
  const value = await page.evaluate(guestStore, undefined);
  return value as Omit<typeof RECORD, "attempts"> & { attempts: Record<string, unknown>[] };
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

test("a guest plays the first session and the record ends completed", async ({ page }) => {
  test.setTimeout(240_000);
  const sessionPosts: string[] = [];
  page.on("request", (request) => {
    const url = request.url();
    if (request.method() === "POST" && url.includes("/api/sessions/")) sessionPosts.push(url);
  });
  await seed(page, RECORD);
  await page.goto("/session");
  await page.getByRole("button", { name: "Start" }).click({ timeout: 60_000 });

  await expect(page.getByText("Item 1 of 4")).toBeVisible();
  await play(page, "c5c8");
  await answerWhy(page, page.getByText("Item 2 of 4"));

  const choices = page.getByRole("group", { name: "Choices" });
  await choices.getByRole("button", { name: "Qg4", exact: true }).click({ timeout: 60_000 });

  await expect(page.getByText("Item 3 of 4")).toBeVisible();
  await page.getByRole("button", { name: "Skip" }).click({ timeout: 60_000 });

  await expect(page.getByText("Item 4 of 4")).toBeVisible();
  await play(page, "c5c8");
  await answerWhy(page, page.getByRole("heading", { name: "Session done" }));

  await expect(page.getByTestId("save-state")).toHaveText("Saved on this device", {
    timeout: 30_000,
  });
  await expect(
    page.getByRole("button", { name: "Sign in with Lichess to save this session" }),
  ).toBeVisible();
  expect(sessionPosts).toEqual([]);

  const record = await readRecord(page);
  expect(record.status).toBe("completed");
  expect(record.upload).toBe("pending");
  const kept = record.attempts.map((a) => ({
    item_id: a.item_id,
    correct: a.correct,
    hints_used: a.hints_used,
    skipped: a.skipped,
  }));
  expect(kept).toEqual(EXPECTED);
  for (const attempt of record.attempts) {
    expect(Number.isInteger(attempt.time_ms)).toBe(true);
    expect(attempt.time_ms as number).toBeLessThanOrEqual(3_600_000);
  }

  // A reload shows the finished session, not the player.
  await page.reload();
  await expect(page.getByText("First session done")).toBeVisible();
});

test("a visitor with no guest record gets the report link", async ({ page }) => {
  await page.goto("/session");
  await expect(page.getByText("Sign in to train.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Get your report" })).toHaveAttribute(
    "href",
    "/report",
  );
});
