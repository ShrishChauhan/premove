import type { Eval, Line } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import { lineFacts, positionFacts, whyCheck, type WhyInput } from "@/lib/session/why";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });
const line = (value: Eval, pv: string[]): Line => ({ uci: pv[0] ?? "", eval: value, pv });
const threat = { uci: "a2a1", san: "Ra1#", mate: true };
// The stored solution agrees with the engine's best move unless a test says otherwise.
const ask = (input: Omit<WhyInput, "solution">) =>
  whyCheck({ ...input, solution: [input.lines[0]?.uci ?? ""] });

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
// e8=Q wins. The king has h7, so no move mates at once, and nothing hangs.
const PROMOTE_ONLY = "6k1/4Ppp1/7p/8/8/8/5PPP/6K1 w - - 0 1";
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

describe("positionFacts with the stored solution", () => {
  it("adds the facts of the stored line", () => {
    const lines = [line(mate(1), ["f6g7"])];
    expect(positionFacts(FORK, lines)).toEqual(new Set(["mate"]));
    expect(positionFacts(FORK, lines, undefined, ["d4c6", "a7a8", "c6b4"])).toEqual(
      new Set(["mate", "material"]),
    );
  });

  it("adds mate when a legal move mates at once", () => {
    expect(positionFacts(BACK_RANK, [BACK_RANK_QUIET])).toEqual(new Set(["mate"]));
  });
});

describe("whyCheck", () => {
  it("gives no check on a position that is not critical", () => {
    const lines = [line(cp(50), ["h2h3"]), line(cp(40), ["g2g3"])];
    expect(ask({ fen: BACK_RANK, lines, seed: "a" })).toBeUndefined();
  });

  it("answers mate for a mate line", () => {
    const check = ask({ fen: BACK_RANK, lines: BACK_RANK_LINES, seed: "a" });
    expect(check?.answer).toBe("mate");
    expect(new Set(check?.choices)).toEqual(new Set(["mate", "promotes", "material"]));
  });

  it("answers promotes for a promoting line, though the new queen also gains material", () => {
    const lines = [line(cp(900), ["e7e8q", "g8h7"]), line(cp(0), ["h2h3"])];
    const check = ask({ fen: PROMOTE_ONLY, lines, seed: "a" });
    expect(check?.answer).toBe("promotes");
    expect(new Set(check?.choices)).toEqual(new Set(["promotes", "mate", "stops-threat"]));
  });

  it("never offers mate when a legal move mates at once", () => {
    // Ra8 mates, though no engine line shows it. Material is in the line too.
    const lines = [line(cp(900), ["c7c8q", "g8h7"]), line(cp(0), ["h2h3"])];
    expect(ask({ fen: PROMOTION, lines, seed: "a" })).toBeUndefined();
  });

  it("gives no check when the stored solution starts with another move", () => {
    const input = { fen: BACK_RANK, lines: BACK_RANK_LINES, seed: "a" };
    expect(whyCheck({ ...input, solution: ["h2h3"] })).toBeUndefined();
    expect(whyCheck({ ...input, solution: ["a7a8"] })?.answer).toBe("mate");
  });

  it("never answers mate when the line does not replay to checkmate", () => {
    // The engine says mate, but the line stops short. Mate is then neither answer nor choice.
    const lines = [line(mate(2), ["d1d8", "g8g7"]), line(cp(-800), ["h2h3"])];
    const check = ask({ fen: HANGING_QUEEN, lines, seed: "a" });
    expect(check?.answer).toBe("material");
    expect(new Set(check?.choices)).toEqual(new Set(["material", "promotes", "stops-threat"]));
  });

  it("answers material for a line that wins the queen", () => {
    const check = ask({ fen: HANGING_QUEEN, lines: HANGING_QUEEN_LINES, seed: "a" });
    expect(check?.answer).toBe("material");
  });

  it("never offers material when the second line wins material", () => {
    const check = ask({ fen: FORK, lines: FORK_LINES, seed: "a" });
    expect(check?.answer).toBe("mate");
    expect(new Set(check?.choices)).toEqual(new Set(["mate", "stops-threat", "promotes"]));
  });

  it("never offers a stopped threat when a threat exists", () => {
    const check = ask({
      fen: HANGING_QUEEN,
      lines: HANGING_QUEEN_LINES,
      threatBefore: threat,
      threatAfter: threat,
      seed: "a",
    });
    expect(new Set(check?.choices)).toEqual(new Set(["material", "mate", "promotes"]));
  });

  it("never offers promotion when a legal promotion exists", () => {
    const check = ask({ fen: PROMOTION, lines: PROMOTION_LINES, seed: "a" });
    expect(new Set(check?.choices)).toEqual(new Set(["mate", "material", "stops-threat"]));
  });

  it("gives no check with fewer than 2 false facts or no true fact", () => {
    const fewer = { fen: PROMOTION, lines: PROMOTION_LINES, threatBefore: threat, seed: "a" };
    expect(ask(fewer)).toBeUndefined();
    const quiet = [line(cp(0), ["h2h3"]), line(cp(-900), ["g1f1"])];
    expect(ask({ fen: BACK_RANK, lines: quiet, seed: "a" })).toBeUndefined();
  });

  it("builds the Playwright check: mate, with promotes and material false", () => {
    // web/e2e/why-check.spec.ts. Black is a pawn up, so the quiet lines are worse.
    const fen = "6k1/2p2ppp/2r5/8/8/8/5PPP/R5K1 w - - 0 1";
    const lines = [line(mate(1), ["a1a8"]), line(cp(-120), ["h2h3", "c6c2"])];
    const check = whyCheck({ fen, lines, solution: ["a1a8"], seed: "a" });
    expect(check?.answer).toBe("mate");
    expect(new Set(check?.choices)).toEqual(new Set(["mate", "promotes", "material"]));
  });

  it("gives the same order for the same seed", () => {
    const input = { fen: BACK_RANK, lines: BACK_RANK_LINES, seed: "item-7" };
    expect(ask(input)).toEqual(ask(input));
  });
});
