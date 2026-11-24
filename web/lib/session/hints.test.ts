import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { hint1, hint2, hint3, isForcing } from "@/lib/session/hints";

const START = new Chess().fen();
const IN_CHECK = "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1";
const BACK_RANK = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1";
const PROMOTION = "8/4P3/8/8/8/8/k7/4K3 w - - 0 1";
const threat = { uci: "a2a1", san: "Ra1#", mate: true };

describe("isForcing", () => {
  it("flags captures, checks and promotions", () => {
    expect(isForcing(IN_CHECK, "e1e2")).toBe(true);
    expect(isForcing(BACK_RANK, "a1a8")).toBe(true);
    expect(isForcing(PROMOTION, "e7e8q")).toBe(true);
    expect(isForcing(START, "g1f3")).toBe(false);
  });
});

describe("hint1", () => {
  it("asks about the threat when one exists", () => {
    expect(hint1(START, "g1f3", threat)).toBe("What does your opponent threaten?");
  });

  it("asks about checks and captures for a forcing best move, also in check", () => {
    expect(hint1(IN_CHECK, "e1e2", undefined)).toBe("Which checks and captures do you have?");
    expect(hint1(PROMOTION, "e7e8q", undefined)).toBe("Which checks and captures do you have?");
  });

  it("asks about the least active piece for a quiet best move", () => {
    expect(hint1(START, "g1f3", undefined)).toBe("Which of your pieces does the least?");
  });
});

describe("hint2", () => {
  it("names the piece on the from-square", () => {
    expect(hint2(START, "b1c3")).toBe("What can your knight on b1 do?");
    expect(hint2(START, "c1d2")).toBe("What can your bishop on c1 do?");
    expect(hint2(START, "a1a2")).toBe("What can your rook on a1 do?");
    expect(hint2(START, "d1d2")).toBe("What can your queen on d1 do?");
    expect(hint2(START, "e1e2")).toBe("What can your king on e1 do?");
    expect(hint2(START, "e2e4")).toBe("What can your pawn on e2 do?");
  });
});

describe("hint3", () => {
  it("shows the engine line", () => {
    expect(hint3(START, ["g1f3", "d7d5", "c2c4"])).toBe("The engine plays 1. Nf3 d5 2. c4.");
  });
});
