import type { Eval, Line } from "@premove/chess-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Maia, MaiaResult } from "@/lib/maia/client";
import {
  chooseHumanMove,
  deviceGate,
  findHumanHint,
  GATE_KEY,
  type HintDeps,
  MATE_CP,
  moverCp,
  topMoves,
} from "@/lib/session/human-hint";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });
const line = (uci: string, value: Eval): Line => ({ uci, eval: value, pv: [uci] });

// White to move in the start position. Black to move after 1. e4.
const WHITE = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const BLACK = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
// Qc8 mates. Qc7 stalemates.
const STALEMATE = "k7/8/1K6/2Q5/8/8/8/8 w - - 0 1";

describe("moverCp", () => {
  it("reads centipawns from the mover's view", () => {
    expect(moverCp(cp(40), WHITE)).toBe(40);
    expect(moverCp(cp(40), BLACK)).toBe(-40);
  });

  it("scores a mate as 100,000 with its sign", () => {
    expect(moverCp(mate(3), WHITE)).toBe(MATE_CP);
    expect(moverCp(mate(-2), WHITE)).toBe(-MATE_CP);
    expect(moverCp(mate(3), BLACK)).toBe(-MATE_CP);
  });
});

describe("topMoves", () => {
  it("keeps the 3 likeliest moves, ties by move text", () => {
    const odds = [
      { uci: "g1f3", p: 0.2 },
      { uci: "e2e4", p: 0.3 },
      { uci: "d2d4", p: 0.2 },
      { uci: "c2c4", p: 0.1 },
      { uci: "b1c3", p: 0.2 },
    ];
    expect(topMoves(odds)).toEqual(["e2e4", "b1c3", "d2d4"]);
  });
});

describe("chooseHumanMove", () => {
  const best = line("e2e4", cp(30));
  const after = (entries: [string, Eval][]) => new Map(entries);

  it("keeps a move exactly 50 cp below the best and drops one at 51", () => {
    const top = ["d2d4"];
    expect(chooseHumanMove(WHITE, best, top, after([["d2d4", cp(-20)]]))).toBe("d2d4");
    expect(chooseHumanMove(WHITE, best, top, after([["d2d4", cp(-21)]]))).toBeUndefined();
  });

  it("prefers a confirmed move that differs from the engine best", () => {
    const top = ["e2e4", "g1f3", "d2d4"];
    const scores = after([
      ["e2e4", cp(30)],
      ["g1f3", cp(-100)],
      ["d2d4", cp(10)],
    ]);
    expect(chooseHumanMove(WHITE, best, top, scores)).toBe("d2d4");
  });

  it("takes the engine best when no other move is confirmed", () => {
    const top = ["g1f3", "e2e4"];
    const scores = after([
      ["g1f3", cp(-100)],
      ["e2e4", cp(30)],
    ]);
    expect(chooseHumanMove(WHITE, best, top, scores)).toBe("e2e4");
  });

  it("follows Maia's order among confirmed moves", () => {
    const top = ["g1f3", "d2d4"];
    const scores = after([
      ["g1f3", cp(0)],
      ["d2d4", cp(25)],
    ]);
    expect(chooseHumanMove(WHITE, best, top, scores)).toBe("g1f3");
  });

  it("lets a candidate that beats the item search become the best", () => {
    const top = ["g1f3", "d2d4"];
    const scores = after([
      ["g1f3", cp(200)],
      ["d2d4", cp(20)],
    ]);
    expect(chooseHumanMove(WHITE, best, top, scores)).toBe("g1f3");
    const onlyLow = after([
      ["d2d4", cp(20)],
      ["g1f3", cp(200)],
    ]);
    expect(chooseHumanMove(WHITE, best, ["d2d4"], onlyLow)).toBe("d2d4");
    expect(chooseHumanMove(WHITE, best, ["d2d4", "g1f3"], onlyLow)).toBe("g1f3");
  });

  it("reads Black's moves from Black's view", () => {
    const blackBest = line("e7e5", cp(-30));
    const scores = after([["c7c5", cp(10)]]);
    expect(chooseHumanMove(BLACK, blackBest, ["c7c5"], scores)).toBe("c7c5");
    const worse = after([["c7c5", cp(30)]]);
    expect(chooseHumanMove(BLACK, blackBest, ["c7c5"], worse)).toBeUndefined();
  });

  it("never confirms a move short of a mate the best line has", () => {
    const mating = line("c5c8", mate(1));
    expect(chooseHumanMove(STALEMATE, mating, ["c5c7"], after([["c5c7", cp(0)]]))).toBeUndefined();
  });

  it("gives none with no score or no candidate", () => {
    expect(chooseHumanMove(WHITE, best, ["d2d4"], after([]))).toBeUndefined();
    expect(chooseHumanMove(WHITE, best, [], after([]))).toBeUndefined();
  });
});

