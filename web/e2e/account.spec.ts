import { readFile } from "node:fs/promises";

import { expect, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// A signed-in home page imports games. The export is mocked, never the real Lichess.
test.beforeEach(({ page }) => emptyExport(page));

/** Puts one guest record in the `premove` IndexedDB database. Runs in the browser. */
function seedDeviceData(): Promise<void> {
  return new Promise((resolve, reject) => {
    const opening = indexedDB.open("premove", 2);
    opening.onupgradeneeded = () => {
      for (const name of ["reports", "guest"]) opening.result.createObjectStore(name);
    };
    opening.onerror = () => reject(opening.error);
    opening.onsuccess = () => {
      const db = opening.result;
      const tx = db.transaction("guest", "readwrite");
      tx.objectStore("guest").put({ seeded: true }, "current");
      tx.oncomplete = () => {
        db.close();
        resolve();
      };
      tx.onerror = () => reject(tx.error);
    };
  });
}

test("download my data, then delete the account and the device data", async ({ page }) => {
  // Other specs sign in as FakeUser in parallel. This one deletes its own account.
  await page
    .context()
    .addCookies([{ name: "fake_lichess_user", value: "deleteme", url: "http://127.0.0.1:8090" }]);
  await page.goto("/");
  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Lichess" }).click();
  await expect(page.getByText("Signed in as deleteme")).toBeVisible();

  await page.getByRole("link", { name: "Account" }).click();
  await expect(page).toHaveURL("/account");

  const downloading = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download my data" }).click();
  const file = await (await downloading).path();
  const data = JSON.parse(await readFile(file, "utf-8")) as Record<string, unknown>;
  expect(data).toHaveProperty("users");
  expect(data).toHaveProperty("games");
  expect(data).not.toHaveProperty("move_analysis");

  await page.evaluate(seedDeviceData);

  const remove = page.getByRole("button", { name: "Delete my account" });
  await expect(remove).toBeDisabled();
  await page
    .getByRole("checkbox", { name: "I understand this deletes my account and all my data" })
    .check();
  await remove.click();

  await expect(page).toHaveURL("/?deleted=1");
  await expect(page.getByTestId("deleted-notice")).toHaveText(
    "Your account and data were deleted.",
  );
  await expect(page.getByRole("button", { name: "Sign in with Lichess" })).toBeVisible();
  await expect(page.getByText("Signed in as")).toHaveCount(0);
  await expect
    .poll(() =>
      page.evaluate(async () => (await indexedDB.databases()).some((db) => db.name === "premove")),
    )
    .toBe(false);
});

test("a signed-out visit to the account page asks to sign in", async ({ page }) => {
  await page.goto("/account");
  await expect(page.getByText("Sign in to manage your account.")).toBeVisible();
});
