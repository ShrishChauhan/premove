import { expect, test, vi } from "vitest";

import { getColumn, type MondayColumn } from "@/lib/focus/column";

const COLUMN: MondayColumn = {
  kind: "quiet",
  title: "One you held",
  played_at: "2026-11-20T18:00:00Z",
  speed: "blitz",
  color: "white",
  move_number: 14,
  move_uci: "f3d4",
  fen: "4k3/8/8/8/3Np3/8/8/4K3 b - - 1 1",
  paragraph: "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose.",
  watch: "One idea to watch: when they move, ask what it attacks.",
};

test("getColumn returns the column, or null for none, 401 and errors", async () => {
  const ok = vi.fn(async () => Response.json({ column: COLUMN }));
  expect(await getColumn(ok, "http://api.test")).toEqual(COLUMN);
  const none = vi.fn(async () => Response.json({ column: null }));
  expect(await getColumn(none, "http://api.test")).toBeNull();
  const out = vi.fn(async () => Response.json({ detail: "Not signed in" }, { status: 401 }));
  expect(await getColumn(out, "http://api.test")).toBeNull();
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await getColumn(down, "http://api.test")).toBeNull();
});
