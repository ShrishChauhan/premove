import { expect, type Page, test } from "@playwright/test";

// The landing horizon traces once with motion and shows the final frame with reduced motion.
// jsdom cannot evaluate media queries, so this check runs in a browser.
async function firstMark(page: Page) {
  await page.goto("/");
  const mark = page.locator('[data-route="b1"]');
  await expect(mark).toHaveClass(/hz-trace/);
  return mark;
}

test.describe("with motion", () => {
  test.use({ reducedMotion: "no-preference" });

  test("route marks fade in with the trace animation", async ({ page }) => {
    const mark = await firstMark(page);
    await expect(mark).toHaveCSS("animation-name", "hz-in");
  });
});

test.describe("with reduced motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("route marks show the final frame at once", async ({ page }) => {
    const mark = await firstMark(page);
    await expect(mark).toHaveCSS("animation-name", "none");
    await expect(mark).toHaveCSS("opacity", "1");
  });
});
