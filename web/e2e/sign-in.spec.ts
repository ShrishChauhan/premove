import { expect, test } from "@playwright/test";

import { emptyExport } from "./lichess-export";

// A signed-in home page imports games. The export is mocked, never the real Lichess.
test.beforeEach(({ page }) => emptyExport(page));

// Lichess sign-in against the fake Lichess in fake-lichess.mjs. The API, the web
// app and the fake run as Playwright web servers. The cookie crosses the /api rewrite.
test("sign in with Lichess, see the username, sign out", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Premove is for players 18 and older.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign in with Lichess" })).toBeDisabled();

  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Lichess" }).click();

  await expect(page.getByText("Signed in as FakeUser")).toBeVisible();
  await expect(page.getByRole("link", { name: "Today's session" })).toBeVisible();
  await expect(page).toHaveURL("/");
  // A Lichess user has a games site, so home shows no Chess.com prompt.
  await expect(page.getByTestId("link-chesscom")).toHaveCount(0);

  await page.getByRole("button", { name: "Sign out" }).click();

  await expect(page.getByRole("button", { name: "Sign in with Lichess" })).toBeVisible();
  await expect(page.getByText("Signed in as")).toHaveCount(0);
});

test("a cancelled sign-in shows an error", async ({ page }) => {
  // The fake Lichess answers like a user who pressed Cancel.
  await page.goto("/");
  await page
    .context()
    .addCookies([{ name: "fake_lichess_deny", value: "1", url: "http://127.0.0.1:8090" }]);

  await page.getByRole("checkbox", { name: "I am 18 or older" }).check();
  await page.getByRole("button", { name: "Sign in with Lichess" }).click();

  await expect(page.getByTestId("signin-error")).toHaveText("Sign-in failed. Try again.");
  await expect(page.getByRole("button", { name: "Sign in with Lichess" })).toBeVisible();
});

test("a start without the 18+ tick asks for it", async ({ page }) => {
  // A crafted link skips the form. The API sends the browser home instead of to Lichess.
  await page.goto("/api/auth/lichess/start");

  await expect(page).toHaveURL("/?signin=age");
  await expect(page.getByTestId("signin-age")).toHaveText(
    "Confirm you are 18 or older to sign in.",
  );
});

test("Google sign-in without Google values says it is not set up", async ({ page }) => {
  // E2E runs with a fake Google client, so open the page the API redirects to.
  // test_google_oauth.py covers that redirect.
  await page.goto("/");
  await expect(page.getByText("Use the same button each time.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign in with Google" })).toBeDisabled();

  await page.goto("/?signin=unavailable");
  await expect(page.getByTestId("signin-unavailable")).toHaveText(
    "Google sign-in is not set up yet.",
  );
});
