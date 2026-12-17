import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import {
  analysisJobs,
  type Game,
  parseChesscomGame,
  parseGames,
  userColor,
} from "@premove/chess-core";
import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { type CacheRecord, type CacheStore, cachedEngine } from "@/lib/engine/cache";
import type { Engine } from "@/lib/engine/pool";
import type { FetchResult } from "@/lib/lichess/games";
import { type ReportDeps, type ReportState, runReport } from "@/lib/report/run-report";

// thibault's last 50 games. Most of his moves have Lichess evals. Vitest runs in web/.
const fixture = resolve(process.cwd(), "../packages/chess-core/fixtures/lichess-50.ndjson");
// 25 games keep the test fast and still pass the 20-game partial point.
const games = parseGames(readFileSync(fixture, "utf8")).games.slice(0, 25);
const USER = "thibault";

const fetched = (list: Game[]): FetchResult => ({
  ok: true,
  status: 200,
  ms: 1,
  games: list,
  skipped: 0,
});

// A fake engine: the first two legal moves, both at 0. Real moves keep the board tags legal.
const createEngine = async (): Promise<Engine> => ({
  analyze: async (fen) => {
    await Promise.resolve();
    const moves = new Chess(fen).moves({ verbose: true }).slice(0, 2);
    return { lines: moves.map((m) => ({ uci: m.lan, eval: { kind: "cp", cp: 0 } })), ms: 1 };
  },
  quit: () => {},
});

function deps(extra: Partial<ReportDeps> = {}) {
  const states: ReportState[] = [];
  const all: ReportDeps = {
    fetchGames: async () => fetched(games),
    createEngine,
    size: 2,
    isOnline: () => true,
    onUpdate: (state) => states.push(state),
    ...extra,
  };
  return { deps: all, states };
}

