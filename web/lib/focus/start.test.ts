import { expect, test, vi } from "vitest";

import { getStart, type ThinStart } from "@/lib/focus/start";

const START: ThinStart = {
  games: 2,
  left: 3,
  bar: "3 more games and they lead every session.",
  moment: null,
};

test("getStart returns the start, or null for none, 401 and errors", async () => {
  const ok = vi.fn(async () => Response.json({ start: START }));
  expect(await getStart(ok, "http://api.test")).toEqual(START);
  const none = vi.fn(async () => Response.json({ start: null }));
  expect(await getStart(none, "http://api.test")).toBeNull();
  const out = vi.fn(async () => Response.json({ detail: "Not signed in" }, { status: 401 }));
  expect(await getStart(out, "http://api.test")).toBeNull();
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await getStart(down, "http://api.test")).toBeNull();
});
