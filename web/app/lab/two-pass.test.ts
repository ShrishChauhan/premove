import type { AnalysisJob, Eval } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import {
  type PassResult,
  MIN_CONFIDENT_ERRORS,
  moverDrop,
  simulateTwoPass,
  winChance,
} from "@/app/lab/two-pass";
import { type MoveAnalysis, PARTIAL_REPORT_GAMES } from "@/lib/engine/pool";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });

// Only the side-to-move field of a FEN matters here.
const WHITE_FEN = "8/8/8/8/8/8/8/8 w - - 0 1";
const BLACK_FEN = "8/8/8/8/8/8/8/8 b - - 0 1";

function job(gameId: string, ply: number, side: "w" | "b" = "w"): AnalysisJob {
  const [before, after] = side === "w" ? [WHITE_FEN, BLACK_FEN] : [BLACK_FEN, WHITE_FEN];
  return { gameId, ply, uci: "e2e4", fenBefore: before, fenAfter: after };
}

// An engine analysis of a White move: the eval before is 0 cp, the eval after is `after`.
function analysis(
  gameId: string,
  ply: number,
  after: number,
  ms = 100,
  source: MoveAnalysis["source"] = "engine",
): MoveAnalysis {
  return {
    gameId,
    ply,
    source,
    evalBefore: cp(0),
    evalAfter: cp(after),
    ms,
    searches: 1,
    afterMs: 0,
  };
}

const pass = (analyses: MoveAnalysis[], totalSeconds: number, partialSeconds?: number) =>
  ({ analyses, totalSeconds, partialSeconds }) satisfies PassResult;

// Centipawn evals after a White move from 0 cp. They drop the win chance by about 0, 7, 13 and 21 points.
const NO_DROP = 0;
const INACCURACY = -80;
const MISTAKE = -140;
const BLUNDER = -250;

describe("winChance", () => {
  it("is 50 at 0 cp", () => {
    expect(winChance(cp(0), "white")).toBe(50);
  });

  it("is symmetric around 50", () => {
    expect(winChance(cp(300), "white")).toBeCloseTo(75.11, 1);
    expect(winChance(cp(-300), "white")).toBeCloseTo(24.89, 1);
  });

  it("gives 100 and 0 for mates", () => {
    expect(winChance(mate(3), "black")).toBe(100);
    expect(winChance(mate(-3), "white")).toBe(0);
  });

  it("resolves mate 0 with the side to move", () => {
    expect(winChance(mate(0), "white")).toBe(0);
    expect(winChance(mate(0), "black")).toBe(100);
  });
});

describe("moverDrop", () => {
  it("is positive when a White move loses win chance", () => {
    expect(moverDrop(job("g", 21), analysis("g", 21, -300))).toBeCloseTo(25.11, 1);
  });

  it("is positive when a Black move loses win chance", () => {
    const black = { ...analysis("g", 22, 300), evalBefore: cp(0) };
    expect(moverDrop(job("g", 22, "b"), black)).toBeCloseTo(25.11, 1);
  });

  it("is 0 for a move that mates", () => {
    const mating = { ...analysis("g", 21, 0), evalBefore: mate(1), evalAfter: mate(0) };
    expect(moverDrop(job("g", 21), mating)).toBe(0);
  });

  it("matches the test evals to the error levels", () => {
    const drop = (after: number) => moverDrop(job("g", 21), analysis("g", 21, after));
    expect(drop(INACCURACY)).toBeGreaterThanOrEqual(5);
    expect(drop(INACCURACY)).toBeLessThan(10);
    expect(drop(MISTAKE)).toBeGreaterThanOrEqual(10);
    expect(drop(MISTAKE)).toBeLessThan(15);
    expect(drop(BLUNDER)).toBeGreaterThanOrEqual(15);
  });
});

