import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { analysisJobs, type Eval, parseGame } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import type { PendingGame, PendingResult, UploadOutcome } from "@/lib/analysis/api";
import {
  MAX_GAMES_PER_OPEN,
  type PendingDeps,
  type PendingState,
  runPending,
} from "@/lib/analysis/run-pending";
import type { AnalysisUpload } from "@/lib/analysis/upload-body";
import type { Engine } from "@/lib/engine/pool";

const fixture = resolve(process.cwd(), "../packages/chess-core/fixtures/lichess-50.ndjson");
const EXPORTS = readFileSync(fixture, "utf8").split("\n").filter(Boolean);
const CHESSCOM_FIXTURE = resolve(
  process.cwd(),
  "../packages/chess-core/fixtures/chesscom/games.json",
);
const cp = (value: number): Eval => ({ kind: "cp", cp: value });

// Pending games built from fixture export lines. The user plays White in each.
function pending(count: number, offset = 0): PendingGame[] {
  return EXPORTS.slice(offset, offset + count).map((line, i) => ({
    id: `game-${offset + i}`,
    color: "white",
    played_at: "2026-11-22T10:00:00Z",
    provider: "lichess",
    export: line,
  }));
}

// The FENs before each White job of a pending game, to fail that game's searches.
function jobFens(game: PendingGame): Set<string> {
  const parsed = parseGame(JSON.parse(game.export));
  if (!("moves" in parsed)) throw new Error("fixture game was skipped");
  return new Set(analysisJobs(parsed, "white").map((j) => j.fenBefore));
}

// A fake engine: two lines for any position, or a failure for FENs in `failOn`.
function fakeEngine(failOn: Set<string> = new Set()) {
  let started = 0;
  const createEngine = async (): Promise<Engine> => {
    started++;
    return {
      analyze: async (fen) => {
        await Promise.resolve();
        if (failOn.has(fen)) throw new Error("engine stopped answering");
        return {
          lines: [
            { uci: "e2e4", eval: cp(20), pv: ["e2e4", "e7e5"] },
            { uci: "d2d4", eval: cp(10), pv: ["d2d4"] },
          ],
          ms: 1,
        };
      },
      quit: () => {},
    };
  };
  return { createEngine, started: () => started };
}

// A fake API. `lists` gives each pending fetch in turn. The last one repeats.
function fakeApi(
  lists: (PendingGame[] | PendingResult)[],
  outcome: (id: string) => UploadOutcome = () => "stored",
) {
  const uploads: { id: string; body: AnalysisUpload }[] = [];
  const limits: number[] = [];
  let call = 0;
  const fetchPending: PendingDeps["fetchPending"] = async (limit) => {
    limits.push(limit);
    const list = lists[Math.min(call++, lists.length - 1)]!;
    return Array.isArray(list) ? { ok: true, games: list } : list;
  };
  const upload: PendingDeps["upload"] = async (id, body) => {
    uploads.push({ id, body });
    return outcome(id);
  };
  return { fetchPending, upload, uploads, limits, fetches: () => call };
}

function deps(api: ReturnType<typeof fakeApi>, engine = fakeEngine(), extra = {}) {
  const states: PendingState[] = [];
  return {
    states,
    deps: {
      fetchPending: api.fetchPending,
      upload: api.upload,
      createEngine: engine.createEngine,
      size: 2,
      onUpdate: (state: PendingState) => states.push(state),
      ...extra,
    } satisfies PendingDeps,
  };
}

