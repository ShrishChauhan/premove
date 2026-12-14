import { expect, test, vi } from "vitest";

import { type GameReceipt, getReceipt } from "@/lib/focus/receipt";

const RECEIPT: GameReceipt = {
  played_at: "2026-12-10T18:00:00Z",
  speed: "blitz",
  color: "white",
  outcome: "held",
  move_number: 14,
  move_uci: "f3d4",
  fen: "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
  text: "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose.",
  sample: "In your last game, it came up once. Held: 1 of 1.",
};

test("getReceipt returns the receipt, or null for none, 401 and errors", async () => {
  const ok = vi.fn(async () => Response.json({ receipt: RECEIPT }));
  expect(await getReceipt(ok, "http://api.test")).toEqual(RECEIPT);
  const none = vi.fn(async () => Response.json({ receipt: null }));
  expect(await getReceipt(none, "http://api.test")).toBeNull();
  const out = vi.fn(async () => Response.json({ detail: "Not signed in" }, { status: 401 }));
  expect(await getReceipt(out, "http://api.test")).toBeNull();
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await getReceipt(down, "http://api.test")).toBeNull();
});
