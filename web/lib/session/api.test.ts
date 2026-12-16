import { describe, expect, it } from "vitest";

import { completeSession, fetchToday, saveAttempt, startSession } from "@/lib/session/api";

const BASE = "http://api.test";
const SESSION_ID = "0b6f7a52-6d0e-4a4c-9a37-2f6d1d1c0a01";
const ITEM_ID = "5d2c1e3f-8a7b-4c6d-9e0f-1a2b3c4d5e6f";
const TODAY = { status: "empty", session_id: null, day: "2026-11-26", items: [] };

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

describe("fetchToday", () => {
  it("returns today's session", async () => {
    const { fetch, requests } = answer(200, TODAY);

    expect(await fetchToday(fetch, BASE)).toEqual({ ok: true, session: TODAY });
    expect(requests[0]!.method).toBe("GET");
    expect(requests[0]!.url).toBe(`${BASE}/sessions/today`);
  });

  it.each([
    [401, "signed-out"],
    [409, "setup"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await fetchToday(answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    expect(await fetchToday(failing, BASE)).toBe("error");
  });
});

describe("session posts", () => {
  const body = {
    item_id: ITEM_ID,
    correct: true,
    hints_used: 0,
    skipped: false,
    time_ms: 900,
    refutations: 0,
    punishments_found: 0,
  };

  it("starts the session", async () => {
    const { fetch, requests } = answer(200, {});

    expect(await startSession(SESSION_ID, fetch, BASE)).toBe("ok");
    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/sessions/${SESSION_ID}/start`);
  });

  it("saves an attempt with its body", async () => {
    const { fetch, requests } = answer(201, {});

    expect(await saveAttempt(SESSION_ID, body, fetch, BASE)).toBe("ok");
    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/sessions/${SESSION_ID}/attempts`);
    expect(await requests[0]!.json()).toEqual(body);
  });

  it("completes the session", async () => {
    const { fetch, requests } = answer(200, {});

    expect(await completeSession(SESSION_ID, fetch, BASE)).toBe("ok");
    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/sessions/${SESSION_ID}/complete`);
  });

  it.each([
    [200, "ok"],
    [201, "ok"],
    [401, "signed-out"],
    [404, "refused"],
    [409, "refused"],
    [422, "refused"],
    [500, "error"],
    [503, "error"],
  ])("maps status %i to %s for every post", async (status, expected) => {
    expect(await startSession(SESSION_ID, answer(status).fetch, BASE)).toBe(expected);
    expect(await saveAttempt(SESSION_ID, body, answer(status).fetch, BASE)).toBe(expected);
    expect(await completeSession(SESSION_ID, answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    expect(await startSession(SESSION_ID, failing, BASE)).toBe("error");
    expect(await saveAttempt(SESSION_ID, body, failing, BASE)).toBe("error");
    expect(await completeSession(SESSION_ID, failing, BASE)).toBe("error");
  });
});
