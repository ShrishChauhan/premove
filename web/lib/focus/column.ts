import { type components, createApiClient } from "@premove/api-client";

/** The user's Monday column (design row D25). */
export type MondayColumn = components["schemas"]["MondayColumn"];

/**
 * Calls `GET /focus/column` from the browser. The browser sends the session cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The column, or null on other days, with no held moment, signed out or when the
 *   call fails. The home card then shows nothing. Never throws.
 */
export async function getColumn(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<MondayColumn | null> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.GET("/focus/column");
    return data?.column ?? null;
  } catch {
    return null;
  }
}
