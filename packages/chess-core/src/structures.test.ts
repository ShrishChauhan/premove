import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { KINDS, structures } from "./structures";
import type { Structure } from "./structures";

/**
 * The structure classes match the shared fixtures in `fixtures/structures.json`, like the
 * Python port. The mirror test runs every case with colours swapped.
 */

interface Case {
  name: string;
  fen: string;
  note: string;
  structures: Structure[];
}

const { cases } = JSON.parse(
  readFileSync(new URL("../fixtures/structures.json", import.meta.url), "utf8"),
) as { cases: Case[] };

const swapCase = (s: string) =>
  [...s].map((ch) => (ch === ch.toUpperCase() ? ch.toLowerCase() : ch.toUpperCase())).join("");

/**
 * The FEN of the board flipped top to bottom with colours swapped. Pawn placement only matters.
 * @param fen - Any position without castling rights or an en passant square.
 */
function mirror(fen: string): string {
  const [placement = "", turn = "w", ...rest] = fen.split(" ");
  const rows = placement.split("/").reverse().map(swapCase).join("/");
  return [rows, turn === "w" ? "b" : "w", ...rest.map((x, i) => (i < 2 ? "-" : x))].join(" ");
}

const ordered = (items: Structure[]) => items.map((s) => `${s.kind} ${s.color}`).sort();

describe("structures match the shared fixtures", () => {
  it.each(cases)("$name", (c) => {
    expect(structures(c.fen)).toEqual(c.structures);
  });
});

describe("the mirrored board gives the mirrored classes", () => {
  it.each(cases)("$name", (c) => {
    const expected = c.structures.map((s) => ({ ...s, color: s.color === "w" ? "b" : "w" }));
    expect(ordered(structures(mirror(c.fen)))).toEqual(ordered(expected as Structure[]));
  });
});

describe("structure details", () => {
  it("has a fixture case for every class", () => {
    const found = new Set(cases.flatMap((c) => c.structures.map((s) => s.kind)));
    expect([...found].sort()).toEqual([...KINDS]);
  });
});
