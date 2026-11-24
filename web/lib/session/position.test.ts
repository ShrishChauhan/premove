import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { moverView, playUci, seededOrder, sideToMove, toFen } from "@/lib/session/position";

const BLACK_TO_MOVE = "6k1/R4ppp/8/8/8/8/5PPP/6K1 b - - 0 1";

describe("toFen", () => {
  it("turns an EPD into a FEN that chess.js loads", () => {
    const fen = toFen("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3");
    expect(fen).toBe("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1");
    expect(new Chess(fen).turn()).toBe("b");
  });
});

describe("sideToMove and moverView", () => {
  it("reads the side to move", () => {
    expect(sideToMove(BLACK_TO_MOVE)).toBe("black");
    expect(sideToMove(new Chess().fen())).toBe("white");
  });

  it("flips the sign for Black and keeps the eval kind", () => {
    expect(moverView({ kind: "cp", cp: 50 }, BLACK_TO_MOVE)).toEqual({ kind: "cp", cp: -50 });
    expect(moverView({ kind: "mate", mate: 3 }, BLACK_TO_MOVE)).toEqual({ kind: "mate", mate: -3 });
    expect(moverView({ kind: "cp", cp: 50 }, new Chess().fen())).toEqual({ kind: "cp", cp: 50 });
  });
});

describe("playUci", () => {
  it("plays a legal move and returns undefined for an illegal one", () => {
    const chess = new Chess();
    expect(playUci(chess, "e2e4")?.san).toBe("e4");
    expect(playUci(chess, "e2e4")).toBeUndefined();
  });
});

describe("seededOrder", () => {
  it("gives the same order for the same seed and keeps every item", () => {
    const items = ["a", "b", "c"];
    expect(seededOrder(items, "item-1")).toEqual(seededOrder(items, "item-1"));
    expect([...seededOrder(items, "item-1")].sort()).toEqual(items);
  });

  it("puts the first item in more than one slot across seeds", () => {
    const slots = new Set(
      Array.from({ length: 20 }, (_, i) => seededOrder(["a", "b", "c"], `s${i}`).indexOf("a")),
    );
    expect(slots.size).toBeGreaterThan(1);
  });
});
