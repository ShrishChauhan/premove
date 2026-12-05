import { expect, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// Landing screenshots at phone width. CI uploads test-results/screenshots as an artifact,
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
