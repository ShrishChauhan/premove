import { expect, test, vi } from "vitest";

import { getEndCard } from "@/lib/session/end-card";

test("getEndCard returns the body, and null for a 404 or a network failure", async () => {
  const card = { arm: "card", tomorrow: { epd: "4k3/8/8/8/8/8/4P3/4K3 w - -", question: "Q?" } };
  const ok = vi.fn(async (input: RequestInfo | URL) => {
    const url = input instanceof Request ? input.url : String(input);
    expect(new URL(url).pathname).toBe("/sessions/s-1/end-card");
    return Response.json(card);
  });
  expect(await getEndCard("s-1", ok, "http://api.test")).toEqual(card);

  const missing = vi.fn(async () => Response.json({ detail: "No end card" }, { status: 404 }));
  expect(await getEndCard("s-1", missing, "http://api.test")).toBeNull();

  const down = vi.fn(async () => {
    throw new TypeError("offline");
  });
  expect(await getEndCard("s-1", down, "http://api.test")).toBeNull();
});