describe("simulateTwoPass", () => {
  const jobs = [job("a", 21), job("a", 23), job("b", 21), job("b", 23)];
  const reference = pass(
    [
      analysis("a", 21, NO_DROP, 100),
      analysis("a", 23, INACCURACY, 200),
      analysis("b", 21, MISTAKE, 300),
      analysis("b", 23, BLUNDER, 400),
    ],
    100,
    60,
  );

  it("flags every move at threshold 0", () => {
    const shallow = pass(reference.analyses, 10, 6);
    const row = simulateTwoPass({ jobs, shallow, reference, threshold: 0 });
    expect(row.flaggedShare).toBe(1);
    expect(row.recall).toEqual({ inaccuracy: 1, mistake: 1, blunder: 1 });
    expect(row.projectedTotalSeconds).toBeCloseTo(110);
    expect(row.projectedPartialSeconds).toBeCloseTo(66);
  });

  it("counts errors at each level, including worse ones", () => {
    const row = simulateTwoPass({ jobs, shallow: reference, reference, threshold: 3 });
    expect(row.errors).toEqual({ inaccuracy: 3, mistake: 2, blunder: 1 });
  });

  it("measures recall, flagged share and projected time", () => {
    // The shallow pass sees the inaccuracy and the mistake, and misses the blunder.
    const shallow = pass(
      [
        analysis("a", 21, NO_DROP),
        analysis("a", 23, INACCURACY),
        analysis("b", 21, MISTAKE),
        analysis("b", 23, NO_DROP),
      ],
      20,
      12,
    );
    const row = simulateTwoPass({ jobs, shallow, reference, threshold: 3 });
    expect(row.flaggedShare).toBe(0.5);
    expect(row.recall).toEqual({ inaccuracy: 2 / 3, mistake: 1 / 2, blunder: 0 });
    // Flagged reference time: 200 + 300 of 1,000 ms.
    expect(row.projectedTotalSeconds).toBeCloseTo(20 + 100 * 0.5);
    expect(row.projectedPartialSeconds).toBeCloseTo(12 + 60 * 0.5);
  });

  it("projects the partial time from the first 20 games only", () => {
    const ids = Array.from({ length: PARTIAL_REPORT_GAMES + 1 }, (_, i) => `g${i}`);
    const many = ids.map((id) => job(id, 21));
    // Only the last game, outside the partial report, has an error.
    const ref = pass(
      ids.map((id, i) => analysis(id, 21, i === ids.length - 1 ? BLUNDER : NO_DROP)),
      100,
      50,
    );
    const row = simulateTwoPass({ jobs: many, shallow: ref, reference: ref, threshold: 3 });
    expect(row.projectedPartialSeconds).toBeCloseTo(50);
    expect(row.projectedTotalSeconds).toBeCloseTo(100 + 100 / ids.length);
  });

  it("ignores Lichess moves and gives null recall without errors", () => {
    const lichess = analysis("a", 23, BLUNDER, 0, "lichess");
    const ref = pass([analysis("a", 21, NO_DROP), lichess], 10, 10);
    const row = simulateTwoPass({ jobs, shallow: ref, reference: ref, threshold: 3 });
    expect(row.errors).toEqual({ inaccuracy: 0, mistake: 0, blunder: 0 });
    expect(row.recall).toEqual({ inaccuracy: null, mistake: null, blunder: null });
    expect(row.flaggedShare).toBe(0);
  });

  it("marks levels with few reference errors as low confidence", () => {
    const row = simulateTwoPass({ jobs, shallow: reference, reference, threshold: 3 });
    expect(MIN_CONFIDENT_ERRORS).toBe(20);
    expect(row.lowConfidence).toEqual({ inaccuracy: true, mistake: true, blunder: true });

    const ids = Array.from({ length: MIN_CONFIDENT_ERRORS }, (_, i) => `g${i}`);
    const ref = pass(
      ids.map((id) => analysis(id, 21, BLUNDER)),
      10,
    );
    const many = ids.map((id) => job(id, 21));
    const enough = simulateTwoPass({ jobs: many, shallow: ref, reference: ref, threshold: 3 });
    expect(enough.lowConfidence).toEqual({ inaccuracy: false, mistake: false, blunder: false });
    expect(enough.projectedPartialSeconds).toBeUndefined();
  });
});
