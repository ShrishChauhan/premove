import type { Eval, Line } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import { findThreat, nullMoveFen, THREAT_CP } from "@/lib/session/null-move";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });
const line = (uci: string, value: Eval): Line => ({ uci, eval: value, pv: [uci] });

// White to move. Black threatens Ra1 mate on the back rank.
const WHITE_TO_MOVE = "6k1/5ppp/8/8/8/8/r4PPP/6K1 w - - 0 1";
// Black to move. White threatens Ra8 mate on the back rank.
const BLACK_TO_MOVE = "6k1/R4ppp/8/8/8/8/5PPP/6K1 b - - 0 1";

describe("nullMoveFen", () => {
  it("swaps the side to move, clears en passant and keeps castling", () => {
    const fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2";
    expect(nullMoveFen(fen)).toBe("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2");
  });

  it("gives undefined when the side to move is in check", () => {
    expect(nullMoveFen("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")).toBeUndefined();
  });
});

describe("findThreat", () => {
  it("finds a mate threat with its SAN", () => {
    const threat = findThreat(WHITE_TO_MOVE, line("h2h3", cp(-50)), [line("a2a1", mate(-1))]);
    expect(threat).toEqual({ uci: "a2a1", san: "Ra1#", mate: true });
  });

  it("needs a gain of THREAT_CP or more", () => {
    expect(THREAT_CP).toBe(200);
    const real = line("h2h3", cp(-50));
    expect(findThreat(WHITE_TO_MOVE, real, [line("a2a1", cp(-249))])).toBeUndefined();
    expect(findThreat(WHITE_TO_MOVE, real, [line("a2a1", cp(-250))])).toEqual({
      uci: "a2a1",
      san: "Ra1#",
      mate: false,
    });
  });

  it("works with Black to move", () => {
    const real = line("h7h6", cp(0));
    expect(findThreat(BLACK_TO_MOVE, real, [line("a7a8", mate(1))])?.mate).toBe(true);
    expect(findThreat(BLACK_TO_MOVE, real, [line("a7a8", cp(200))])?.san).toBe("Ra8#");
    expect(findThreat(BLACK_TO_MOVE, real, [line("a7a8", cp(199))])).toBeUndefined();
  });

  it("gives no threat when the mover has mate", () => {
    const real = line("h2h3", mate(2));
    expect(findThreat(WHITE_TO_MOVE, real, [line("a2a1", mate(-1))])).toBeUndefined();
  });

  it("gives a threat for a null-move mate when the mover is already mated", () => {
    const real = line("h2h3", mate(-3));
    expect(findThreat(WHITE_TO_MOVE, real, [line("a2a1", mate(-1))])?.mate).toBe(true);
  });

  it("gives no threat for a null-move mate by the mover, a cp line or no line", () => {
    expect(findThreat(WHITE_TO_MOVE, line("h2h3", cp(0)), [line("a2a1", mate(2))])).toBeUndefined();
    expect(findThreat(WHITE_TO_MOVE, line("h2h3", mate(-3)), [line("a2a1", cp(-900))])).toBe(
      undefined,
    );
    expect(findThreat(WHITE_TO_MOVE, line("h2h3", cp(0)), [])).toBeUndefined();
  });
});
