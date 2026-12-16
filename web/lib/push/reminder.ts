import { type components, createApiClient } from "@premove/api-client";

/** Whether the reminder is on, and whether to offer to stop it (design row D14). */
export type ReminderStatus = components["schemas"]["ReminderStatus"];

/** One tap: the fade ask gives `off` or `keep`, the control gives `off` or `on`. */
export type ReminderChoice = components["schemas"]["ReminderChoiceBody"];

/**
 * Calls `GET /push/reminder` from the browser.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The state, or null when the call fails. Never throws.
 */
export async function getReminder(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<ReminderStatus | null> {
  try {
    const { data } = await createApiClient(baseUrl, fetch).GET("/push/reminder");
    return data ?? null;
  } catch {
    return null;
  }
}

/**
 * Calls `PUT /push/reminder` with one tap.
 *
 * @param choice - The tap and where it came from.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The new state, or null when the save failed. Never throws.
 */
export async function setReminder(
  choice: ReminderChoice,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<ReminderStatus | null> {
  try {
    const { data } = await createApiClient(baseUrl, fetch).PUT("/push/reminder", {
      body: choice,
    });
    return data ?? null;
  } catch {
    return null;
  }
}
