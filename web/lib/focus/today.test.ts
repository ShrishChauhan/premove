import { expect, test, vi } from "vitest";

import { getTodayFocus, pickTodayFocus, type TodayFocus } from "@/lib/focus/today";

const BASE = "http://api.test";
const OFFER: TodayFocus = {
  day: "2026-12-15",
  arm: "choice",
  pick: { kind: "better_move", label: "Find forcing moves" },
  other: { kind: "which_blunder", label: "Spot blunders before you play" },
  reason: "In your last 12 games, a check, capture or promotion was better than your move 5 times.",
  chosen: null,
};

test("getTodayFocus returns the offer, or null for none, 401 and errors", async () => {
  const ok = vi.fn(async () => Response.json({ offer: OFFER }));
  expect(await getTodayFocus(ok, BASE)).toEqual(OFFER);
  const none = vi.fn(async () => Response.json({ offer: null }));
  expect(await getTodayFocus(none, BASE)).toBeNull();
  const out = vi.fn(async () => Response.json({ detail: "Not signed in" }, { status: 401 }));
  expect(await getTodayFocus(out, BASE)).toBeNull();
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await getTodayFocus(down, BASE)).toBeNull();
});

test("pickTodayFocus sends the theme and returns the saved offer", async () => {
  const saved = { ...OFFER, chosen: "which_blunder" };
  const ok = vi.fn(async (request: Request) => {
    expect(request.method).toBe("PUT");
    expect(new URL(request.url).pathname).toBe("/focus/today");
    expect(await request.json()).toEqual({ focus: "which_blunder" });
    return Response.json({ offer: saved });
  });
  expect(await pickTodayFocus("which_blunder", ok as typeof fetch, BASE)).toEqual(saved);
});

test("pickTodayFocus returns null for a refused or failed save", async () => {
  const assigned = vi.fn(async () =>
    Response.json({ detail: "Today's focus is assigned" }, { status: 409 }),
  );
  expect(await pickTodayFocus("better_move", assigned, BASE)).toBeNull();
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await pickTodayFocus("better_move", down, BASE)).toBeNull();
});
