import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import type { Report } from "@premove/chess-core";
import { expect, type Page, test } from "@playwright/test";

// The report flow (C7a) with a mocked Lichess export and the real engine.
// 25 of thibault's games: past the 20-game partial point, short enough for CI.
const NDJSON = readFileSync(
  resolve(process.cwd(), "../packages/chess-core/fixtures/lichess-50.ndjson"),
  "utf8",
)
  .split("\n")
  .slice(0, 25)
  .join("\n");
const EXPORT = "https://lichess.org/api/games/user/**";
// Lichess sends this header. The browser blocks the mocked reply without it.
const CORS = { "access-control-allow-origin": "*" };

async function mockExport(page: Page, status = 200, body = NDJSON) {
  await page.route(EXPORT, (route) =>
    route.fulfill({ status, headers: CORS, contentType: "application/x-ndjson", body }),
  );
}

// Reads the saved report from IndexedDB: what a reload shows (F2b Decision 2).
async function savedReport(page: Page, key: string) {
  return page.evaluate(
    (name) =>
      new Promise<{ kind: string; report: Report }>((done, fail) => {
        const open = indexedDB.open("premove");
        open.onerror = () => fail(open.error);
        open.onsuccess = () => {
          const get = open.result.transaction("reports").objectStore("reports").get(name);
          get.onerror = () => fail(get.error);
          get.onsuccess = () => {
            open.result.close();
            done(get.result);
          };
        };
      }),
    key,
  );
}

// Analyze is enabled only after hydration. Filling earlier can lose the name.
async function waitForHydration(page: Page) {
  await expect(page.getByRole("button", { name: "Analyze" })).toBeEnabled();
}

async function analyze(page: Page, username = "thibault") {
  await page.goto("/report");
  await waitForHydration(page);
  await page.getByLabel("Lichess username").fill(username);
  await page.getByRole("button", { name: "Analyze" }).click();
}

test("reaches the full report after a partial report, and a reload keeps it", async ({ page }) => {
  test.setTimeout(180_000);
  await mockExport(page);
  await analyze(page);
  await expect(page.getByTestId("report-partial-at")).toHaveText(/^Partial report after \d+/, {
    timeout: 120_000,
  });
  await expect(page.getByTestId("report-kind")).toHaveAttribute("data-kind", "full", {
    timeout: 170_000,
  });
  await expect(page.getByTestId("report-saved")).toHaveText("Saved on this device");
  // The full report plans the first session in the browser (D5 guest).
  await expect(page.getByRole("link", { name: "Play your first session" })).toHaveAttribute(
    "href",
    "/session",
  );
  const saved = await savedReport(page, "thibault");
  expect(saved.kind).toBe("full");
  const report = saved.report;
  expect(report.username).toBe("thibault");
  expect(report.sample.games).toBeGreaterThan(20);
  expect(report.sample.games).toBeLessThanOrEqual(25);
  expect(report.sample.lichessMoves).toBeGreaterThan(0);
  // Line searches give Lichess moves a criticality, so the rate rests on more than engine moves.
  expect(report.style.criticalShare.total).toBeGreaterThan(report.sample.engineMoves);

  const summary = await page.getByTestId("report-summary").textContent();
  expect(summary).toContain(String(report.sample.games));

  await page.reload();
  await expect(page.getByTestId("report-kind")).toHaveAttribute("data-kind", "full");
  await expect(page.getByTestId("report-saved")).toHaveText("Saved on this device");
  await expect(page.getByTestId("report-summary")).toHaveText(summary!);
  await expect(page.getByRole("link", { name: "Play your first session" })).toBeVisible();
});

test("stops the analysis on cancel", async ({ page }) => {
  await mockExport(page);
  await analyze(page);
  await expect(page.getByTestId("report-status")).toHaveText(/^Analyzing [1-9]/);
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByTestId("report-status")).toHaveText("Cancelled");
});

for (const [name, status, body, message] of [
  ["an unknown user", 404, "", "No Lichess player has this username."],
  ["a rate limit", 429, "", "Lichess is limiting requests. Try again in one minute."],
  ["a Lichess error", 500, "", "Lichess sent an error. Try again later."],
  ["no games", 200, "", "This player has no finished standard games to analyze."],
] as const) {
  test(`shows the message for ${name}`, async ({ page }) => {
    await mockExport(page, status, body);
    await analyze(page);
    await expect(page.getByTestId("report-error")).toHaveText(message);
  });
}

test("shows the message for a network failure", async ({ page }) => {
  await page.route(EXPORT, (route) => route.abort("failed"));
  await analyze(page);
  await expect(page.getByTestId("report-error")).toHaveText("Lichess did not answer. Try again.");
});

test("shows the message when offline", async ({ page, context }) => {
  await page.goto("/report");
  await waitForHydration(page);
  await context.setOffline(true);
  await page.getByLabel("Lichess username").fill("thibault");
  await page.getByRole("button", { name: "Analyze" }).click();
  await expect(page.getByTestId("report-error")).toHaveText(
    "You are offline. Connect to the internet and try again.",
  );
});
