import { describe, expect, it } from "vitest";

import { CHESSCOM_NAME, getLinkedAccounts, linkChesscom } from "@/lib/auth/linked";

const BASE = "http://api.test";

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

const ACCOUNT = { provider: "chesscom" as const, username: "Fixture_Alpha" };

describe("getLinkedAccounts", () => {
  it("sends the cookie and returns the list", async () => {
    const { fetch, requests } = answer(200, [ACCOUNT]);

    expect(await getLinkedAccounts(BASE, "premove_session=x", fetch)).toEqual([ACCOUNT]);
    expect(requests[0]!.url).toBe(`${BASE}/linked-accounts`);
    expect(requests[0]!.headers.get("cookie")).toBe("premove_session=x");
  });

  it.each([401, 500])("gives unreachable for status %i", async (status) => {
    expect(await getLinkedAccounts(BASE, "c", answer(status).fetch)).toBe("unreachable");
  });
});

describe("linkChesscom", () => {
  it("puts the username and returns the account", async () => {
    const { fetch, requests } = answer(200, ACCOUNT);

    expect(await linkChesscom("Fixture_Alpha", fetch, BASE)).toEqual({
      ok: true,
      account: ACCOUNT,
    });
    expect(requests[0]!.method).toBe("PUT");
    expect(requests[0]!.url).toBe(`${BASE}/linked-accounts/chesscom`);
    expect(await requests[0]!.json()).toEqual({ username: "Fixture_Alpha" });
  });

  it.each([
    [401, "signed-out"],
    [409, "conflict"],
    [422, "invalid"],
    [500, "error"],
  ])("maps status %i to %s", async (status, expected) => {
    expect(await linkChesscom("abc", answer(status, { detail: "x" }).fetch, BASE)).toBe(expected);
  });

  it("gives error when the network fails", async () => {
    const offline = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof globalThis.fetch;
    expect(await linkChesscom("abc", offline, BASE)).toBe("error");
  });
});

describe("CHESSCOM_NAME", () => {
  it.each(["abc", "Fixture_Alpha", "a-b_c", "x".repeat(25)])("accepts %s", (name) => {
    expect(CHESSCOM_NAME.test(name)).toBe(true);
  });

  it.each(["ab", "x".repeat(26), "a b c", "a/bc", ""])("refuses %s", (name) => {
    expect(CHESSCOM_NAME.test(name)).toBe(false);
  });
});
