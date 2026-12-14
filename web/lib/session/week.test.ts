import { expect, test, vi } from "vitest";

import { getWeek, journey, RING } from "@/lib/session/week";

function isKnightMove(from: string, to: string): boolean {
  const files = Math.abs(from.charCodeAt(0) - to.charCodeAt(0));
  const ranks = Math.abs(Number(from.charAt(1)) - Number(to.charAt(1)));
  return (files === 1 && ranks === 2) || (files === 2 && ranks === 1);
}

test("the ring is a closed knight tour of the 8 outer squares", () => {
  expect(new Set(RING).size).toBe(8);
  expect(RING).not.toContain("b2");
  RING.forEach((square, i) => {
    expect(isKnightMove(square, RING[(i + 1) % RING.length] ?? "")).toBe(true);
  });
});

test("a new week puts the knight on a1 with nothing lit", () => {
  expect(journey(0)).toEqual({ knight: "a1", lit: [], next: "b3", from: null });
});

test("each hop lights one square and moves the knight on", () => {
  expect(journey(2)).toEqual({ knight: "c1", lit: ["b3", "c1"], next: "a2", from: "b3" });
});

test("hops past the ring wrap back to a1 with every square lit", () => {
  const full = journey(8);
  expect(full.knight).toBe("a1");
  expect([...full.lit].sort()).toEqual([...RING].sort());
  expect(journey(9).knight).toBe("b3");
});

test("getWeek maps 409 to setup and a body to ok", async () => {
  const week = {
    week_start: "2026-11-23",
    hops: 1,
    target: 4,
    weeks_kept: 0,
    fresh_start: false,
    solved: 0,
  };
  const ok = vi.fn(async () => Response.json(week));
  expect(await getWeek(ok, "http://api.test")).toEqual({ ok: true, week });
  const setup = vi.fn(async () => Response.json({ detail: "Setup not done" }, { status: 409 }));
  expect(await getWeek(setup, "http://api.test")).toBe("setup");
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await getWeek(down, "http://api.test")).toBe("error");
});
