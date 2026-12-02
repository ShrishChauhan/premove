import { expect, type Page, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// A signed-in home page imports games. The export is mocked, never the real Lichess.
test.beforeEach(({ page }) => emptyExport(page));

type Values = { cue: string; minutes: number; days: number; timezone: string };

async function save(page: Page, values: Values) {
  // Save is enabled only after hydration. Filling earlier can lose the typed values.
  await expect(page.getByRole("button", { name: "Save" })).toBeEnabled();
  await page.getByLabel("Reminder time").fill(values.cue);
  await page.getByRole("radio", { name: `${values.minutes} minutes` }).check();
  await page.getByRole("radio", { name: `${values.days} days` }).check();
  await page.getByLabel("Timezone").selectOption(values.timezone);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("setup-status")).toHaveText("Saved");
}

async function expectShown(page: Page, values: Values) {
  await expect(page.getByLabel("Reminder time")).toHaveValue(values.cue);
  await expect(page.getByRole("radio", { name: `${values.minutes} minutes` })).toBeChecked();
  await expect(page.getByRole("radio", { name: `${values.days} days` })).toBeChecked();
  await expect(page.getByLabel("Timezone")).toHaveValue(values.timezone);
}

// The fake Lichess always signs in FakeUser, so a reused local database may already
// hold a row. Two saves with different values prove each one survives a reload.
test("training settings survive a reload", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Lichess" }).click();
  await page.getByRole("link", { name: "Training settings" }).click();
  await expect(page).toHaveURL("/setup");

  const first = { cue: "07:30", minutes: 5, days: 3, timezone: "America/New_York" };
  await save(page, first);
  await page.reload();
  await expectShown(page, first);

  const second = { cue: "21:15", minutes: 10, days: 5, timezone: "Europe/Berlin" };
  await save(page, second);
  await page.reload();
  await expectShown(page, second);
});

test("a signed-out visit to setup offers sign-in", async ({ page }) => {
  await page.goto("/setup");

  await expect(page.getByText("Sign in to set up training.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign in with Lichess" })).toBeVisible();
});
