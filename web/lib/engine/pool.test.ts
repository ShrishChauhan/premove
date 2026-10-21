import type { AnalysisJob, Eval } from "@premove/chess-core";
import { describe, expect, it, vi } from "vitest";

import {
  type Engine,
  type Line,
  type Progress,
  analyzeGames,
  PARTIAL_REPORT_GAMES,
  poolSize,
} from "@/lib/engine/pool";

const LIMIT = { nodes: 1000 };
const cp = (value: number): Eval => ({ kind: "cp", cp: value });

// Each test position is a fake FEN: the pool only passes FENs through to the engine.
function job(gameId: string, ply: number, extra: Partial<AnalysisJob> = {}): AnalysisJob {
  return {
    gameId,
    ply,
    uci: "e2e4",
    fenBefore: `before ${gameId} ${ply}`,
    fenAfter: `after ${gameId} ${ply}`,
    ...extra,
  };
}

type Call = { fen: string; multiPv: number };

// A fake engine. `answer` gives the lines for a FEN, or throws to fail the search.
function fakeEngines(answer: (fen: string, multiPv: number) => Line[]) {
  const calls: Call[] = [];
  const quits = vi.fn();
  let started = 0;
  const createEngine = async (): Promise<Engine> => {
    started++;
    return {
      analyze: async (fen, _limit, multiPv) => {
        calls.push({ fen, multiPv });
        await Promise.resolve();
        return { lines: answer(fen, multiPv), ms: 10 };
      },
      quit: quits,
    };
  };
  return { createEngine, calls, quits, started: () => started };
}

// Best line e2e4 at +30, second line d2d4 at +20. A move off these lines needs a second search.
const twoLines = (fen: string): Line[] =>
  fen.startsWith("before")
    ? [
        { uci: "e2e4", eval: cp(30) },
        { uci: "d2d4", eval: cp(20) },
      ]
    : [{ uci: "e7e5", eval: cp(-150) }];

describe("poolSize", () => {
  it("uses one worker per core, at most 4, and 2 when the browser does not say", () => {
    expect(poolSize(undefined)).toBe(2);
    expect(poolSize(1)).toBe(1);
    expect(poolSize(2)).toBe(2);
    expect(poolSize(4)).toBe(4);
    expect(poolSize(8)).toBe(4);
    expect(poolSize(16)).toBe(4);
  });
});

