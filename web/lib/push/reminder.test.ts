import { expect, test, vi } from "vitest";

import { getReminder, type ReminderStatus, setReminder } from "@/lib/push/reminder";

const BASE = "http://api.test";
const ASK: ReminderStatus = { on: true, ask_to_stop: true };

test("getReminder returns the state, or null for 401 and errors", async () => {
  const ok = vi.fn(async () => Response.json(ASK));
  expect(await getReminder(ok, BASE)).toEqual(ASK);
  const out = vi.fn(async () => Response.json({ detail: "Not signed in" }, { status: 401 }));
  expect(await getReminder(out, BASE)).toBeNull();
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await getReminder(down, BASE)).toBeNull();
});

test("setReminder sends the tap and returns the new state", async () => {
  const off = { on: false, ask_to_stop: false };
  const ok = vi.fn(async (request: Request) => {
    expect(request.method).toBe("PUT");
    expect(new URL(request.url).pathname).toBe("/push/reminder");
    expect(await request.json()).toEqual({ choice: "off", source: "fade" });
    return Response.json(off);
  });
  expect(await setReminder({ choice: "off", source: "fade" }, ok as typeof fetch, BASE)).toEqual(
    off,
  );
});

test("setReminder returns null for a refused or failed save", async () => {
  const refused = vi.fn(async () => Response.json({ detail: [] }, { status: 422 }));
  expect(await setReminder({ choice: "keep", source: "control" }, refused, BASE)).toBeNull();
  const down = vi.fn(async () => Promise.reject(new Error("offline")));
  expect(await setReminder({ choice: "on", source: "control" }, down, BASE)).toBeNull();
});