describe("runReport", () => {
  it("goes from fetching to analyzing, a partial report and the full report", async () => {
    const { deps: d, states } = deps();
    const final = await runReport(USER, d);
    expect(states[0]).toEqual({ kind: "fetching" });
    expect(states.at(-1)).toBe(final);
    expect(final.kind).toBe("done");
    if (final.kind !== "done") return;
    expect(final.failedMoves).toBe(0);
    const { sample, style } = final.report;
    expect(sample.lichessMoves).toBeGreaterThan(0);
    // Lichess moves have lines, so every analyzed move has a criticality.
    expect(style.criticalShare.total).toBe(sample.positions);

    // The planner's moves: user moves with an engine line, from the newest 20 games only.
    const { guestMoves } = final;
    expect(guestMoves.length).toBeGreaterThan(0);
    // A game with no user move to analyze (one fixture game) has no analysis.
    const played = games.filter((g) => analysisJobs(g, userColor(g, USER)!).length > 0);
    const newest = played.sort((a, b) => b.createdAt - a.createdAt).slice(0, 20);
    expect(new Set(guestMoves.map((m) => m.gameId))).toEqual(new Set(newest.map((g) => g.id)));
    for (const move of guestMoves) {
      expect(move.ply).toBeGreaterThanOrEqual(1);
      expect(move.bestMoveUci).toMatch(/^[a-h][1-8][a-h][1-8][qrbn]?$/);
    }

    const analyzing = states.filter((s) => s.kind === "analyzing");
    expect(analyzing.length).toBeGreaterThan(1);
    const partial = analyzing.find((s) => s.partial)?.partial;
    expect(partial).toBeDefined();
    expect(partial!.sample.games).toBeGreaterThanOrEqual(20);
    expect(partial!.sample.positions).toBeLessThanOrEqual(sample.positions);
    // The partial report comes once and stays on every later update.
    const first = analyzing.findIndex((s) => s.partial);
    expect(analyzing.slice(first).every((s) => s.partial === partial)).toBe(true);
  }, 30_000);

  it("builds the partial report only from games whose moves are all done", async () => {
    // 22 games with engine moves only, analyzed one move at a time.
    const engineOnly = games.slice(0, 22).map((g) => ({
      ...g,
      moves: g.moves.map((m) => ({ ...m, evalAfter: undefined })),
    }));
    const { deps: d, states } = deps({ fetchGames: async () => fetched(engineOnly), size: 1 });
    await runReport(USER, d);
    const partial = states.find((s) => s.kind === "analyzing" && s.partial);
    if (partial?.kind !== "analyzing") throw new Error("no partial report");
    expect(partial.partial!.sample.games).toBe(20);
    expect(partial.progress.gamesDone).toBe(20);
  }, 30_000);

  it("reuses cached lines for a returning guest, with no engine search", async () => {
    const records = new Map<string, CacheRecord>();
    const store: CacheStore = {
      get: async (key) => records.get(key),
      put: async (record) => void records.set(record.key, record),
    };
    let searches = 0;
    const counted = async (): Promise<Engine> => {
      const engine = await createEngine();
      return {
        analyze: (...args) => {
          searches++;
          return engine.analyze(...args);
        },
        quit: engine.quit,
      };
    };
    const run = () =>
      runReport(
        USER,
        deps({ createEngine: async () => cachedEngine(await counted(), store) }).deps,
      );

    const first = await run();
    const firstSearches = searches;
    expect(firstSearches).toBeGreaterThan(0);
    const second = await run();
    expect(searches).toBe(firstSearches);
    if (first.kind !== "done" || second.kind !== "done") throw new Error("no report");
    expect(second.report).toEqual(first.report);
    expect(second.guestMoves).toEqual(first.guestMoves);
  }, 30_000);

  it.each<[FetchResult, string, boolean]>([
    [{ ok: false, status: 404, ms: 1, error: "not-found" }, "unknown-user", true],
    [{ ok: false, status: 429, ms: 1, error: "rate-limited" }, "rate-limited", true],
    [{ ok: false, status: 500, ms: 1, error: "http" }, "site-error", true],
    [{ ok: false, ms: 1, error: "cors-or-network" }, "network", true],
    [{ ok: false, ms: 1, error: "cors-or-network" }, "offline", false],
    [fetched([]), "no-games", true],
  ])("maps a failed fetch to an error state: %j", async (result, error, online) => {
    const { deps: d } = deps({ fetchGames: async () => result, isOnline: () => online });
    expect(await runReport(USER, d)).toEqual({ kind: "error", error });
  });

  it("gives no-games when the user played none of the games", async () => {
    const { deps: d } = deps();
    expect(await runReport("someone-else", d)).toEqual({ kind: "error", error: "no-games" });
  });

  it("gives engine-failed when the engine does not start", async () => {
    const { deps: d } = deps({
      createEngine: async () => {
        throw new Error("engine worker failed");
      },
    });
    expect(await runReport(USER, d)).toEqual({ kind: "error", error: "engine-failed" });
  });

  it("ends as cancelled when the fetch is cancelled", async () => {
    const controller = new AbortController();
    const { deps: d, states } = deps({
      signal: controller.signal,
      fetchGames: (_, { signal }) =>
        new Promise((_, reject) =>
          signal?.addEventListener("abort", () =>
            reject(new DOMException("The operation was aborted", "AbortError")),
          ),
        ),
    });
    const run = runReport(USER, d);
    controller.abort();
    expect(await run).toEqual({ kind: "cancelled" });
    expect(states.map((s) => s.kind)).toEqual(["fetching", "cancelled"]);
  });

  it("ends as cancelled during analysis, with no update after it", async () => {
    const controller = new AbortController();
    const { deps: d, states } = deps({
      signal: controller.signal,
      onUpdate: (state) => {
        states.push(state);
        if (state.kind === "analyzing" && state.progress.movesDone > 0) controller.abort();
      },
    });
    expect(await runReport(USER, d)).toEqual({ kind: "cancelled" });
    expect(states.at(-1)).toEqual({ kind: "cancelled" });
    expect(states.filter((s) => s.kind === "cancelled")).toHaveLength(1);
  });
});

describe("runReport on Chess.com games", () => {
  // A Chess.com archive game with the moves of a fixture game. The fixture's own Chess.com
  // games are too short to analyze. A daily time control keeps the PGN free of clocks.
  const source = games.find((g) => userColor(g, USER) === "white" && g.moves.length > 40)!;
  const movetext = source.moves
    .map((m) => (m.color === "white" ? `${m.ply / 2 + 1}. ${m.san}` : m.san))
    .join(" ");
  const raw = {
    uuid: "f1c7a000-0000-4000-8000-0000000000aa",
    pgn: `[White "Fixture_Alpha"]\n[Black "fixture-bravo"]\n\n${movetext} *`,
    time_control: "1/86400",
    time_class: "daily",
    rated: true,
    rules: "chess",
    initial_setup: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    end_time: 1796100000,
    white: { username: "Fixture_Alpha", rating: 1500, result: "win" },
    black: { username: "fixture-bravo", rating: 1500, result: "resigned" },
  };

  it("matches the player in any case and builds a report", async () => {
    const parsed = parseChesscomGame(raw);
    if (!("players" in parsed)) throw new Error(`fixture game skipped: ${parsed.reason}`);
    const { deps: d } = deps({ fetchGames: async () => fetched([parsed]) });

    const final = await runReport("FIXTURE_ALPHA", d);

    expect(final.kind).toBe("done");
    if (final.kind !== "done") return;
    expect(final.report.sample.games).toBe(1);
    expect(final.report.sample.positions).toBeGreaterThan(0);
    expect(final.guestMoves.length).toBeGreaterThan(0);
    expect(final.guestMoves.every((m) => m.gameId === raw.uuid)).toBe(true);
  });
});