describe("deviceGate", () => {
  const store = (value: string | null) => ({
    getItem: (key: string) => (key === GATE_KEY ? value : null),
  });

  it("fails with no stored benchmark, which is every device today", () => {
    expect(deviceGate(store(null))).toBe(false);
    expect(deviceGate(undefined)).toBe(false);
  });

  it("fails a bad, old, slow or heavy result", () => {
    expect(deviceGate(store("{"))).toBe(false);
    expect(deviceGate(store(JSON.stringify({ v: 2, p95Ms: 40, memMb: 300 })))).toBe(false);
    expect(deviceGate(store(JSON.stringify({ v: 1, p95Ms: 150, memMb: 300 })))).toBe(false);
    expect(deviceGate(store(JSON.stringify({ v: 1, p95Ms: 40, memMb: 600 })))).toBe(false);
    expect(deviceGate(store(JSON.stringify({ v: 1, p95Ms: "40", memMb: 300 })))).toBe(false);
  });

  it("passes a fast and light result", () => {
    expect(deviceGate(store(JSON.stringify({ v: 1, p95Ms: 149, memMb: 599 })))).toBe(true);
  });

  it("fails when storage throws", () => {
    const broken = {
      getItem: () => {
        throw new Error("blocked");
      },
    };
    expect(deviceGate(broken)).toBe(false);
  });
});

describe("findHumanHint", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
  });

  const best = line("e2e4", cp(30));
  const odds = [
    { uci: "e2e4", p: 0.5 },
    { uci: "d2d4", p: 0.3 },
    { uci: "g1f3", p: 0.1 },
    { uci: "c2c4", p: 0.05 },
  ];
  const AFTER: Record<string, Line[]> = {
    e2e4: [line("e7e5", cp(30))],
    d2d4: [line("d7d5", cp(5))],
    g1f3: [line("d7d5", cp(-100))],
  };

  function setup(predict: () => Promise<MaiaResult>, overrides: Partial<HintDeps> = {}) {
    const maia: Maia = { predict: vi.fn(predict), close: vi.fn() };
    const searchAfter = vi.fn(async (_fen: string, uci: string) => AFTER[uci] ?? []);
    const deps: HintDeps = {
      config: { enabled: true, modelUrl: "/maia.onnx" },
      gate: () => true,
      maia: vi.fn(() => maia),
      budgetMs: 3000,
      ...overrides,
    };
    const input = { fen: WHITE, elo: 1500, best, engine: { searchAfter } };
    return { maia, searchAfter, deps, input };
  }
  const ok = async (): Promise<MaiaResult> => ({ status: "ok", moves: odds, ms: 5 });

  it("names the confirmed move that differs from the best", async () => {
    const { deps, input, maia, searchAfter } = setup(ok);
    expect(await findHumanHint(input, deps)).toEqual({ status: "ok", uci: "d2d4" });
    expect(maia.predict).toHaveBeenCalledWith(WHITE, 1500, 1500);
    expect(searchAfter.mock.calls.map((call) => call[1])).toEqual(["e2e4", "d2d4", "g1f3"]);
  });

  it("falls back on the kill switch, never starting Maia-2 or a search", async () => {
    const { deps, input, searchAfter } = setup(ok, { config: { enabled: false, modelUrl: "/m" } });
    expect(await findHumanHint(input, deps)).toEqual({ status: "fallback", reason: "off" });
    expect(deps.maia).not.toHaveBeenCalled();
    expect(searchAfter).not.toHaveBeenCalled();
  });

  it("reads the kill switch from the build settings by default", async () => {
    vi.stubEnv("NEXT_PUBLIC_MAIA_ENABLED", "false");
    vi.stubEnv("NEXT_PUBLIC_MAIA_MODEL_URL", "/m.onnx");
    const { input, searchAfter } = setup(ok);
    expect(await findHumanHint(input)).toEqual({ status: "fallback", reason: "off" });
    expect(searchAfter).not.toHaveBeenCalled();
  });

  it("falls back with no model URL", async () => {
    const { deps, input } = setup(ok, { config: { enabled: true, modelUrl: "" } });
    expect(await findHumanHint(input, deps)).toEqual({ status: "fallback", reason: "no-model" });
    expect(deps.maia).not.toHaveBeenCalled();
  });

  it("checks the device gate before Maia-2 starts", async () => {
    const { deps, input } = setup(ok, { gate: () => false });
    expect(await findHumanHint(input, deps)).toEqual({ status: "fallback", reason: "gate" });
    expect(deps.maia).not.toHaveBeenCalled();
  });

  it("falls back with no rating or no best line", async () => {
    const { deps, input } = setup(ok);
    const noRating = { status: "fallback", reason: "no-rating" };
    expect(await findHumanHint({ ...input, elo: null }, deps)).toEqual(noRating);
    expect(await findHumanHint({ ...input, best: undefined }, deps)).toEqual(noRating);
    expect(deps.maia).not.toHaveBeenCalled();
  });

  it("falls back when Maia-2 is unavailable or a search throws", async () => {
    const failed = { status: "fallback", reason: "failed" };
    const down = setup(async () => ({ status: "unavailable", reason: "failed" }));
    expect(await findHumanHint(down.input, down.deps)).toEqual(failed);
    const { deps, input } = setup(ok);
    const broken = { searchAfter: vi.fn(async () => Promise.reject(new Error("engine"))) };
    expect(await findHumanHint({ ...input, engine: broken }, deps)).toEqual(failed);
  });

  it("falls back when Maia-2 misses the time budget", async () => {
    vi.useFakeTimers();
    const { deps, input } = setup(() => new Promise(() => undefined));
    const answer = findHumanHint(input, deps);
    await vi.advanceTimersByTimeAsync(3000);
    expect(await answer).toEqual({ status: "fallback", reason: "slow" });
  });

  it("falls back when no top-3 move is confirmed", async () => {
    const far = [{ uci: "g1f3", p: 0.9 }];
    const { deps, input } = setup(async () => ({ status: "ok", moves: far, ms: 5 }));
    expect(await findHumanHint(input, deps)).toEqual({ status: "fallback", reason: "none" });
  });
});
