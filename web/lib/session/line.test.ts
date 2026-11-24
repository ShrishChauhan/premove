import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import {
  numberedLine,
  playPuzzleMove,
  refutationSteps,
  startPuzzle,
  toSan,
} from "@/lib/session/line";

// 1. Re8 Rxe8 2. Rxe8 mate.
const EPD = "5rk1/5ppp/8/8/8/8/4RPPP/4R1K1 w - -";
const SOLUTION = ["e2e8", "f8e8", "e1e8"];
const BLACK_TO_MOVE = "6k1/R4ppp/8/8/8/8/5PPP/6K1 b - - 0 1";
const START = new Chess().fen();

describe("puzzle line", () => {
  it("steps user, reply, user and ends solved", () => {
    const start = startPuzzle(EPD, SOLUTION);
    expect(start.index).toBe(0);
    const first = playPuzzleMove(start, "e2e8");
    expect(first.result).toBe("correct");
    if (first.result !== "correct") return;
    expect(first.reply).toBe("Rxe8");
    expect(first.state.index).toBe(2);
    expect(playPuzzleMove(first.state, "e1e8").result).toBe("solved");
  });

  it("leaves the state unchanged after a wrong move", () => {
    const start = startPuzzle(EPD, SOLUTION);
    expect(playPuzzleMove(start, "h2h3")).toEqual({ result: "wrong", state: start });
  });
});

describe("toSan and numberedLine", () => {
  it("converts UCI to SAN", () => {
    expect(toSan(START, ["g1f3", "d7d5", "c2c4"])).toEqual(["Nf3", "d5", "c4"]);
  });

  it("numbers a line from White", () => {
    expect(numberedLine(START, ["g1f3", "d7d5", "c2c4"])).toBe("1. Nf3 d5 2. c4");
  });

  it("starts with 1... when Black moves first", () => {
    expect(numberedLine(BLACK_TO_MOVE, ["g8f8", "a7a8"])).toBe("1... Kf8 2. Ra8+");
  });
});

describe("refutationSteps", () => {
  it("gives one step per ply with matching SAN", () => {
    const steps = refutationSteps(START, ["e2e4", "e7e5", "g1f3"]);
    expect(steps.map((s) => s.san)).toEqual(["e4", "e5", "Nf3"]);
    expect(new Chess(steps[2]?.fen).get("f3")).toEqual({ type: "n", color: "w" });
  });
});
