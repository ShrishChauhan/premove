import { describe, expect, it } from "vitest";

import { fetchImportPlan, uploadLines } from "@/lib/import/api";

const BASE = "http://api.test";
const PLAN = { username: "alice", since_ms: 1764547200000, max: 200 };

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

const offline = (async () => {
  throw new TypeError("Failed to fetch");
}) as typeof globalThis.fetch;

describe("fetchImportPlan", () => {
  it("returns the plan from GET /games/import", async () => {
    const { fetch, requests } = answer(200, PLAN);

    expect(await fetchImportPlan({}, fetch, BASE)).toEqual({ ok: true, plan: PLAN });
    expect(requests[0]!.method).toBe("GET");
    expect(requests[0]!.url).toBe(`${BASE}/games/import`);
  });

  it.each([
    [401, "signed-out"],
    [404, "skip"],
    [429, "skip"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await fetchImportPlan({}, answer(status, { detail: "x" }).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    expect(await fetchImportPlan({}, offline, BASE)).toBe("error");
  });

  it("rethrows an abort", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetch = (async () => {
      throw new DOMException("aborted", "AbortError");
    }) as typeof globalThis.fetch;
    await expect(fetchImportPlan({ signal: controller.signal }, fetch, BASE)).rejects.toThrow();
  });
});

describe("uploadLines", () => {
  it("posts the lines to /games/import", async () => {
    const { fetch, requests } = answer(201, { new_games: 1, skipped: 0 });

    expect(await uploadLines(['{"id":"a"}'], {}, fetch, BASE)).toEqual({
      ok: true,
      newGames: 1,
    });
    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/games/import`);
    expect(await requests[0]!.json()).toEqual({ lines: ['{"id":"a"}'] });
  });

  it.each([
    [401, "signed-out"],
    [404, "skip"],
    [429, "skip"],
    [422, "error"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await uploadLines([], {}, answer(status, { detail: "x" }).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    expect(await uploadLines([], {}, offline, BASE)).toBe("error");
  });
});

describe("Chess.com site", () => {
  it("asks GET /games/import/chesscom for the plan", async () => {
    const { fetch, requests } = answer(200, PLAN);

    expect(await fetchImportPlan({ site: "chesscom" }, fetch, BASE)).toEqual({
      ok: true,
      plan: PLAN,
    });
    expect(requests[0]!.url).toBe(`${BASE}/games/import/chesscom`);
  });

  it("maps a 429 plan to skip", async () => {
    const { fetch } = answer(429, { detail: "x" });

    expect(await fetchImportPlan({ site: "chesscom" }, fetch, BASE)).toBe("skip");
  });

  it("posts the lines to /games/import/chesscom", async () => {
    const { fetch, requests } = answer(201, { new_games: 2, skipped: 0 });

    expect(await uploadLines(["a", "b"], { site: "chesscom" }, fetch, BASE)).toEqual({
      ok: true,
      newGames: 2,
    });
    expect(requests[0]!.method).toBe("POST");
    expect(requests[0]!.url).toBe(`${BASE}/games/import/chesscom`);
    expect(await requests[0]!.json()).toEqual({ lines: ["a", "b"] });
  });
});
