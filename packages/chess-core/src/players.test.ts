import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { parseGames } from "./parse";
import { userColor } from "./players";

const { games } = parseGames(
  readFileSync(new URL("../fixtures/edge-cases.ndjson", import.meta.url), "utf8"),
);
const game = (id: string) => games.find((g) => g.id === id)!;

describe("userColor", () => {
  it("finds the user's color in any letter case", () => {
    expect(userColor(game("mateEva"), "ALICE")).toBe("white");
    expect(userColor(game("mateEva"), "Bob")).toBe("black");
  });

  it("returns undefined for a user who did not play", () => {
    expect(userColor(game("mateEva"), "carol")).toBeUndefined();
  });

  it("handles an anonymous or AI opponent", () => {
    expect(userColor(game("noDivis"), "alice")).toBe("white");
    expect(game("noDivis").players.black).toEqual({ aiLevel: 3 });
    expect(userColor(game("corresp"), "bob")).toBe("black");
    expect(game("corresp").players.white).toEqual({});
  });
});
