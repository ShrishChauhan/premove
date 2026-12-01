import { describe, expect, it } from "vitest";

import { exportUrl, fetchLines } from "@/lib/lichess/games";

// A fake fetch that answers with one status and body, and records the request URL.
function answer(status: number, body = "") {
  const urls: string[] = [];
  const fetch = async (input: string | URL | Request) => {
    urls.push(String(input));
    return new Response(body, { status });
  };
  return { fetch: fetch as typeof globalThis.fetch, urls };
}

describe("exportUrl", () => {
  it("asks for the user's finished games with the given cap", () => {
    const url = new URL(exportUrl("Some User", { max: 100 }));

    expect(url.origin + url.pathname).toBe("https://lichess.org/api/games/user/Some%20User");
    expect(url.searchParams.get("max")).toBe("100");
    expect(url.searchParams.get("finished")).toBe("true");
    expect(url.searchParams.get("clocks")).toBe("true");
    expect(url.searchParams.has("since")).toBe(false);
  });

  it("adds since in milliseconds when given", () => {
    const url = new URL(exportUrl("alice", { max: 200, since: 1764547200000 }));

    expect(url.searchParams.get("since")).toBe("1764547200000");
    expect(url.searchParams.get("max")).toBe("200");
  });
});

describe("fetchLines", () => {
  it("returns the non-blank lines and calls the export URL", async () => {
    const { fetch, urls } = answer(200, '{"id":"a"}\n\n{"id":"b"}\r\n  \n');

    const result = await fetchLines("alice", { max: 200, since: 5 }, fetch);

    expect(result).toEqual({ ok: true, lines: ['{"id":"a"}', '{"id":"b"}'] });
    expect(urls).toEqual([exportUrl("alice", { max: 200, since: 5 })]);
  });

  it("returns no lines for an empty body", async () => {
    expect(await fetchLines("alice", { max: 100 }, answer(200).fetch)).toEqual({
      ok: true,
      lines: [],
    });
  });

  it.each([
    [404, "not-found"],
    [429, "rate-limited"],
    [500, "http"],
  ])("maps status %i to %s", async (status, error) => {
    const result = await fetchLines("alice", { max: 100 }, answer(status).fetch);
    expect(result).toMatchObject({ ok: false, status, error });
  });

  it("maps a network failure to cors-or-network", async () => {
    const fetch = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof globalThis.fetch;
    expect(await fetchLines("alice", { max: 100 }, fetch)).toMatchObject({
      ok: false,
      error: "cors-or-network",
    });
  });

  it("rethrows an abort", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetch = (async () => {
      throw new DOMException("aborted", "AbortError");
    }) as typeof globalThis.fetch;
    await expect(
      fetchLines("alice", { max: 100, signal: controller.signal }, fetch),
    ).rejects.toThrow("aborted");
  });
});