describe("analyzeGames", () => {
  const jobs = Array.from({ length: 12 }, (_, i) => job(`g${i % 3}`, 20 + i));

  it.each([1, 4])("returns results in job order with %i workers", async (size) => {
    const { createEngine } = fakeEngines(twoLines);
    const { analyses, failed } = await analyzeGames(jobs, { createEngine, size, limit: LIMIT });
    expect(failed).toEqual([]);
    expect(analyses.map((a) => [a.gameId, a.ply])).toEqual(jobs.map((j) => [j.gameId, j.ply]));
  });

  it("needs one search when the played move is one of the two lines", async () => {
    const { createEngine, calls } = fakeEngines(twoLines);
    const { analyses } = await analyzeGames([job("g", 30, { uci: "d2d4" })], {
      createEngine,
      size: 1,
      limit: LIMIT,
    });
    expect(calls).toEqual([{ fen: "before g 30", multiPv: 2 }]);
    expect(analyses[0]).toMatchObject({
      source: "engine",
      evalBefore: cp(30),
      evalAfter: cp(20),
      searches: 1,
      afterMs: 0,
    });
    expect(analyses[0]?.lines).toHaveLength(2);
  });

  it("searches the position after with MultiPV 1 for any other move", async () => {
    const { createEngine, calls } = fakeEngines(twoLines);
    const { analyses } = await analyzeGames([job("g", 30, { uci: "g1f3" })], {
      createEngine,
      size: 1,
      limit: LIMIT,
    });
    expect(calls).toEqual([
      { fen: "before g 30", multiPv: 2 },
      { fen: "after g 30", multiPv: 1 },
    ]);
    expect(analyses[0]).toMatchObject({
      evalBefore: cp(30),
      evalAfter: cp(-150),
      searches: 2,
      afterMs: 10,
      ms: 20,
    });
  });

  it("gives mate 0 after a mating move when the engine finds no lines", async () => {
    // Fool's mate: Black's Qh4 mates. fenAfter has no legal moves.
    const mated = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3";
    const { createEngine } = fakeEngines((fen) =>
      fen === mated ? [] : [{ uci: "a7a6", eval: cp(0) }],
    );
    const { analyses } = await analyzeGames([job("g", 3, { uci: "d8h4", fenAfter: mated })], {
      createEngine,
      size: 1,
      limit: LIMIT,
    });
    expect(analyses[0]?.evalAfter).toEqual({ kind: "mate", mate: 0 });
  });

  it("reuses Lichess evals without the engine", async () => {
    const { createEngine, calls } = fakeEngines(twoLines);
    const lichess = { before: cp(10), after: cp(-40) };
    const { analyses } = await analyzeGames([job("g", 30, { lichess }), job("g", 32)], {
      createEngine,
      size: 2,
      limit: LIMIT,
    });
    expect(calls.map((c) => c.fen)).not.toContain("before g 30");
    expect(analyses[0]).toMatchObject({
      source: "lichess",
      evalBefore: cp(10),
      evalAfter: cp(-40),
      searches: 0,
    });
    expect(analyses[0]?.lines).toBeUndefined();
    expect(analyses[1]?.source).toBe("engine");
  });

  it("reports progress up to the totals", async () => {
    const { createEngine } = fakeEngines(twoLines);
    const progress: Progress[] = [];
    await analyzeGames(jobs, {
      createEngine,
      size: 2,
      limit: LIMIT,
      onProgress: (p) => progress.push(p),
    });
    const last = progress.at(-1)!;
    expect(last).toEqual({
      movesDone: 12,
      movesTotal: 12,
      gamesDone: 3,
      gamesTotal: 3,
      partialReady: true,
    });
    const done = progress.map((p) => p.movesDone);
    expect(done).toEqual([...done].sort((a, b) => a - b));
  });

  it("marks the partial report ready once the first 20 games are done", async () => {
    // 25 games with 2 moves each, in game order.
    const many = Array.from({ length: 50 }, (_, i) => job(`g${Math.floor(i / 2)}`, 20 + (i % 2)));
    const { createEngine } = fakeEngines(twoLines);
    const progress: Progress[] = [];
    await analyzeGames(many, {
      createEngine,
      size: 1,
      limit: LIMIT,
      onProgress: (p) => progress.push(p),
    });
    const firstReady = progress.find((p) => p.partialReady)!;
    expect(firstReady.gamesDone).toBe(PARTIAL_REPORT_GAMES);
    expect(firstReady.movesDone).toBe(PARTIAL_REPORT_GAMES * 2);
    expect(progress.filter((p) => p.partialReady).length).toBe(
      progress.length - progress.indexOf(firstReady),
    );
  });

  it("marks the partial report ready after the last game when there are fewer than 20", async () => {
    const { createEngine } = fakeEngines(twoLines);
    const progress: Progress[] = [];
    await analyzeGames(jobs, {
      createEngine,
      size: 1,
      limit: LIMIT,
      onProgress: (p) => progress.push(p),
    });
    expect(progress.filter((p) => p.partialReady)).toEqual([progress.at(-1)]);
  });

  it("stops every engine and rejects with AbortError on cancel", async () => {
    const controller = new AbortController();
    const quits = vi.fn();
    const progress: Progress[] = [];
    const createEngine = async (): Promise<Engine> => ({
      analyze: async () => {
        // The third search hangs, as a busy engine does, until the run is cancelled.
        if (progress.length >= 2) return new Promise(() => {});
        return { lines: twoLines("before"), ms: 5 };
      },
      quit: quits,
    });
    const run = analyzeGames(jobs, {
      createEngine,
      size: 2,
      limit: LIMIT,
      signal: controller.signal,
      onProgress: (p) => progress.push(p),
    });
    await vi.waitFor(() => expect(progress.length).toBeGreaterThanOrEqual(2));
    const seen = progress.length;
    controller.abort();
    await expect(run).rejects.toMatchObject({ name: "AbortError" });
    expect(quits).toHaveBeenCalledTimes(2);
    expect(progress.length).toBe(seen);
  });

  it("retries a failed move once on a new engine", async () => {
    let failures = 1;
    const { createEngine, started } = fakeEngines((fen) => {
      if (fen === "before g 31" && failures-- > 0) throw new Error("engine stopped answering");
      return twoLines(fen);
    });
    const { analyses, failed } = await analyzeGames([job("g", 30), job("g", 31)], {
      createEngine,
      size: 1,
      limit: LIMIT,
    });
    expect(failed).toEqual([]);
    expect(analyses).toHaveLength(2);
    expect(started()).toBe(2);
  });

  it("records a move that fails twice and finishes the run", async () => {
    const { createEngine } = fakeEngines((fen) => {
      if (fen === "before g 31") throw new Error("engine stopped answering");
      return twoLines(fen);
    });
    const progress: Progress[] = [];
    const { analyses, failed } = await analyzeGames([job("g", 30), job("g", 31), job("g", 32)], {
      createEngine,
      size: 1,
      limit: LIMIT,
      onProgress: (p) => progress.push(p),
    });
    expect(failed.map((j) => j.ply)).toEqual([31]);
    expect(analyses.map((a) => a.ply)).toEqual([30, 32]);
    expect(progress.at(-1)).toMatchObject({ movesDone: 3, gamesDone: 1 });
  });
});
