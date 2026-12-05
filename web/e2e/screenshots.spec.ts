import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// Landing and report screenshots at phone width. CI uploads test-results/screenshots as an artifact,
// so a reviewer sees the design without a phone.
test.use({ viewport: { width: 390, height: 844 } });
test.beforeEach(({ page }) => emptyExport(page));

const DIR = "test-results/screenshots";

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

test("report at 390 px, empty and with the golden report", async ({ page }) => {
  await page.goto("/report?site=lichess&user=thibault");
  await expect(page.getByRole("button", { name: "Analyze" })).toBeVisible();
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
