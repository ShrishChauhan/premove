import { type AnalysisJob, type Eval, moverDrop } from "@premove/chess-core";
import { describe, expect, it, vi } from "vitest";

import {
  type Engine,
  type Line,
  type MoveAnalysis,
  type Progress,
  type SearchLimit,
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
      pass: "full",
      shallowMs: 0,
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
    expect(analyses[0]?.pass).toBeUndefined();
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
      linesDone: 0,
      linesTotal: 0,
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

describe("analyzeGames with two-pass", () => {
  const SHALLOW = { nodes: 100 };
  // Shallow lines: e2e4 at +30, d2d4 at +25. Full lines: e2e4 at +40, d2d4 at +35.
  // After any other move: -150 shallow, -200 full.
  const byLimit = (fen: string, limit: SearchLimit): Line[] => {
    const full = "nodes" in limit && limit.nodes === LIMIT.nodes;
    const base = full ? 40 : 30;
    return fen.startsWith("before")
      ? [
          { uci: "e2e4", eval: cp(base) },
          { uci: "d2d4", eval: cp(base - 5) },
        ]
      : [{ uci: "e7e5", eval: cp(full ? -200 : -150) }];
  };
  // The drop of d2d4 in the shallow lines. The fake FENs read as White to move.
  const smallDrop = moverDrop("before g 30", cp(30), cp(25));

  type LimitCall = { fen: string; multiPv: number; nodes: number };

  // A fake engine that answers by search limit. `ticks` slows a search by that many awaits.
  function limitEngines(
    options: {
      fail?: (fen: string, nodes: number) => boolean;
      ticks?: (nodes: number) => number;
    } = {},
  ) {
    const calls: LimitCall[] = [];
    let started = 0;
    const createEngine = async (): Promise<Engine> => {
      started++;
      return {
        analyze: async (fen, limit, multiPv) => {
          const nodes = "nodes" in limit ? limit.nodes : 0;
          calls.push({ fen, multiPv, nodes });
          for (let i = 0; i < (options.ticks?.(nodes) ?? 1); i++) await Promise.resolve();
          if (options.fail?.(fen, nodes)) throw new Error("engine stopped answering");
          return { lines: byLimit(fen, limit), ms: 10 };
        },
        quit: () => {},
      };
    };
    return { createEngine, calls, started: () => started };
  }

  it("keeps the shallow result when the drop is under the threshold", async () => {
    const { createEngine, calls } = limitEngines();
    const { analyses } = await analyzeGames([job("g", 30, { uci: "d2d4" })], {
      createEngine,
      size: 1,
      limit: LIMIT,
      twoPass: { shallow: SHALLOW, threshold: smallDrop + 0.01 },
    });
    expect(calls).toEqual([{ fen: "before g 30", multiPv: 2, nodes: SHALLOW.nodes }]);
    expect(analyses[0]).toMatchObject({
      pass: "shallow",
      evalBefore: cp(30),
      evalAfter: cp(25),
      searches: 1,
      ms: 10,
      shallowMs: 10,
    });
    expect(analyses[0]!.shallowLines).toBeUndefined();
  });

  it("runs the full searches when the drop reaches the threshold", async () => {
    const { createEngine, calls } = limitEngines();
    const { analyses } = await analyzeGames([job("g", 30, { uci: "d2d4" })], {
      createEngine,
      size: 1,
      limit: LIMIT,
      twoPass: { shallow: SHALLOW, threshold: smallDrop },
    });
    expect(calls).toEqual([
      { fen: "before g 30", multiPv: 2, nodes: SHALLOW.nodes },
      { fen: "before g 30", multiPv: 2, nodes: LIMIT.nodes },
    ]);
    expect(analyses[0]).toMatchObject({ pass: "full", evalBefore: cp(40), evalAfter: cp(35) });
    // The upload needs the 10,000-node lines of ADR 0014, so the shallow lines stay.
    expect(analyses[0]!.lines).toEqual(byLimit("before g 30", LIMIT));
    expect(analyses[0]!.shallowLines).toEqual(byLimit("before g 30", SHALLOW));
  });

  it("adds the shallow time to the move time", async () => {
    const { createEngine, calls } = limitEngines();
    const { analyses } = await analyzeGames([job("g", 30, { uci: "g1f3" })], {
      createEngine,
      size: 1,
      limit: LIMIT,
      twoPass: { shallow: SHALLOW, threshold: 1 },
    });
    expect(calls.map((c) => [c.fen, c.nodes])).toEqual([
      ["before g 30", SHALLOW.nodes],
      ["after g 30", SHALLOW.nodes],
      ["before g 30", LIMIT.nodes],
      ["after g 30", LIMIT.nodes],
    ]);
    expect(analyses[0]).toMatchObject({
      pass: "full",
      evalAfter: cp(-200),
      searches: 2,
      afterMs: 10,
      ms: 40,
      shallowMs: 20,
    });
  });

  it("skips the engine for Lichess moves", async () => {
    const { createEngine, calls } = limitEngines();
    const lichess = { before: cp(10), after: cp(-40) };
    const { analyses } = await analyzeGames([job("g", 30, { lichess })], {
      createEngine,
      size: 1,
      limit: LIMIT,
      twoPass: { shallow: SHALLOW, threshold: 1 },
    });
    expect(calls).toEqual([]);
    expect(analyses[0]).toMatchObject({ source: "lichess", shallowMs: 0 });
    expect(analyses[0]?.pass).toBeUndefined();
  });

  it("retries the whole move on a new engine when the full search fails", async () => {
    let failures = 1;
    const { createEngine, calls, started } = limitEngines({
      fail: (fen, nodes) => fen === "before g 30" && nodes === LIMIT.nodes && failures-- > 0,
    });
    const { analyses, failed } = await analyzeGames([job("g", 30, { uci: "g1f3" })], {
      createEngine,
      size: 1,
      limit: LIMIT,
      twoPass: { shallow: SHALLOW, threshold: 1 },
    });
    expect(failed).toEqual([]);
    expect(started()).toBe(2);
    expect(analyses[0]).toMatchObject({ pass: "full", evalAfter: cp(-200) });
    // The retry starts again from the shallow search.
    expect(calls.filter((c) => c.nodes === SHALLOW.nodes)).toHaveLength(4);
  });

  it("marks the partial report ready only after a slow flagged move in game 20", async () => {
    // 21 games with 2 moves each. The last move of game 20 (g19) is flagged, and full searches are slow.
    const many = Array.from({ length: 42 }, (_, i) =>
      job(`g${Math.floor(i / 2)}`, 20 + (i % 2), i === 39 ? { uci: "g1f3" } : {}),
    );
    const { createEngine } = limitEngines({
      ticks: (nodes) => (nodes === LIMIT.nodes ? 50 : 1),
    });
    const progress: Progress[] = [];
    const { analyses } = await analyzeGames(many, {
      createEngine,
      size: 2,
      limit: LIMIT,
      twoPass: { shallow: SHALLOW, threshold: 1 },
      onProgress: (p) => progress.push(p),
    });
    expect(analyses[39]?.pass).toBe("full");
    // Game 21 finishes while the flagged move still runs. 20 games are done, but not the first 20.
    expect(progress.some((p) => p.gamesDone === PARTIAL_REPORT_GAMES && !p.partialReady)).toBe(
      true,
    );
    const firstReady = progress.find((p) => p.partialReady)!;
    expect(firstReady.movesDone).toBe(42);
  });
});

describe("analyzeGames with lines on Lichess moves", () => {
  const LINES = { nodes: 200 };
  const lichess = { before: cp(10), after: cp(-40) };

  type LimitCall = { fen: string; multiPv: number; nodes: number };

  // A fake engine that records the limit of each search. `fail` throws for a FEN.
  function lineEngines(fail: (fen: string) => boolean = () => false) {
    const calls: LimitCall[] = [];
    const createEngine = async (): Promise<Engine> => ({
      analyze: async (fen, limit, multiPv) => {
        calls.push({ fen, multiPv, nodes: "nodes" in limit ? limit.nodes : 0 });
        await Promise.resolve();
        if (fail(fen)) throw new Error("engine stopped answering");
        return { lines: twoLines(fen), ms: 10 };
      },
      quit: () => {},
    });
    return { createEngine, calls };
  }

  it("adds MultiPV 2 lines at the lines limit and keeps the Lichess evals", async () => {
    const { createEngine, calls } = lineEngines();
    const { analyses } = await analyzeGames([job("g", 30, { lichess })], {
      createEngine,
      size: 1,
      limit: LIMIT,
      lichessLines: LINES,
    });
    expect(calls).toEqual([{ fen: "before g 30", multiPv: 2, nodes: LINES.nodes }]);
    expect(analyses[0]).toMatchObject({
      source: "lichess",
      evalBefore: cp(10),
      evalAfter: cp(-40),
      lines: twoLines("before"),
      searches: 1,
      ms: 10,
    });
    expect(analyses[0]?.pass).toBeUndefined();
  });

  it("searches Lichess moves after every engine move", async () => {
    const { createEngine, calls } = lineEngines();
    await analyzeGames([job("g", 30, { lichess }), job("g", 32), job("h", 30)], {
      createEngine,
      size: 1,
      limit: LIMIT,
      lichessLines: LINES,
    });
    expect(calls.map((c) => c.fen)).toEqual(["before g 32", "before h 30", "before g 30"]);
  });

  it("does not wait for Lichess lines to mark the partial report ready", async () => {
    const { createEngine } = lineEngines();
    const progress: Progress[] = [];
    const many = Array.from({ length: 20 }, (_, i) => job(`g${i}`, 30, { lichess }));
    await analyzeGames(many, {
      createEngine,
      size: 1,
      limit: LIMIT,
      lichessLines: LINES,
      onProgress: (p) => progress.push(p),
    });
    expect(progress[0]).toMatchObject({ partialReady: true, linesDone: 0, linesTotal: 20 });
    expect(progress.at(-1)).toMatchObject({ movesDone: 20, linesDone: 20 });
  });

  it("keeps the Lichess evals without lines when the search fails twice", async () => {
    const { createEngine } = lineEngines((fen) => fen === "before g 30");
    const { analyses, failed } = await analyzeGames([job("g", 30, { lichess }), job("g", 32)], {
      createEngine,
      size: 1,
      limit: LIMIT,
      lichessLines: LINES,
    });
    expect(failed).toEqual([]);
    expect(analyses[0]).toMatchObject({ source: "lichess", evalBefore: cp(10), searches: 0 });
    expect(analyses[0]?.lines).toBeUndefined();
  });

  it("sends each analysis, and a Lichess move again with its lines", async () => {
    const { createEngine } = lineEngines();
    const seen: MoveAnalysis[] = [];
    await analyzeGames([job("g", 30, { lichess }), job("g", 32)], {
      createEngine,
      size: 1,
      limit: LIMIT,
      lichessLines: LINES,
      onAnalysis: (a) => seen.push(a),
    });
    expect(seen.map((a) => [a.ply, a.lines !== undefined])).toEqual([
      [30, false],
      [32, true],
      [30, true],
    ]);
  });
});
