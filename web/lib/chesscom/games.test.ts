import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import {
  fetchArchiveLines,
  fetchChesscomGames,
  MAX_ARCHIVES,
  playerExists,
} from "@/lib/chesscom/games";

const PLAYER = "https://api.chess.com/pub/player/fixture_alpha";
const month = (y: number, m: number) => `${PLAYER}/games/${y}/${String(m).padStart(2, "0")}`;
const sec = (iso: string) => Date.parse(iso) / 1000;
const game = (id: string, iso: string) => ({ uuid: id, end_time: sec(iso), rules: "chess" });

// A fake Chess.com: answers each URL from a table, records URLs and the most requests in flight.
function chesscom(routes: Record<string, { status?: number; body?: unknown }>) {
  const urls: string[] = [];
  let inFlight = 0;
  let maxInFlight = 0;
  const fetch = async (input: string | URL | Request) => {
    const url = String(input);
    urls.push(url);
    inFlight++;
    maxInFlight = Math.max(maxInFlight, inFlight);
    await new Promise((resolve) => setTimeout(resolve, 1));
    inFlight--;
    const route = routes[url] ?? { status: 404, body: { message: "not found" } };
    return new Response(JSON.stringify(route.body ?? {}), { status: route.status ?? 200 });
  };
  return { fetch: fetch as typeof globalThis.fetch, urls, maxInFlight: () => maxInFlight };
}

// Three months of games. Each archive lists its games oldest first, like Chess.com.
const ROUTES = {
  [`${PLAYER}/games/archives`]: {
    body: { archives: [month(2026, 10), month(2026, 11), month(2026, 12)] },
  },
  [month(2026, 10)]: {
    body: { games: [game("o1", "2026-10-05T00:00:00Z"), game("o2", "2026-10-20T00:00:00Z")] },
  },
  [month(2026, 11)]: {
    body: { games: [game("n1", "2026-11-03T00:00:00Z"), game("n2", "2026-11-28T00:00:00Z")] },
  },
  [month(2026, 12)]: {
    body: { games: [game("d1", "2026-12-01T00:00:00Z"), game("d2", "2026-12-04T00:00:00Z")] },
  },
};

const ids = (lines: string[]) => lines.map((line) => (JSON.parse(line) as { uuid: string }).uuid);

