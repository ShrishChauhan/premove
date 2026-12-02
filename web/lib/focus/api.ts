import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /focus/check-in`: the status plus both check-in turns. */
export type CheckInAnswer = components["schemas"]["CheckInAnswer"];

/** The answer of `GET /focus`: `due`, or the active focus. */
export type FocusStatus = components["schemas"]["FocusStatus"];

/** The answer of `PUT /focus`: the agreed focus and the confirm line. */
export type FocusSaved = components["schemas"]["FocusSaved"];

/** One of the four focus kinds. */
export type Focus = components["schemas"]["Focus"];

/** Why a focus call has no answer. `setup` means the user has not finished setup (409). */
export type FocusFailure = "signed-out" | "setup" | "error";

/** The focus status, or why there is none. */
export type StatusResult = { ok: true; status: FocusStatus } | FocusFailure;

/** The check-in turns, or why there are none. */
export type CheckInResult = { ok: true; answer: CheckInAnswer } | FocusFailure;

/** The saved focus, or why the save failed. */
export type SaveResult = { ok: true; saved: FocusSaved } | FocusFailure;

function failure(status: number): FocusFailure {
  if (status === 401) return "signed-out";
  return status === 409 ? "setup" : "error";
}

/**
 * Calls `GET /focus` from the browser. The browser sends the session cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The status, `"signed-out"` for a 401, `"setup"` for a 409, or `"error"`. Never throws.
 */
export async function getFocus(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<StatusResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/focus");
    return data ? { ok: true, status: data } : failure(response.status);
  } catch {
    return "error";
  }
}

/**
 * Calls `GET /focus/check-in` from the browser.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The turns, `"signed-out"` for a 401, `"setup"` for a 409, or `"error"`. Never throws.
 */
export async function getCheckIn(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<CheckInResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/focus/check-in");
    return data ? { ok: true, answer: data } : failure(response.status);
  } catch {
    return "error";
  }
}

/**
 * Calls `PUT /focus` with the agreed kind. A new save (201) and a repeat of the active kind
 * (200) both return the saved focus.
 *
 * @param focus - The kind the user agreed to.
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The saved focus, `"signed-out"`, `"setup"`, or `"error"` (a 422 too). Never throws.
 */
export async function saveFocus(
  focus: Focus,
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<SaveResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.PUT("/focus", { body: { focus } });
    return data ? { ok: true, saved: data } : failure(response.status);
  } catch {
    return "error";
  }
}

const DAY = new Intl.DateTimeFormat("en-US", {
  weekday: "short",
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});

/**
 * Formats an ISO date the way the server's confirm line does.
 *
 * @param iso - A date such as `"2026-12-08"`.
 * @returns The day such as `"Tue Dec 8"`. The date is read as UTC, so the day never shifts.
 */
export function formatDay(iso: string): string {
  const parts = Object.fromEntries(
    DAY.formatToParts(new Date(`${iso}T00:00:00Z`)).map((part) => [part.type, part.value]),
  );
  return `${parts.weekday} ${parts.month} ${parts.day}`;
}
