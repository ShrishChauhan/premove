import type { Page } from "@playwright/test";

/** The Lichess games export the browser import and the report call. */
export const EXPORT = "https://lichess.org/api/games/user/**";

// Lichess sends this header. The browser blocks the mocked reply without it.
const CORS = { "access-control-allow-origin": "*" };

/**
 * Answers the Lichess export with no games, so a signed-in page open never calls the real
 * Lichess from CI.
 *
 * @param page - The page to route.
 * @returns The export URLs the page asked for.
 */
export async function emptyExport(page: Page): Promise<string[]> {
  const urls: string[] = [];
  await page.route(EXPORT, (route) => {
    urls.push(route.request().url());
    return route.fulfill({ status: 200, headers: CORS, contentType: "application/x-ndjson" });
  });
  return urls;
}
