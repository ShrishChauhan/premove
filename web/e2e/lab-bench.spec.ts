import { execFile } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { promisify } from "node:util";

import { expect, type Page, test } from "@playwright/test";

// Engine bench for session C2 (ADR 0011). It takes many minutes, so `npm run e2e` and CI skip it.
// Run: LAB_BENCH=1 npx playwright test lab-bench
// Options: LAB_USERS=a,b (the last user is benchmarked), LAB_FULL=1 (full build, after
// `npm run engine:copy -- --full`), LAB_THROTTLE=4 (CPU slowdown for the second lite grid).
test.skip(!process.env.LAB_BENCH, "Set LAB_BENCH=1 to run the engine bench");

const USERS = (process.env.LAB_USERS ?? "DrNykterstein,thibault").split(",");
const THROTTLE = Number(process.env.LAB_THROTTLE ?? 4);
const run = promisify(execFile);

// Engine workers run inside the headless browser processes. Their summed memory, minus the
// baseline before any engine starts, is the engine memory. This counts wasm memory, which
// performance.memory in the page cannot see.
async function browserBytes(): Promise<number> {
  if (process.platform === "win32") {
    const { stdout } = await run("powershell", [
      "-NoProfile",
      "-Command",
      "(Get-Process chrome-headless-shell -ErrorAction SilentlyContinue | Measure-Object WorkingSet64 -Sum).Sum",
    ]);
    return Number(stdout.trim()) || 0;
  }
  const { stdout } = await run("ps", ["-A", "-o", "rss=,comm="]);
  return stdout
    .split("\n")
    .filter((line) => line.includes("headless"))
    .reduce((sum, line) => sum + Number(line.trim().split(/\s+/)[0]) * 1024, 0);
}

async function waitForStatus(page: Page, pattern: RegExp, minutes: number) {
  await expect(page.getByTestId("lab-status")).toHaveText(pattern, { timeout: minutes * 60_000 });
}

test("benchmarks engine builds on one user's games", async ({ page }) => {
  test.setTimeout(120 * 60_000);
  await page.goto("/lab");

  const fetches: unknown[] = [];
  for (const user of USERS) {
    await page.getByLabel("Lichess username").fill(user);
    await page.getByRole("button", { name: "Fetch games" }).click();
    await waitForStatus(page, /^(fetched|fetch failed)/, 2);
    fetches.push(JSON.parse((await page.getByTestId("lab-json").textContent()) ?? "{}").fetch);
  }
  await expect(page.getByTestId("lab-status")).toHaveText(/^fetched/);

  const baseline = await browserBytes();
  const samples: { at: number; bytes: number }[] = [];
  let sampling = true;
  const sampler = (async () => {
    while (sampling) {
      // A failed sample is skipped. PowerShell can fail when memory runs low.
      const bytes = await browserBytes().catch(() => undefined);
      if (bytes !== undefined) samples.push({ at: Date.now(), bytes });
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
  })();

  let unthrottledRuns = Infinity;
  try {
    await page.getByRole("button", { name: "Run quality reference" }).click();
    await waitForStatus(page, /^done: reference/, 20);

    if (process.env.LAB_FULL) await page.getByLabel(/full build/).check();
    await page.getByRole("button", { name: "Run speed grid" }).click();
    await waitForStatus(page, /^done: grid/, 60);
    unthrottledRuns = JSON.parse((await page.getByTestId("lab-json").textContent()) ?? "{}").runs
      .length;

    // The slow-phone estimate: lite build only, with the CPU slowed down.
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: THROTTLE });
    await page.getByLabel(/full build/).uncheck();
    await page.getByRole("button", { name: "Run speed grid" }).click();
    await waitForStatus(page, /^running/, 1);
    await waitForStatus(page, /^done: grid/, 60);
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 1 });
  } finally {
    sampling = false;
    await sampler;
    // Written even when a step fails, so a long run never loses its numbers.
    await writeReport(page, fetches, baseline, samples, unthrottledRuns);
  }
});

async function writeReport(
  page: Page,
  fetches: unknown[],
  baseline: number,
  samples: { at: number; bytes: number }[],
  unthrottledRuns: number,
) {
  const report = JSON.parse((await page.getByTestId("lab-json").textContent()) ?? "{}");
  report.fetches = fetches;
  report.memoryBaselineMb = baseline / 2 ** 20;
  report.runs = report.runs.map((row: { startedAt: number; endedAt: number }, index: number) => {
    const inRun = samples.filter((s) => s.at >= row.startedAt && s.at <= row.endedAt);
    const peak = Math.max(baseline, ...inRun.map((s) => s.bytes));
    return {
      ...row,
      cpuThrottle: index < unthrottledRuns ? 1 : THROTTLE,
      peakEngineMemoryMb: (peak - baseline) / 2 ** 20,
    };
  });
  await mkdir("test-results", { recursive: true });
  await writeFile("test-results/lab-bench.json", JSON.stringify(report, null, 2));
}
