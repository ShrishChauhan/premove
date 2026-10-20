import { expect, test } from "@playwright/test";

test("status page shows the API and Postgres are up", async ({ page }) => {
  await page.goto("/status");

  await expect(page.getByText("API: ok, Postgres: up")).toBeVisible();
});
