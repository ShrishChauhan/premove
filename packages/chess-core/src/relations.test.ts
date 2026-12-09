import { readFileSync } from "node:fs";

import type { Color, Square } from "chess.js";
import { describe, expect, it } from "vitest";

import {
  batteries,
  blocks,
  discovered,
  forks,
  hanging,
  overloaded,
  pins,
  skewers,
  soleDefenders,
  threatened,
  win,
} from "./relations";

interface Case {
  name: string;
  fen: string;
  move: string | null;
  [key: string]: unknown;
}

const { cases } = JSON.parse(
  readFileSync(new URL("../fixtures/relations.json", import.meta.url), "utf8"),
) as { cases: Case[] };

const files = "abcdefgh";
const ALL: Square[] = [...Array(64).keys()].map(
  (i) => `${files[i % 8] ?? "a"}${Math.floor(i / 8) + 1}` as Square,
);

describe("relations match the shared fixtures", () => {
  it.each(cases)("$name", (c) => {
    expect(hanging(c.fen)).toEqual(c.hanging);
    expect({ w: threatened(c.fen, "w" as Color), b: threatened(c.fen, "b" as Color) }).toEqual({
      w: (c.threatened as Record<string, Square[]>).w?.map((s) =>
        expect.objectContaining({ square: s }),
      ),
      b: (c.threatened as Record<string, Square[]>).b?.map((s) =>
        expect.objectContaining({ square: s }),
      ),
    });
    const wins = Object.fromEntries(ALL.map((s) => [s, win(c.fen, s)]).filter(([, g]) => g));
    expect(wins).toEqual(c.win);
    expect(pins(c.fen)).toEqual(c.pins);
    expect(forks(c.fen)).toEqual(c.forks);
    expect(skewers(c.fen)).toEqual(c.skewers);
    expect(batteries(c.fen)).toEqual(c.batteries);
    expect(soleDefenders(c.fen)).toEqual(c.soleDefenders);
    expect(overloaded(c.fen)).toEqual(c.overloaded);
    if (c.move) {
      expect(discovered(c.fen, c.move)).toEqual(c.discovered);
      expect(blocks(c.fen, c.move)).toEqual(c.blocks);
    }
  });

  it("drops the pinned h7 pawn from the claim 5 exchange", () => {
    const claim5 = cases.find((c) => c.name === "claim5-before");
    expect(claim5).toBeDefined();
    expect(win(claim5?.fen ?? "", "g6")).toBe(0);
  });
});
