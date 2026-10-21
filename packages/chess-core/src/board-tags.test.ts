import { describe, expect, it } from "vitest";

import { center, hangingPieces, hangsPiece, missedCapture, splitObvious } from "./board-tags";
import { boardCases } from "./test-fixtures";

describe("center", () => {
  it.each(boardCases.center)("$name", (c) => {
    expect(center(c.fen)).toBe(c.expected);
  });
});

describe("hangingPieces", () => {
  it.each(boardCases.hangingPieces)("$name", (c) => {
    expect(hangingPieces(c.fen, c.color)).toEqual(c.expected);
  });
});

describe("hangsPiece", () => {
  it.each(boardCases.hangsPiece)("$name", (c) => {
    expect(hangsPiece(c.fenAfter)).toBe(c.expected);
  });
});

describe("missedCapture", () => {
  it.each(boardCases.missedCapture)("$name", (c) => {
    expect(missedCapture(c.fenBefore, c.playedUci, c.bestUci)).toBe(c.expected);
  });
});

describe("splitObvious", () => {
  it.each(boardCases.splitObvious)("$name", (c) => {
    expect(splitObvious(c.position, c.fenBefore, c.bestUci, c.previous)).toBe(c.expected);
  });
});
