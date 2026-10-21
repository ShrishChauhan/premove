import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { clockBucket, moveBudgetCs, timeLeftCs, timeSpentCs } from "./clock";
import { parseGames } from "./parse";
import type { Game } from "./types";
import { type ClockCase, fixtureGame, tagCases } from "./test-fixtures";

const real = parseGames(
  readFileSync(new URL("../fixtures/lichess-50.ndjson", import.meta.url), "utf8"),
).games;

const realGame = (id: string): Game => {
  const game = real.find((g) => g.id === id);
  if (!game) throw new Error(`game ${id} is not in the fixture`);
  return game;
};

const check = (game: Game, c: ClockCase) => {
  expect(timeSpentCs(game, c.ply)).toBe(c.spentCs);
  expect(timeLeftCs(game, c.ply)).toBe(c.leftCs);
  expect(clockBucket(game, c.ply)).toBe(c.bucket);
};

describe("clock tags on real games", () => {
  it.each(tagCases.clockReal)("$name", (c) => check(realGame(c.gameId), c));
});

describe("clock tags on written games", () => {
  it.each(tagCases.clockSynthetic)("$name", (c) => check(fixtureGame(c), c));

  it("gives undefined when a move has no clock", () => {
    const game = fixtureGame({ clock: { initialCs: 6000, incrementCs: 0 }, clocksAfterCs: [] });
    expect(timeSpentCs(game, 2)).toBeUndefined();
    expect(clockBucket(game, 2)).toBeUndefined();
  });
});

describe("moveBudgetCs", () => {
  it.each(tagCases.moveBudget)("$name", (c) => {
    expect(moveBudgetCs(fixtureGame({ ...c, clocksAfterCs: [] }))).toBe(c.budgetCs);
  });

  it("is undefined without a clock", () => {
    expect(moveBudgetCs(fixtureGame({ clocksAfterCs: [] }))).toBeUndefined();
  });
});