describe("runPending", () => {
  it("analyzes and uploads every pending game, then ends when none are new", async () => {
    const games = pending(3);
    const api = fakeApi([games, []]);
    const { deps: d, states } = deps(api);

    const final = await runPending(d);

    expect(final).toEqual({ kind: "done", done: 3, skipped: 0 });
    expect(api.uploads.map((u) => u.id)).toEqual(["game-0", "game-1", "game-2"]);
    expect(api.limits[0]).toBe(10);
    for (const { body } of api.uploads) {
      expect(body.search.nodes).toBe(10_000);
      expect(body.moves.every((m) => m.lines[0]!.pv[0] === "e2e4")).toBe(true);
    }
    expect(states[0]).toEqual({ kind: "running", done: 0, skipped: 0 });
    expect(states.at(-1)).toEqual(final);
  });

  it("stops when a fetch returns only games tried in this run", async () => {
    const games = pending(2);
    const api = fakeApi([games], (id) => (id === "game-1" ? "skipped" : "stored"));
    const { deps: d } = deps(api);

    const final = await runPending(d);

    expect(final).toEqual({ kind: "done", done: 1, skipped: 1 });
    expect(api.fetches()).toBe(2);
    expect(api.uploads).toHaveLength(2);
  });

  it("skips a game whose moves fail and does not retry it in the same run", async () => {
    const games = pending(2);
    const api = fakeApi([games]);
    const { deps: d } = deps(api, fakeEngine(jobFens(games[0]!)));

    const final = await runPending(d);

    expect(final).toEqual({ kind: "done", done: 1, skipped: 1 });
    expect(api.uploads.map((u) => u.id)).toEqual(["game-1"]);
  });

  it("skips a game whose export does not parse", async () => {
    const games = [{ ...pending(1)[0]!, export: "not json" }, ...pending(1, 1)];
    const api = fakeApi([games]);
    const { deps: d } = deps(api);

    expect(await runPending(d)).toEqual({ kind: "done", done: 1, skipped: 1 });
    expect(api.uploads.map((u) => u.id)).toEqual(["game-1"]);
  });

  it("uploads no moves, without the engine, for a game that ends before the middlegame", async () => {
    // Scholar's mate: White's last move is ply 6, before the default middlegame ply.
    const short = JSON.stringify({
      id: "short001",
      variant: "standard",
      speed: "blitz",
      status: "mate",
      moves: "e4 e5 Qh5 Nc6 Bc4 Nf6 Qxf7#",
      winner: "white",
      players: {
        white: { user: { id: "me", name: "me" } },
        black: { user: { id: "x", name: "x" } },
      },
    });
    const api = fakeApi([[{ ...pending(1)[0]!, export: short }], []]);
    const engine = fakeEngine();
    const { deps: d } = deps(api, engine);

    expect(await runPending(d)).toEqual({ kind: "done", done: 1, skipped: 0 });
    expect(api.uploads[0]!.body.moves).toEqual([]);
    expect(engine.started()).toBe(0);
  });

  it("parses a chesscom pending game from its archive JSON", async () => {
    // Fixture game 0: Fixture_Alpha mates as White on ply 7, before the middlegame.
    const archive = JSON.parse(readFileSync(CHESSCOM_FIXTURE, "utf8")) as { games: unknown[] };
    const game: PendingGame = {
      id: "cc-0",
      color: "white",
      played_at: "2026-12-01T00:00:00Z",
      provider: "chesscom",
      export: JSON.stringify(archive.games[0]),
    };
    const api = fakeApi([[game, { ...game, id: "cc-lichess", export: pending(1)[0]!.export }], []]);
    const { deps: d } = deps(api);

    expect(await runPending(d)).toEqual({ kind: "done", done: 1, skipped: 1 });
    expect(api.uploads.map((u) => u.id)).toEqual(["cc-0"]);
  });

  it(`stops after ${MAX_GAMES_PER_OPEN} games, newest first`, async () => {
    const games = pending(25);
    const api = fakeApi([games.slice(0, 10), games.slice(10, 20), games.slice(20, 25)]);
    const { deps: d } = deps(api);

    const final = await runPending(d);

    expect(final).toEqual({ kind: "done", done: MAX_GAMES_PER_OPEN, skipped: 0 });
    expect(api.uploads.map((u) => u.id)).toEqual(games.slice(0, 20).map((g) => g.id));
  });

  it("ends signed-out on a 401 from the list or the upload", async () => {
    const list = fakeApi(["signed-out"]);
    expect(await runPending(deps(list).deps)).toEqual({ kind: "signed-out" });

    const upload = fakeApi([pending(2)], () => "signed-out");
    expect(await runPending(deps(upload).deps)).toEqual({ kind: "signed-out" });
    expect(upload.uploads).toHaveLength(1);
  });

  it("ends with error when the API fails", async () => {
    expect(await runPending(deps(fakeApi(["error"])).deps)).toEqual({ kind: "error" });
    const upload = fakeApi([pending(2)], () => "error");
    expect(await runPending(deps(upload).deps)).toEqual({ kind: "error" });
  });

  it("ends cancelled when the signal aborts, with no update after it", async () => {
    const controller = new AbortController();
    const api = fakeApi([pending(3)], () => {
      controller.abort();
      return "stored";
    });
    const { deps: d, states } = deps(api, fakeEngine(), { signal: controller.signal });

    const final = await runPending(d);

    expect(final).toEqual({ kind: "cancelled" });
    expect(api.uploads).toHaveLength(1);
    expect(states.at(-1)).toEqual({ kind: "cancelled" });
  });
});
