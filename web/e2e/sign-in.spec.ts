import { expect, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// A signed-in home page imports games. The export is mocked, never the real Lichess.
test.beforeEach(({ page }) => emptyExport(page));

// Lichess sign-in against the fake Lichess in fake-lichess.mjs. The API, the web
// app and the fake run as Playwright web servers. The cookie crosses the /api rewrite.
test("sign in with Lichess, see the username, sign out", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("link", { name: "Sign in with Lichess" }).click();

  await expect(page.getByText("Signed in as FakeUser")).toBeVisible();
  await expect(page.getByRole("link", { name: "Today's session" })).toBeVisible();
  await expect(page).toHaveURL("/");

  await page.getByRole("button", { name: "Sign out" }).click();

  await expect(page.getByRole("link", { name: "Sign in with Lichess" })).toBeVisible();
  await expect(page.getByText("Signed in as")).toHaveCount(0);
});

test("a cancelled sign-in shows an error", async ({ page }) => {
  // The fake Lichess answers like a user who pressed Cancel.
  await page.goto("/");
  await page
    .context()
    .addCookies([{ name: "fake_lichess_deny", value: "1", url: "http://127.0.0.1:8090" }]);

  await page.getByRole("link", { name: "Sign in with Lichess" }).click();

  await expect(page.getByTestId("signin-error")).toHaveText("Sign-in failed. Try again.");
  await expect(page.getByRole("link", { name: "Sign in with Lichess" })).toBeVisible();
});
