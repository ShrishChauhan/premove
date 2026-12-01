import { describe, expect, it } from "vitest";

import { formatDay, getCheckIn, getFocus, saveFocus } from "@/lib/focus/api";

const BASE = "http://api.test";
const STATUS = {
  due: false,
  active: { kind: "conversion", label: "Convert winning positions", ends_on: "2026-12-08" },
};
const ANSWER = {
  state: "ask",
  propose_text: [],
  ask_text: ["What should we work on this week?"],
  proposals: [],
  choices: [{ kind: "conversion", label: "Convert winning positions" }],
  due: true,
  active: null,
  games: 3,
};
const SAVED = {
  kind: "conversion",
  label: "Convert winning positions",
  source: "proposed",
  starts_on: "2026-12-01",
  ends_on: "2026-12-07",
  confirm: "Focus set: Convert winning positions, until Mon Dec 7.",
};

// A fake fetch that answers with one status and body, and records the request.
function answer(status: number, body: unknown = null) {
  const requests: Request[] = [];
  const fetch = async (input: Request) => {
    requests.push(input);
    return new Response(body === null ? null : JSON.stringify(body), {
      status,
      headers: { "content-type": "application/json" },
    });
  };
  return { fetch: fetch as typeof globalThis.fetch, requests };
}

const failing = (async () => {
  throw new TypeError("Failed to fetch");
}) as typeof globalThis.fetch;

describe("getFocus", () => {
  it("returns the status", async () => {
    const { fetch, requests } = answer(200, STATUS);

    expect(await getFocus(fetch, BASE)).toEqual({ ok: true, status: STATUS });
    expect(requests[0]!.method).toBe("GET");
    expect(requests[0]!.url).toBe(`${BASE}/focus`);
  });

  it.each([
    [401, "signed-out"],
    [409, "setup"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await getFocus(answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    expect(await getFocus(failing, BASE)).toBe("error");
  });
});

describe("getCheckIn", () => {
  it("returns the answer", async () => {
    const { fetch, requests } = answer(200, ANSWER);

    expect(await getCheckIn(fetch, BASE)).toEqual({ ok: true, answer: ANSWER });
    expect(requests[0]!.method).toBe("GET");
    expect(requests[0]!.url).toBe(`${BASE}/focus/check-in`);
  });

  it.each([
    [401, "signed-out"],
    [409, "setup"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await getCheckIn(answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    expect(await getCheckIn(failing, BASE)).toBe("error");
  });
});

describe("saveFocus", () => {
  it("sends PUT /focus with the kind", async () => {
    const { fetch, requests } = answer(201, SAVED);

    expect(await saveFocus("conversion", fetch, BASE)).toEqual({ ok: true, saved: SAVED });
    expect(requests[0]!.method).toBe("PUT");
    expect(requests[0]!.url).toBe(`${BASE}/focus`);
    expect(await requests[0]!.json()).toEqual({ focus: "conversion" });
  });

  it("reads a 200 repeat like a new save", async () => {
    expect(await saveFocus("conversion", answer(200, SAVED).fetch, BASE)).toEqual({
      ok: true,
      saved: SAVED,
    });
  });

  it.each([
    [401, "signed-out"],
    [409, "setup"],
    [422, "error"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await saveFocus("conversion", answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    expect(await saveFocus("conversion", failing, BASE)).toBe("error");
  });
});

describe("formatDay", () => {
  it.each([
    ["2026-12-08", "Tue Dec 8"],
    ["2026-12-14", "Mon Dec 14"],
    ["2027-01-01", "Fri Jan 1"],
  ])("formats %s as %s", (iso, expected) => {
    expect(formatDay(iso)).toBe(expected);
  });
});
