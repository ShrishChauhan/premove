import { type components, createApiClient } from "@premove/api-client";

/** The answer of `GET /sessions/week`: hops this week, the target, weeks kept, the fresh start. */
export type WeekRhythm = components["schemas"]["WeekRhythm"];

/** The week, or why there is none. `setup` means the user has not finished setup (409). */
export type WeekResult = { ok: true; week: WeekRhythm } | "signed-out" | "setup" | "error";

/**
 * The knight's weekly tour on a 3 by 3 board, from a1. Each step is a knight move, and the
 * last square leads back to a1. The centre square b2 is out of reach. Same order as the
 * design file "Premove Design System v1".
 */
export const RING = ["a1", "b3", "c1", "a2", "c3", "b1", "a3", "c2"] as const;

/** One square of the 3 by 3 journey board. */
export type JourneySquare = (typeof RING)[number];

/** Where the knight stands after some hops, which squares are lit, and where it came from. */
export type Journey = {
  knight: JourneySquare;
  lit: JourneySquare[];
  next: JourneySquare;
  from: JourneySquare | null;
};

function at(index: number): JourneySquare {
  return RING[index % RING.length] ?? "a1";
}

/**
 * The journey after `hops` sessions this week. Each hop lights the square the knight lands
 * on. Past 8 hops the knight goes round again, with every square lit.
 *
 * @param hops - Completed sessions this week.
 */
export function journey(hops: number): Journey {
  const lit = new Set<JourneySquare>();
  for (let i = 1; i <= Math.min(hops, RING.length); i++) lit.add(at(i));
  return {
    knight: at(hops),
    lit: [...lit],
    next: at(hops + 1),
    from: hops > 0 ? at(hops - 1) : null,
  };
}

/**
 * Calls `GET /sessions/week` from the browser. The browser sends the session cookie.
 *
 * @param fetch - Replaces the global fetch, for example in tests.
 * @param baseUrl - API base URL. The `/api` rewrite by default.
 * @returns The week, `"signed-out"` for a 401, `"setup"` for a 409, or `"error"`. Never throws.
 */
export async function getWeek(
  fetch?: typeof globalThis.fetch,
  baseUrl = "/api",
): Promise<WeekResult> {
  const client = createApiClient(baseUrl, fetch);
  try {
    const { data, response } = await client.GET("/sessions/week");
    if (data) return { ok: true, week: data };
    if (response.status === 401) return "signed-out";
    return response.status === 409 ? "setup" : "error";
  } catch {
    return "error";
  }
}
