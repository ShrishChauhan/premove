import { describe, expect, it } from "vitest";

import { criticality, errorClass, phase, timeUse } from "./move-tags";
import { fixtureGame, tagCases } from "./test-fixtures";

describe("errorClass", () => {
  it.each(tagCases.errorClass)("$name", (c) => {
    expect(errorClass(c.fenBefore, c.evalBefore, c.evalAfter)).toBe(c.expected);
  });
});

describe("phase", () => {
  it.each(tagCases.phase)("$name", (c) => {
    const game = fixtureGame({ clocksAfterCs: [], division: c.division });
    expect(phase(game, c.ply)).toBe(c.expected);
  });
});

describe("criticality", () => {
  it.each(tagCases.criticality)("$name", (c) => {
    expect(criticality(c.fenBefore, c.lines)).toBe(c.expected);
  });

  it("is undefined when the move has no lines", () => {
    expect(criticality("8/8/8/8/8/8/8/8 w - - 0 1", undefined)).toBeUndefined();
  });
});

describe("timeUse", () => {
  // Every case tests ply 2, White's second move.
  it.each(tagCases.timeUse)("$name", (c) => {
    expect(timeUse(fixtureGame(c), 2, c.criticality)).toBe(c.expected);
  });
});
