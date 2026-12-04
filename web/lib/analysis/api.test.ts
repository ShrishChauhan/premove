import { describe, expect, it } from "vitest";

import { fetchPending, uploadAnalysis } from "@/lib/analysis/api";
import { UPLOAD_SEARCH } from "@/lib/analysis/upload-body";

const BASE = "http://api.test";
const GAME = {
  id: "g1",
  color: "white",
  played_at: "2026-11-22T10:00:00Z",
  provider: "lichess",
  export: "{}",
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

describe("fetchPending", () => {
  it("returns the games and asks for the given count", async () => {
    const { fetch, requests } = answer(200, [GAME]);

    expect(await fetchPending(10, {}, fetch, BASE)).toEqual({ ok: true, games: [GAME] });
    expect(requests[0]!.url).toBe(`${BASE}/games/pending?limit=10`);
  });

  it.each([
    [401, "signed-out"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await fetchPending(10, {}, answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    const fetch = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof globalThis.fetch;
    expect(await fetchPending(10, {}, fetch, BASE)).toBe("error");
  });
});

describe("uploadAnalysis", () => {
  const body = { search: UPLOAD_SEARCH, moves: [] };

  it("posts the body to the game's analysis route", async () => {
    const { fetch, requests } = answer(201, { game_id: "g1", stored: true, moves: 0 });

    expect(await uploadAnalysis("g1", body, {}, fetch, BASE)).toBe("stored");
    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/games/g1/analysis`);
    expect(await requests[0]!.json()).toEqual(body);
  });

  it.each([
    [200, "stored"],
    [401, "signed-out"],
    [404, "skipped"],
    [409, "skipped"],
    [422, "skipped"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    const reply = status < 300 ? { game_id: "g1", stored: false, moves: 0 } : { detail: "x" };
    expect(await uploadAnalysis("g1", body, {}, answer(status, reply).fetch, BASE)).toBe(expected);
  });
});
