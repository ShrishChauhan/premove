import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Locator, type Page, test } from "@playwright/test";

import { seed } from "./guest-seed";
import { emptyExport } from "./lichess-export";

// Landing, report and session screenshots at phone width. CI uploads test-results/screenshots as an artifact,
// so a reviewer sees the design without a phone.
// Reduced motion, so each PNG shows the final horizon frame, not a half-drawn route.
test.use({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
test.beforeEach(({ page }) => emptyExport(page));

const DIR = "test-results/screenshots";

// A correct critical item may ask the why check. Engine runs differ, so answer it when shown.
async function answerWhy(page: Page, next: Locator) {
  const why = page.getByRole("group", { name: "Why" });
  await expect(why.or(next)).toBeVisible({ timeout: 60_000 });
  if (await why.isVisible()) await why.getByRole("button").first().click();
  await expect(next).toBeVisible({ timeout: 60_000 });
}

// Both items: the white rook on d1 can take the queen on d8.
function rookItem(game: string, ply: number) {
  return {
    item_id: `${game}:${ply}:anything_here`,
    epd: "3q2k1/5p1p/6p1/8/8/8/5PPP/3R2K1 w - -",
    kind: "anything_here",
    role: "core",
    rating: null,
    solution_uci: ["d1d8"],
    source: "user_game",
    themes: [],
    game_id: game,
    ply,
  };
}

test("landing at 390 px, signed out and signed in", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Get your free report" })).toBeVisible();
  await page.screenshot({ path: `${DIR}/landing-signed-out.png`, fullPage: true });

  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Lichess" }).click();
  await expect(page.getByRole("link", { name: "Today's session" })).toBeVisible();
  await expect(page.getByTestId("focus-link-pending")).toHaveCount(0);
  await page.screenshot({ path: `${DIR}/landing-signed-in.png`, fullPage: true });
});

test("setup at 390 px", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Lichess" }).click();
  await expect(page.getByRole("link", { name: "Today's session" })).toBeVisible();
  await page.goto("/setup");
  await expect(page.getByRole("button", { name: "Save" })).toBeEnabled();
  await page.screenshot({ path: `${DIR}/setup.png`, fullPage: true });
});

test("report at 390 px, empty and with the golden report", async ({ page }) => {
  await page.goto("/report?site=lichess&user=thibault");
  await expect(page.getByRole("button", { name: "Analyze" })).toBeEnabled();
  await page.screenshot({ path: `${DIR}/report-empty.png`, fullPage: true });

  // A saved report shows on load, so no engine run: the test stays fast in CI.
  const report = JSON.parse(
    readFileSync(
      resolve(process.cwd(), "../packages/chess-core/fixtures/golden-report.json"),
      "utf8",
    ),
  );
  await page.evaluate(
    (record) =>
      new Promise<void>((done, fail) => {
        const open = indexedDB.open("premove", 2);
        open.onupgradeneeded = () => {
          for (const name of ["reports", "guest"]) {
            if (!open.result.objectStoreNames.contains(name)) open.result.createObjectStore(name);
          }
        };
        open.onerror = () => fail(open.error);
        open.onsuccess = () => {
          const tx = open.result.transaction("reports", "readwrite");
          tx.objectStore("reports").put(record, "thibault");
          tx.oncomplete = () => {
            open.result.close();
            done();
          };
          tx.onerror = () => fail(tx.error);
        };
      }),
    {
      version: 1,
      provider: "lichess",
      username: "thibault",
      kind: "full",
      savedAt: "2026-12-05T10:00:00.000Z",
      report,
    },
  );
  await page.reload();
  await expect(page.getByTestId("report-summary")).toBeVisible();
  await expect(page.getByRole("img", { name: /^Position, Black to move/ })).toBeVisible();
  await page.screenshot({ path: `${DIR}/report-full.png`, fullPage: true });
});

test("session at 390 px: intro, picked piece, square focus and end", async ({ page }) => {
  test.setTimeout(120_000);
  // A guest record with two items. Item 1 is solved and item 2 skipped: 4 of 8 squares lit.
  await seed(page, {
    version: 1,
    clientId: "6f1c1a52-6a43-4a6e-9a39-6e1f6f0c2b12",
    username: "FakeUser",
    createdAt: "2026-12-06T10:00:00.000Z",
    status: "scheduled",
    upload: "pending",
    items: [rookItem("ccccccc3", 33), rookItem("ccccccc4", 35)],
    attempts: [],
  });
  await page.goto("/session");
  const start = page.getByRole("button", { name: "Start" });
  await expect(start).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: `${DIR}/session-intro.png`, fullPage: true });

  await start.click();
  // The click waits until the board takes moves, after the item search.
  await page.getByRole("button", { name: "d1 white rook" }).click({ timeout: 60_000 });
  await expect(page.getByRole("button", { name: "d8 black queen" })).toHaveAttribute(
    "data-target",
    "capture",
  );
  await expect(page.getByTestId("instruction")).toHaveText("White to move. Find the best move.");
  await page.screenshot({ path: `${DIR}/session-item.png`, fullPage: true });

  // Keyboard focus: Tab moves on from d1 to e1 (dark), f1 (light), g1, h1 (light corner).
  const board = page.locator(".board");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "e1", exact: true })).toBeFocused();
  await board.screenshot({ path: `${DIR}/session-focus-dark.png` });
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "f1", exact: true })).toBeFocused();
  await board.screenshot({ path: `${DIR}/session-focus.png` });
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "h1", exact: true })).toBeFocused();
  await board.screenshot({ path: `${DIR}/session-focus-corner.png` });
  // Back to d1, the picked rook: the focus ring and the frame inside it.
  for (let i = 0; i < 4; i++) await page.keyboard.press("Shift+Tab");
  await expect(page.getByRole("button", { name: "d1 white rook" })).toBeFocused();
  await board.screenshot({ path: `${DIR}/session-focus-selected.png` });

  // The rook is still picked. Take the queen, then skip item 2.
  await page.getByRole("button", { name: "d8 black queen" }).click();
  await answerWhy(page, page.getByText("Item 2 of 2"));
  await page.getByRole("button", { name: "Skip" }).click({ timeout: 60_000 });
  await expect(page.getByRole("heading", { name: "Session done" })).toBeVisible();
  await expect(page.getByTestId("end-count")).toHaveText("Session complete · 1 of 2 solved");
  await expect(page.getByTestId("save-state")).toHaveText("Saved on this device", {
    timeout: 30_000,
  });
  await page.screenshot({ path: `${DIR}/session-end.png`, fullPage: true });
});
