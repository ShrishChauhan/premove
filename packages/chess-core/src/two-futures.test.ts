import { describe, expect, it } from "vitest";

import { twoFutures } from "./two-futures";
import type { Eval, Line } from "./types";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const line = (value: Eval, pv: string[]): Line => ({ uci: pv[0]!, eval: value, pv });

const WHITE = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const BLACK = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";

describe("twoFutures", () => {
  it("takes the first line as the best future", () => {
    const lines = [line(cp(0), ["e2e4", "e7e5"]), line(cp(-20), ["a2a3", "e7e5"])];
    const after = line(cp(-300), ["e7e5", "g1f3"]);
    const result = twoFutures({ fen: WHITE, played: "f2f3", lines, after });
    expect(result?.best.moves).toEqual(["e2e4", "e7e5"]);
    expect(result?.played.moves).toEqual(["f2f3", "e7e5", "g1f3"]);
    expect(result?.best.win).toBeCloseTo(50);
    expect(result?.played.win).toBeLessThan(30);
  });

  it("takes MultiPV 2 when the played move is best", () => {
    const lines = [line(cp(30), ["e2e4", "e7e5"]), line(cp(20), ["d2d4", "d7d5"])];
    const after = line(cp(30), ["e7e5"]);
    const result = twoFutures({ fen: WHITE, played: "e2e4", lines, after });
    expect(result?.best.moves).toEqual(["d2d4", "d7d5"]);
    expect(result?.played.moves).toEqual(["e2e4", "e7e5"]);
  });

  it("keeps 6 plies at most", () => {
    const long = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6"];
    const lines = [line(cp(30), long)];
    const after = line(cp(-50), long.slice(1));
    const result = twoFutures({ fen: WHITE, played: "d2d4", lines, after });
    expect(result?.best.moves).toHaveLength(6);
    expect(result?.played.moves).toEqual(["d2d4", ...long.slice(1, 6)]);
  });

  it("uses the first move of a line with no pv", () => {
    const lines: Line[] = [{ uci: "e2e4", eval: cp(30) }];
    const after: Line = { uci: "e7e5", eval: cp(0) };
    const result = twoFutures({ fen: WHITE, played: "d2d4", lines, after });
    expect(result?.best.moves).toEqual(["e2e4"]);
    expect(result?.played.moves).toEqual(["d2d4", "e7e5"]);
  });

  it("gives win chances for the mover when Black moves", () => {
    const lines = [line(cp(-300), ["e7e5"])];
    const after = line(cp(300), ["g1f3"]);
    const result = twoFutures({ fen: BLACK, played: "f7f6", lines, after });
    expect(result?.best.win).toBeGreaterThan(70);
    expect(result?.played.win).toBeLessThan(30);
  });

  it("gives nothing when the played move is best and no second line exists", () => {
    const lines = [line(cp(30), ["e2e4"])];
    const after = line(cp(30), ["e7e5"]);
    expect(twoFutures({ fen: WHITE, played: "e2e4", lines, after })).toBeUndefined();
  });

  it("gives nothing with no line after the played move", () => {
    const lines = [line(cp(30), ["e2e4"])];
    expect(twoFutures({ fen: WHITE, played: "d2d4", lines })).toBeUndefined();
  });
});
