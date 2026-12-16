import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /sessions/calibration` (design row D20). */
export type Calibration = components["schemas"]["Calibration"];

/** Answers with a confidence before the line shows. */
export const MIN_ANSWERS = 20;

/**
 * The calibration line: how often a sure answer was right.
 *
 * @param c - The user's counts.
 * @returns The line, or null under 20 answers or with no sure answer.
 */
export function calibrationLine(c: Calibration): string | null {
  if (c.answers < MIN_ANSWERS || c.sure === 0) return null;
  const times = c.sure === 1 ? "time" : "times";
  return `When you were sure, you were right ${c.sure_right} of ${c.sure} ${times}.`;
}

/**
 * Calls `GET /sessions/calibration` from the browser. The browser sends the cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The counts, or null for any failure. Never throws.
 */
export async function getCalibration(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<Calibration | null> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data } = await client.GET("/sessions/calibration");
    return data ?? null;
  } catch {
    return null;
  }
}
