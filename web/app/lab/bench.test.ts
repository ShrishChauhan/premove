import { describe, expect, it } from "vitest";

import { agreement, summarize } from "@/app/lab/bench";
import type { Score } from "@/lib/engine/uci";

describe("summarize", () => {
  it("returns count, positions per second, median and p95", () => {
    const times = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
    expect(summarize(times, 500)).toEqual({
      count: 10,
      positionsPerSecond: 20,
      medianMs: 55,
      p95Ms: 100,
    });
  });

  it("returns zeros for an empty run", () => {
    expect(summarize([], 0)).toEqual({ count: 0, positionsPerSecond: 0, medianMs: 0, p95Ms: 0 });
  });
});

describe("agreement", () => {
  const at = (bestMove: string, score: Score) => ({
    bestMove,
    lines: [{ depth: 10, multipv: 1, score, nodes: 1, move: bestMove }],
    ms: 1,
  });

  it("counts best-move matches and top evals more than 50 cp apart", () => {
    const run = [at("e2e4", { cp: 20 }), at("d2d4", { cp: 100 }), at("g1f3", { mate: 3 })];
    const reference = [at("e2e4", { cp: 60 }), at("e2e4", { cp: 30 }), at("g1f3", { cp: 400 })];
    expect(agreement(run, reference)).toEqual({
      positions: 3,
      bestMoveMatch: 2 / 3,
      evalGapOver50: 2 / 3,
    });
  });

  it("treats mates of the same sign as equal", () => {
    expect(agreement([at("a", { mate: 2 })], [at("a", { mate: 5 })]).evalGapOver50).toBe(0);
  });
});