describe("fetchArchiveLines", () => {
  it("returns every game newest first, archive by archive", async () => {
    const { fetch, urls } = chesscom(ROUTES);

    const result = await fetchArchiveLines("Fixture_Alpha", { max: 100 }, fetch);

    expect(result.ok && ids(result.lines)).toEqual(["d2", "d1", "n2", "n1", "o2", "o1"]);
    expect(urls).toEqual([
      `${PLAYER}/games/archives`,
      month(2026, 12),
      month(2026, 11),
      month(2026, 10),
    ]);
  });

  it("never has two requests in flight", async () => {
    const fake = chesscom(ROUTES);

    await fetchArchiveLines("fixture_alpha", { max: 100 }, fake.fetch);

    expect(fake.maxInFlight()).toBe(1);
  });

  it("stops at max inside an archive and fetches no older archive", async () => {
    const { fetch, urls } = chesscom(ROUTES);

    const result = await fetchArchiveLines("fixture_alpha", { max: 3 }, fetch);

    expect(result.ok && ids(result.lines)).toEqual(["d2", "d1", "n2"]);
    expect(urls).not.toContain(month(2026, 10));
  });

  it("stops at max on an archive boundary without the next request", async () => {
    const { fetch, urls } = chesscom(ROUTES);

    await fetchArchiveLines("fixture_alpha", { max: 2 }, fetch);

    expect(urls).toEqual([`${PLAYER}/games/archives`, month(2026, 12)]);
  });

  it("keeps games from since on and skips months that end before it", async () => {
    const { fetch, urls } = chesscom(ROUTES);
    const since = Date.parse("2026-11-10T00:00:00Z");

    const result = await fetchArchiveLines("fixture_alpha", { max: 200, since }, fetch);

    expect(result.ok && ids(result.lines)).toEqual(["d2", "d1", "n2"]);
    expect(urls).not.toContain(month(2026, 10));
  });

  it(`reads at most ${MAX_ARCHIVES} archives`, async () => {
    const archives = Array.from({ length: 30 }, (_, i) =>
      month(2024 + Math.floor(i / 12), (i % 12) + 1),
    );
    const routes: Record<string, { body: unknown }> = {
      [`${PLAYER}/games/archives`]: { body: { archives } },
    };
    for (const url of archives) routes[url] = { body: { games: [] } };
    const { fetch, urls } = chesscom(routes);

    await fetchArchiveLines("fixture_alpha", { max: 100 }, fetch);

    expect(urls).toHaveLength(1 + MAX_ARCHIVES);
    expect(urls[1]).toBe(archives[29]);
    expect(urls).not.toContain(archives[5]);
  });

  it.each([
    [404, "not-found"],
    [429, "rate-limited"],
    [500, "http"],
  ])("maps archive list status %i to %s", async (status, error) => {
    const { fetch } = chesscom({ [`${PLAYER}/games/archives`]: { status } });

    expect(await fetchArchiveLines("fixture_alpha", { max: 100 }, fetch)).toEqual({
      ok: false,
      status,
      error,
    });
  });

  it("fails the whole read when one archive fails", async () => {
    const { fetch } = chesscom({ ...ROUTES, [month(2026, 11)]: { status: 429 } });

    expect(await fetchArchiveLines("fixture_alpha", { max: 100 }, fetch)).toEqual({
      ok: false,
      status: 429,
      error: "rate-limited",
    });
  });

  it("gives cors-or-network when fetch throws", async () => {
    const fetch = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof globalThis.fetch;

    expect(await fetchArchiveLines("fixture_alpha", { max: 100 }, fetch)).toEqual({
      ok: false,
      error: "cors-or-network",
    });
  });

  it("gives http for a body without an archive list", async () => {
    const { fetch } = chesscom({ [`${PLAYER}/games/archives`]: { body: { other: 1 } } });

    expect(await fetchArchiveLines("fixture_alpha", { max: 100 }, fetch)).toEqual({
      ok: false,
      error: "http",
    });
  });

  it("rethrows an abort", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetch = (async () => {
      throw new DOMException("aborted", "AbortError");
    }) as typeof globalThis.fetch;

    await expect(
      fetchArchiveLines("fixture_alpha", { max: 100, signal: controller.signal }, fetch),
    ).rejects.toThrow();
  });
});

describe("playerExists", () => {
  it("asks for the lowercased profile and finds the player", async () => {
    const { fetch, urls } = chesscom({ [PLAYER]: { body: { username: "fixture_alpha" } } });

    expect(await playerExists("Fixture_Alpha", {}, fetch)).toBe("found");
    expect(urls).toEqual([PLAYER]);
  });

  it.each([
    [404, "not-found"],
    [429, "rate-limited"],
    [503, "http"],
  ])("maps status %i to %s", async (status, expected) => {
    const { fetch } = chesscom({ [PLAYER]: { status } });

    expect(await playerExists("fixture_alpha", {}, fetch)).toBe(expected);
  });
});

describe("fetchChesscomGames", () => {
  // Fixture games, as one archive lists them: oldest first. One chess960 game skips.
  const raws: unknown[] = (
    JSON.parse(
      readFileSync(
        resolve(process.cwd(), "../packages/chess-core/fixtures/chesscom/games.json"),
        "utf8",
      ),
    ) as { games: unknown[] }
  ).games;
  const routes = {
    [`${PLAYER}/games/archives`]: { body: { archives: [month(2026, 12)] } },
    [month(2026, 12)]: { body: { games: raws } },
  };

  it("parses each archive game and counts the skips", async () => {
    const { fetch } = chesscom(routes);

    const result = await fetchChesscomGames("Fixture_Alpha", { max: 50 }, fetch);

    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.status).toBe(200);
    expect(result.games.length + result.skipped).toBe(raws.length);
    expect(result.skipped).toBeGreaterThan(0);
    expect(result.games.every((g) => g.provider === "chesscom")).toBe(true);
    expect(result.games.some((g) => g.players.white.userId === "fixture_alpha")).toBe(true);
  });

  it("asks for at most max games", async () => {
    const { fetch } = chesscom(routes);

    const result = await fetchChesscomGames("Fixture_Alpha", { max: 3 }, fetch);

    expect(result.ok && result.games.length + result.skipped).toBe(3);
  });

  it("passes the failure through", async () => {
    const { fetch } = chesscom({});

    const result = await fetchChesscomGames("nobody", { max: 50 }, fetch);

    expect(result).toMatchObject({ ok: false, status: 404, error: "not-found" });
  });
});
