import { type components, createApiClient } from "@premove/api-client";

import type { Focus } from "@/lib/focus/api";

/** Today's focus offer: two themes, the coach's pick, its reason and the trial arm. */
export type TodayFocus = components["schemas"]["TodayFocus"];

/**
 * Calls `GET /focus/today` from the browser. The first call of a day stores the offer.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The offer, or null when there is none, the user is signed out or the call fails.
 *   The home card then shows nothing. Never throws.
 */
export async function getTodayFocus(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<TodayFocus | null> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.GET("/focus/today");
    return data?.offer ?? null;
  } catch {
    return null;
  }
}

/**
 * Calls `PUT /focus/today` with the theme the user picked, in the choice arm.
 *
 * @param focus - The picked theme, the coach's pick or the other one.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The saved offer, or null when the save failed (a 404, 409 or 422 too). Never throws.
 */
export async function pickTodayFocus(
  focus: Focus,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<TodayFocus | null> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.PUT("/focus/today", { body: { focus } });
    return data?.offer ?? null;
  } catch {
    return null;
  }
}
