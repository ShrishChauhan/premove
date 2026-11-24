import type { Eval, Line } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import { lineFacts, positionFacts, whyCheck } from "@/lib/session/why";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });
const line = (value: Eval, pv: string[]): Line => ({ uci: pv[0] ?? "", eval: value, pv });
const threat = { uci: "a2a1", san: "Ra1#", mate: true };

// Ra8 mates. No black piece hangs and no promotion exists.
const BACK_RANK = "6k1/R4ppp/8/8/8/8/5PPP/6K1 w - - 0 1";
const BACK_RANK_MATE = line(mate(1), ["a7a8"]);
const BACK_RANK_QUIET = line(cp(0), ["h2h3"]);
const BACK_RANK_LINES = [BACK_RANK_MATE, BACK_RANK_QUIET];
// Rxd8+ takes a hanging queen.
const HANGING_QUEEN = "3q2k1/5p1p/6p1/8/8/8/5PPP/3R2K1 w - - 0 1";
const TAKE_QUEEN = line(cp(900), ["d1d8", "g8g7"]);
const HANGING_QUEEN_LINES = [TAKE_QUEEN, line(cp(-800), ["h2h3"])];
// Qg7 mates. The second line forks both rooks with Nc6. No black piece hangs now.
const FORK = "6k1/r4p1p/5QpB/8/1r1N4/8/5PPP/6K1 w - - 0 1";
const KNIGHT_FORK = line(cp(300), ["d4c6", "a7a8", "c6b4"]);
const FORK_LINES = [line(mate(1), ["f6g7"]), KNIGHT_FORK];
// Ra8 mates. The c7 pawn can promote, but no line promotes.
const PROMOTION = "6k1/2P2ppp/8/8/8/8/5PPP/R5K1 w - - 0 1";
const PROMOTION_LINES = [line(mate(1), ["a1a8"]), line(cp(0), ["h2h3"])];

describe("lineFacts", () => {
  it("finds mate, material over 6 plies and promotion", () => {
    expect(lineFacts(BACK_RANK, BACK_RANK_MATE)).toEqual(new Set(["mate"]));
    expect(lineFacts(HANGING_QUEEN, TAKE_QUEEN)).toEqual(new Set(["material"]));
    expect(lineFacts(FORK, KNIGHT_FORK)).toEqual(new Set(["material"]));
    // The new queen also counts as material.
    expect(lineFacts(PROMOTION, line(cp(900), ["c7c8q"]))).toEqual(
      new Set(["material", "promotes"]),
    );
  });

  it("finds a stopped threat only when the threat is gone after the reply", () => {
    expect(lineFacts(BACK_RANK, BACK_RANK_QUIET, threat, undefined)).toEqual(
      new Set(["stops-threat"]),
    );
    expect(lineFacts(BACK_RANK, BACK_RANK_QUIET, threat, threat)).toEqual(new Set());
  });
});

describe("positionFacts", () => {
  it("adds facts of every line and of the board", () => {
    expect(positionFacts(FORK, FORK_LINES)).toEqual(new Set(["mate", "material"]));
    expect(positionFacts(HANGING_QUEEN, [line(cp(-800), ["h2h3"])])).toEqual(new Set(["material"]));
    expect(positionFacts(PROMOTION, PROMOTION_LINES)).toEqual(new Set(["mate", "promotes"]));
    expect(positionFacts(BACK_RANK, BACK_RANK_LINES, threat)).toEqual(
      new Set(["mate", "stops-threat"]),
    );
  });
});

describe("whyCheck", () => {
  it("gives no check on a position that is not critical", () => {
    const lines = [line(cp(50), ["h2h3"]), line(cp(40), ["g2g3"])];
    expect(whyCheck({ fen: BACK_RANK, lines, seed: "a" })).toBeUndefined();
  });

  it("answers mate for a mate line", () => {
    const check = whyCheck({ fen: BACK_RANK, lines: BACK_RANK_LINES, seed: "a" });
    expect(check?.answer).toBe("mate");
    expect(new Set(check?.choices)).toEqual(new Set(["mate", "promotes", "material"]));
  });

  it("answers promotes for a promoting line, though the new queen also gains material", () => {
    const lines = [line(cp(900), ["c7c8q", "g8h7"]), line(cp(0), ["h2h3"])];
    const check = whyCheck({ fen: PROMOTION, lines, seed: "a" });
    expect(check?.answer).toBe("promotes");
    expect(new Set(check?.choices)).toEqual(new Set(["promotes", "mate", "stops-threat"]));
  });

  it("answers material for a line that wins the queen", () => {
    const check = whyCheck({ fen: HANGING_QUEEN, lines: HANGING_QUEEN_LINES, seed: "a" });
    expect(check?.answer).toBe("material");
  });

  it("never offers material when the second line wins material", () => {
    const check = whyCheck({ fen: FORK, lines: FORK_LINES, seed: "a" });
    expect(check?.answer).toBe("mate");
    expect(new Set(check?.choices)).toEqual(new Set(["mate", "stops-threat", "promotes"]));
  });

  it("never offers a stopped threat when a threat exists", () => {
    const check = whyCheck({
      fen: HANGING_QUEEN,
      lines: HANGING_QUEEN_LINES,
      threatBefore: threat,
      threatAfter: threat,
      seed: "a",
    });
    expect(new Set(check?.choices)).toEqual(new Set(["material", "mate", "promotes"]));
  });

  it("never offers promotion when a legal promotion exists", () => {
    const check = whyCheck({ fen: PROMOTION, lines: PROMOTION_LINES, seed: "a" });
    expect(new Set(check?.choices)).toEqual(new Set(["mate", "material", "stops-threat"]));
  });

  it("gives no check with fewer than 2 false facts or no true fact", () => {
    const fewer = { fen: PROMOTION, lines: PROMOTION_LINES, threatBefore: threat, seed: "a" };
    expect(whyCheck(fewer)).toBeUndefined();
    const quiet = [line(cp(0), ["h2h3"]), line(cp(-900), ["g1f1"])];
    expect(whyCheck({ fen: BACK_RANK, lines: quiet, seed: "a" })).toBeUndefined();
  });

  it("gives the same order for the same seed", () => {
    const input = { fen: BACK_RANK, lines: BACK_RANK_LINES, seed: "item-7" };
    expect(whyCheck(input)).toEqual(whyCheck(input));
  });
});
