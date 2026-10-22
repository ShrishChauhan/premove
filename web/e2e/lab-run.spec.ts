import { mkdir, writeFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

// Engine pool run with two-pass (C4c). It takes minutes, so `npm run e2e` and CI skip it.
// Run: LAB_BENCH=1 LAB_USER=<lichess user> npx playwright test lab-run
// LAB_IGNORE_LICHESS=1 drops Lichess evals, so the engine analyzes every move.
// LAB_ONE_PASS=1 turns two-pass off.
// LAB_NO_LINES=1 turns off the line search on Lichess moves (C7a).
// LAB_COMPARE=1 runs one pass, then two-pass, and writes the criticality check (C5).
// LAB_NOISE=1 runs one pass, one pass in reverse game order, then two-pass. It writes the
// noise floor and the card rates of each run (C6).
// The C2 speed grid is in commit eb4c434. The C4b two-pass experiment is in commit 2fedbee.
test.skip(!process.env.LAB_BENCH, "Set LAB_BENCH=1 to run the engine pool");

// german11 plays blitz and rarely runs Lichess analysis, so the engine does most of the work.
const USER = process.env.LAB_USER ?? "german11";
const IGNORE_LICHESS = !!process.env.LAB_IGNORE_LICHESS;
const ONE_PASS = !!process.env.LAB_ONE_PASS;
const NO_LINES = !!process.env.LAB_NO_LINES;
const NOISE = !!process.env.LAB_NOISE;
const COMPARE = !!process.env.LAB_COMPARE || NOISE;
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

test("analyzes one user's games with the engine pool", async ({ page }) => {
  // The noise mode runs three analyses.
  test.setTimeout((NOISE ? 60 : 30) * 60_000);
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
  if (NO_LINES) await page.getByLabel("Lines on Lichess moves").uncheck();
  if (ONE_PASS || COMPARE) await page.getByLabel("Two-pass").uncheck();
  if (COMPARE) {
    // The one-pass run keeps its full lines in the page for the two-pass run to compare.
    await page.getByRole("button", { name: "Analyze" }).click();
    await waitForStatus(page, /^(done|analysis failed)/, 25);
    if (NOISE) {
      // A different job order gives the engines a different hash state on purpose.
      await page.getByLabel("Reverse game order").check();
      await page.getByRole("button", { name: "Analyze" }).click();
      await waitForStatus(page, /^(done|analysis failed)/, 25);
      await page.getByLabel("Reverse game order").uncheck();
    }
    await page.getByLabel("Two-pass").check();
  }
  await page.getByRole("button", { name: "Analyze" }).click();
  try {
    await waitForStatus(page, /^(done|analysis failed)/, 25);
  } finally {
    // Written even when a step fails, so a long run never loses its numbers.
    await mkdir("test-results", { recursive: true });
    await writeFile("test-results/lab-run.json", JSON.stringify(await readReport(page), null, 2));
  }
  await expect(page.getByTestId("lab-status")).toHaveText("done: analysis");
  const report = await readReport(page);
  // The export holds 50 games. chess-core skips variants and games from a set position.
  expect(report.fetch.games + report.skippedGames).toBe(50);
  expect(report.run.failed).toBe(0);
  if (COMPARE) {
    await writeFile(
      "test-results/lab-critical.json",
      JSON.stringify(report.run.criticality, null, 2),
    );
    expect(report.run.criticality.compared).toBeGreaterThan(0);
  }
  if (NOISE) {
    await writeFile("test-results/lab-noise.json", JSON.stringify(report.run.noise, null, 2));
    expect(report.run.noise.floorAll.compared).toBeGreaterThan(0);
    expect(report.run.noise.depthShallow.compared).toBeGreaterThan(0);
  }
  if (ONE_PASS) {
    expect(report.run.twoPass).toBeNull();
    expect(report.run.flaggedShare).toBe(1);
  } else {
    expect(report.run.flaggedShare).toBeGreaterThan(0);
    expect(report.run.flaggedShare).toBeLessThan(1);
  }
});
