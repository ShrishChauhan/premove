import { describe, expect, it } from "vitest";

import { effect, keyProbes, pairProbes } from "./probes";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
/** The black knight on e5 shields its king from the white rook. */
const SHIELD = "4k3/8/8/4n3/8/8/8/4R1K1 w - - 0 1";

describe("keyProbes", () => {
  it("removes each knight, bishop, rook and queen of both sides", () => {
    const probes = keyProbes(START);
    expect(probes).toHaveLength(14);
    expect(probes.every((p) => p.kind === "key" && p.squares.length === 1)).toBe(true);
    expect(probes[0]).toEqual({
      kind: "key",
      squares: ["a1"],
      fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/1NBQKBNR w Kkq - 0 1",
    });
    expect(probes.at(-1)?.fen).toBe("rnbqkbn1/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQq - 0 1");
  });

  it("skips a probe that leaves the side not to move in check", () => {
    expect(keyProbes(SHIELD).map((p) => p.squares)).toEqual([["e1"]]);
  });
});

describe("pairProbes", () => {
  it("pairs the five pieces with the largest effect", () => {
    const effects = [
      { square: "a1", effect: 1 },
      { square: "b1", effect: 9 },
      { square: "c1", effect: 8 },
      { square: "d1", effect: 7 },
      { square: "g1", effect: 6 },
      { square: "h1", effect: 5 },
    ] as const;
    const pairs = pairProbes(START, effects);
    expect(pairs).toHaveLength(10);
    expect(pairs[0]?.squares).toEqual(["b1", "c1"]);
    expect(pairs.flatMap((p) => p.squares)).not.toContain("a1");
    expect(pairs.find((p) => p.squares.join() === "d1,h1")?.fen).toBe(
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNB1KBN1 w Qkq - 0 1",
    );
  });

  it("skips illegal pairs", () => {
    const pairs = pairProbes(SHIELD, [
      { square: "e1", effect: 5 },
      { square: "e5", effect: 4 },
    ]);
    expect(pairs.map((p) => p.squares)).toEqual([["e1", "e5"]]);
  });
});

describe("effect", () => {
  it("is the owner's loss in win chance", () => {
    expect(effect({ kind: "cp", cp: 300 }, { kind: "cp", cp: 0 }, "w", "w")).toBeCloseTo(25.1, 1);
    expect(effect({ kind: "cp", cp: 300 }, { kind: "cp", cp: 0 }, "b", "w")).toBeCloseTo(-25.1, 1);
  });

  it("bounds mates by the win chance curve", () => {
    expect(effect({ kind: "mate", mate: 3 }, { kind: "cp", cp: 0 }, "w", "w")).toBe(50);
  });
});
