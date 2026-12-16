import { describe, expect, it } from "vitest";

import { getCollection } from "@/lib/concepts/api";

const BASE = "http://api.test";
const COLLECTION = {
  categories: [{ category: "tactics", unlocked: 1, available: 10 }],
  cards: [],
  lead: null,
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

describe("getCollection", () => {
  it("returns the collection", async () => {
    const { fetch, requests } = answer(200, COLLECTION);

    expect(await getCollection(fetch, BASE)).toEqual({ ok: true, collection: COLLECTION });
    expect(requests[0]!.method).toBe("GET");
    expect(requests[0]!.url).toBe(`${BASE}/concepts`);
  });

  it.each([
    [401, "signed-out"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await getCollection(answer(status).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    const failing = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof globalThis.fetch;
    expect(await getCollection(failing, BASE)).toBe("error");
  });
});
