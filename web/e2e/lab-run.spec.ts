import { mkdir, writeFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

// Engine pool run (C4) and two-pass experiment (C4b). It takes minutes, so `npm run e2e` and CI skip it.
// Run: LAB_BENCH=1 LAB_USER=<lichess user> npx playwright test lab-run
// LAB_IGNORE_LICHESS=1 drops Lichess evals, so the engine analyzes every move.
// The C2 speed grid lived in lab-bench.spec.ts. See commit eb4c434.
test.skip(!process.env.LAB_BENCH, "Set LAB_BENCH=1 to run the engine pool");

// german11 plays blitz and rarely runs Lichess analysis, so the engine does most of the work.
const USER = process.env.LAB_USER ?? "german11";
const IGNORE_LICHESS = !!process.env.LAB_IGNORE_LICHESS;
// Lichess returns 404 to the HeadlessChrome user agent. Send a plain Chrome one.
test.use({
  userAgent:
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
});

async function waitForStatus(page: Page, pattern: RegExp, minutes: number) {
  await expect(page.getByTestId("lab-status")).toHaveText(pattern, { timeout: minutes * 60_000 });
}

async function readReport(page: Page) {
  return JSON.parse((await page.getByTestId("lab-json").textContent()) ?? "{}");
}

test("analyzes one user's games and runs the two-pass experiment", async ({ page }) => {
  test.setTimeout(45 * 60_000);
  await page.goto("/lab");
  await page.getByLabel("Lichess username").fill(USER);
  await page.getByRole("button", { name: "Fetch games" }).click();
  await waitForStatus(page, /^(fetched|fetch failed)/, 2);
  await expect(page.getByTestId("lab-status")).toHaveText(/^fetched/);

  // Cancel once, to check that the pool stops, then run to the end.
  await page.getByRole("button", { name: "Analyze" }).click();
  await waitForStatus(page, /^analyzing [1-9]/, 2);
  await page.getByRole("button", { name: "Cancel" }).click();
  await waitForStatus(page, /^cancelled/, 1);

  if (IGNORE_LICHESS) await page.getByLabel("Ignore Lichess evals").check();
  await page.getByRole("button", { name: "Analyze" }).click();
  try {
    await waitForStatus(page, /^(done|analysis failed)/, 25);
    await expect(page.getByTestId("lab-status")).toHaveText("done: analysis");
    await page.getByRole("button", { name: "Run two-pass experiment" }).click();
    await waitForStatus(page, /^(done: two-pass|two-pass failed)/, 15);
  } finally {
    // Written even when a step fails, so a long run never loses its numbers.
    await mkdir("test-results", { recursive: true });
    await writeFile("test-results/lab-run.json", JSON.stringify(await readReport(page), null, 2));
  }
  await expect(page.getByTestId("lab-status")).toHaveText("done: two-pass");
  const report = await readReport(page);
  // The export holds 50 games. chess-core skips variants and games from a set position.
  expect(report.fetch.games + report.skippedGames).toBe(50);
  expect(report.run.failed).toBe(0);
  expect(report.shallowRuns.map((r: { failed: number }) => r.failed)).toEqual([0, 0]);
  expect(report.passes).toHaveLength(3);
  // 2 shallow limits x 4 thresholds.
  expect(report.twoPass).toHaveLength(8);
});
