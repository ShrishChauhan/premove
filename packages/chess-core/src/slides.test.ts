import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { findSlides, material } from "./slides";
import type { OwnMove, Slide } from "./slides";

type SlideCase = {
  name: string;
  note: string;
  wins: number[];
  drops: number[];
  /** Keys into `fens`, one per move. All "start" when absent. */
  fens?: string[];
  slides: Omit<Slide, "startFen" | "endFen">[];
};

const FIXTURE: { fens: Record<string, string>; cases: SlideCase[] } = JSON.parse(
  readFileSync(new URL("../fixtures/slides.json", import.meta.url), "utf8"),
);

// Own moves on even plies from 20, like `moves` in the Python `test_slides.py`.
function ownMoves(c: SlideCase): OwnMove[] {
  return c.wins.map((win, i) => ({
    ply: 20 + 2 * i,
    fen: FIXTURE.fens[c.fens?.[i] ?? "start"]!,
    win,
    drop: c.drops[i]!,
  }));
}

/**
 * Slow slides match the shared fixtures in `fixtures/slides.json`, like the Python
 * `test_slides.py`.
 */
describe("findSlides matches the shared fixtures", () => {
  it.each(FIXTURE.cases)("$name", (c) => {
    const found = findSlides(ownMoves(c));
    expect(found).toEqual(c.slides.map((s) => expect.objectContaining(s)));
    expect(found).toHaveLength(c.slides.length);
  });
});

describe("findSlides", () => {
  it("keeps the FENs at the start and at the end point", () => {
    const c = FIXTURE.cases.find((x) => x.name === "clean-slide")!;
    const [slide] = findSlides(ownMoves(c));
    expect(slide?.startFen).toBe(FIXTURE.fens.start);
    expect(slide?.endFen).toBe(FIXTURE.fens.start);
  });
});

describe("material", () => {
  it("counts White minus Black in pawns", () => {
    expect(material(FIXTURE.fens.start!)).toBe(0);
    expect(material(FIXTURE.fens.knightUp!)).toBe(3);
    expect(material("4k3/8/8/8/8/8/8/R3K2q w - - 0 1")).toBe(-4);
  });
});
