import { describe, expect, it } from "vitest";

import { parseBestMove, parseInfo, toWhiteEval } from "@/lib/engine/uci";

describe("parseInfo", () => {
  it("reads depth, score in centipawns, nodes and the PV", () => {
    const line =
      "info depth 12 seldepth 18 multipv 1 score cp 34 nodes 51234 nps 900000 time 57 pv e2e4 e7e5 g1f3";
    expect(parseInfo(line)).toEqual({
      depth: 12,
      multipv: 1,
      score: { cp: 34 },
      nodes: 51234,
      move: "e2e4",
      pv: ["e2e4", "e7e5", "g1f3"],
    });
  });

  it("reads a mate score", () => {
    const line = "info depth 20 multipv 1 score mate -3 nodes 900 pv h7h6";
    expect(parseInfo(line)?.score).toEqual({ mate: -3 });
  });

  it("reads the second MultiPV line and ignores bound words", () => {
    const line = "info depth 9 multipv 2 score cp -15 lowerbound nodes 4000 pv d2d4";
    expect(parseInfo(line)).toMatchObject({
      multipv: 2,
      score: { cp: -15 },
      move: "d2d4",
      pv: ["d2d4"],
    });
  });

  it("defaults multipv to 1 when the engine omits it", () => {
    expect(parseInfo("info depth 3 score cp 5 nodes 10 pv a2a3")?.multipv).toBe(1);
  });

  it("ignores info string lines and lines without a score", () => {
    expect(parseInfo("info string NNUE evaluation using nn-small.nnue")).toBeNull();
    expect(parseInfo("info depth 5 currmove e2e4 currmovenumber 1")).toBeNull();
    expect(parseInfo("readyok")).toBeNull();
  });
});

describe("parseBestMove", () => {
  it("reads the move and drops the ponder move", () => {
    expect(parseBestMove("bestmove e2e4 ponder e7e5")).toBe("e2e4");
  });

  it("returns null when there is no legal move", () => {
    expect(parseBestMove("bestmove (none)")).toBeNull();
  });

  it("returns undefined for other lines", () => {
    expect(parseBestMove("info depth 1 score cp 0 pv e2e4")).toBeUndefined();
  });
});

describe("toWhiteEval", () => {
  const WHITE_TO_MOVE = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  const BLACK_TO_MOVE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";

  it("keeps the score when White is to move", () => {
    expect(toWhiteEval({ cp: 34 }, WHITE_TO_MOVE)).toEqual({ kind: "cp", cp: 34 });
    expect(toWhiteEval({ mate: 3 }, WHITE_TO_MOVE)).toEqual({ kind: "mate", mate: 3 });
  });

  it("flips centipawns and mate when Black is to move", () => {
    expect(toWhiteEval({ cp: 34 }, BLACK_TO_MOVE)).toEqual({ kind: "cp", cp: -34 });
    expect(toWhiteEval({ mate: -2 }, BLACK_TO_MOVE)).toEqual({ kind: "mate", mate: 2 });
  });

  it("keeps mate 0 as 0", () => {
    expect(toWhiteEval({ mate: 0 }, BLACK_TO_MOVE)).toEqual({ kind: "mate", mate: 0 });
  });
});
