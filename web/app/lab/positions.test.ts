import { describe, expect, it } from "vitest";

import { type LichessGame, userPositions } from "@/app/lab/positions";

// 24 plies of a Ruy Lopez. Ply numbers below count half-moves from 0.
const MOVES =
  "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Nb8 d4 Nbd7 c4 c6 cxb5 axb5";

function game(extra: Partial<LichessGame> = {}): LichessGame {
  return {
    id: "abc12345",
    moves: MOVES,
    players: { white: { user: { id: "alice" } }, black: { user: { id: "bob" } } },
    ...extra,
  };
}

describe("userPositions", () => {
  it("returns White's positions from the middlegame ply", () => {
    const positions = userPositions(game({ division: { middle: 18 } }), "Alice");
    expect(positions.map((p) => p.ply)).toEqual([18, 20, 22]);
    // Before ply 18 White plays d4. The FEN is the position before that move.
    expect(positions[0]?.fen).toBe(
      "rnbq1rk1/2p1bppp/p2p1n2/1p2p3/4P3/1BP2N1P/PP1P1PP1/RNBQR1K1 w - - 1 10",
    );
    expect(positions[0]?.san).toBe("d4");
  });

  it("returns Black's positions for the black player", () => {
    const positions = userPositions(game({ division: { middle: 18 } }), "bob");
    expect(positions.map((p) => p.ply)).toEqual([19, 21, 23]);
  });

  it("starts at ply 20 when Lichess gives no division", () => {
    expect(userPositions(game(), "alice").map((p) => p.ply)).toEqual([20, 22]);
  });

  it("skips plies that already have a Lichess eval", () => {
    const analysis = Array.from({ length: 24 }, (_, ply) => (ply === 20 ? { eval: 30 } : {}));
    expect(userPositions(game({ analysis }), "alice").map((p) => p.ply)).toEqual([22]);
  });

  it("returns nothing for a user who did not play the game", () => {
    expect(userPositions(game(), "carol")).toEqual([]);
  });
});
