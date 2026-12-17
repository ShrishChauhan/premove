import type { Eval, Line } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import { isOwnGameCorrect, isPuzzleMoveCorrect, ownGameScore } from "@/lib/session/judge";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const best: Line = { uci: "e2e4", eval: cp(0) };
const PAWN = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1";
// White mates with Ra8 or Re8.
const TWO_MATES = "6k1/5ppp/8/8/8/8/8/R3R1K1 w - - 0 1";
const PROMOTION = "8/4P3/8/8/8/8/k7/4K3 w - - 0 1";

describe("isOwnGameCorrect", () => {
  it("accepts the solution", () => {
    expect(isOwnGameCorrect(PAWN, "e2e4", "e2e4", best)).toBe("correct");
  });

  it("accepts another move under 5 points of drop and rejects 5 or more", () => {
    // 50 cp worse drops about 4.6 points. 60 cp worse drops about 5.5 points.
    expect(isOwnGameCorrect(PAWN, "e2e3", "e2e4", best, cp(-50))).toBe("correct");
    expect(isOwnGameCorrect(PAWN, "e2e3", "e2e4", best, cp(-60))).toBe("wrong");
  });

  it("asks for an engine search without the eval after the move", () => {
    expect(isOwnGameCorrect(PAWN, "e2e3", "e2e4", best)).toBe("needs-engine");
  });

  it("compares the promotion letter", () => {
    expect(isOwnGameCorrect(PROMOTION, "e7e8n", "e7e8q", best)).toBe("needs-engine");
    expect(isOwnGameCorrect(PROMOTION, "e7e8q", "e7e8q", best)).toBe("correct");
  });
});

describe("ownGameScore", () => {
  it("gives full credit within 2 points of the best", () => {
    expect(ownGameScore(0)).toBe(1);
    expect(ownGameScore(2)).toBe(1);
  });

  it("gives partial credit down to 0 at 5 points", () => {
    expect(ownGameScore(3.5)).toBeCloseTo(0.5);
    expect(ownGameScore(4.4)).toBeCloseTo(0.2);
    expect(ownGameScore(5)).toBe(0);
    expect(ownGameScore(12)).toBe(0);
  });

  it("treats a move better than the engine line as full credit", () => {
    expect(ownGameScore(-1)).toBe(1);
  });
});

describe("isPuzzleMoveCorrect", () => {
  it("accepts the stored move and rejects another", () => {
    expect(isPuzzleMoveCorrect(TWO_MATES, "a1a8", "a1a8", false)).toBe(true);
    expect(isPuzzleMoveCorrect(TWO_MATES, "a1a2", "a1a8", false)).toBe(false);
  });

  it("accepts another mate on the last move only", () => {
    expect(isPuzzleMoveCorrect(TWO_MATES, "e1e8", "a1a8", true)).toBe(true);
    expect(isPuzzleMoveCorrect(TWO_MATES, "e1e8", "a1a8", false)).toBe(false);
    expect(isPuzzleMoveCorrect(TWO_MATES, "a1a2", "a1a8", true)).toBe(false);
  });

  it("compares the promotion letter", () => {
    expect(isPuzzleMoveCorrect(PROMOTION, "e7e8n", "e7e8q", false)).toBe(false);
    expect(isPuzzleMoveCorrect(PROMOTION, "e7e8q", "e7e8q", false)).toBe(true);
  });
});
