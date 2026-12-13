import { readFileSync } from "node:fs";

import type { Square } from "chess.js";
import { describe, expect, it } from "vitest";

import {
  backwardPawns,
  bishopPair,
  doubledPawns,
  fewPieces,
  fileReach,
  halfOpenFiles,
  holes,
  isolatedPawns,
  levers,
  knightRoutes,
  openDiagonals,
  openFiles,
  outposts,
  passedPawns,
  rooksOnOpenFiles,
  rooksOnSeventh,
  sparseEndgame,
  squareReach,
  usableHalfOpenFiles,
  usableOpenFiles,
} from "./concepts";

/**
 * The concept detectors match the shared fixtures in `fixtures/concepts.json`, like the Python
 * port. Each case lists only the detectors it checks. The mirror test runs every case with
 * colours swapped.
 */

interface Case {
  name: string;
  fen: string;
  note: string;
  [key: string]: unknown;
}

interface ReachCase {
  name: string;
  fen: string;
  color: "w" | "b";
  square?: Square;
  file?: string;
  reach: number | null;
}

const { cases, reach: reachCases } = JSON.parse(
  readFileSync(new URL("../fixtures/concepts.json", import.meta.url), "utf8"),
) as { cases: Case[]; reach: ReachCase[] };

const DETECTORS: Record<string, (fen: string) => unknown[]> = {
  isolated: isolatedPawns,
  doubled: doubledPawns,
  passed: passedPawns,
  backward: backwardPawns,
  openFiles,
  halfOpenFiles,
  usableOpenFiles,
  usableHalfOpenFiles,
  holes,
  outposts,
  bishopPair,
  rooksOnSeventh,
  rooksOnOpenFiles,
  diagonals: openDiagonals,
  routes: knightRoutes,
  levers,
};
const SQUARE_FIELDS = ["square", "to", "target"];

function checked(c: Case): string[] {
  const keys = Object.keys(c).filter((k) => !["name", "fen", "note"].includes(k));
  expect(keys.length).toBeGreaterThan(0);
  for (const k of keys) expect(Object.keys(DETECTORS)).toContain(k);
  return keys;
}

function detect(fen: string, key: string): unknown[] {
  const detector = DETECTORS[key];
  if (!detector) throw new Error(`no detector ${key}`);
  return detector(fen);
}

const swap = (color: string) => (color === "w" ? "b" : "w");
const flipSquare = (s: string) => `${s[0] ?? ""}${9 - Number(s[1])}`;
const swapCase = (s: string) =>
  [...s].map((ch) => (ch === ch.toUpperCase() ? ch.toLowerCase() : ch.toUpperCase())).join("");

/**
 * The FEN of the board flipped top to bottom with colours swapped, as python-chess `mirror`.
 * @param fen - Any position.
 */
function mirror(fen: string): string {
  const [placement = "", turn = "w", castling = "-", ep = "-", ...rest] = fen.split(" ");
  const rows = placement.split("/").reverse().map(swapCase).join("/");
  const rights =
    castling === "-"
      ? "-"
      : [...swapCase(castling)].sort((a, b) => "KQkq".indexOf(a) - "KQkq".indexOf(b)).join("");
  const square = ep === "-" ? "-" : `${ep[0] ?? ""}${9 - Number(ep[1])}`;
  return [rows, swap(turn), rights, square, ...rest].join(" ");
}

/**
 * The same fact on the mirrored board: ranks flip and colours swap. Files stay.
 * @param key - The detector name.
 * @param item - One expected fixture item.
 */
function flip(key: string, item: unknown): unknown {
  if (key === "bishopPair") return swap(item as string);
  if (key === "openFiles") return item;
  const out = { ...(item as Record<string, unknown>) };
  for (const name of SQUARE_FIELDS) {
    const value = out[name];
    if (typeof value === "string") out[name] = flipSquare(value);
  }
  out.color = swap(out.color as string);
  if (typeof out.rising === "boolean") out.rising = !out.rising;
  return out;
}

const ordered = (items: unknown[]) =>
  items.map((x) => JSON.stringify(x, Object.keys(x as object).sort())).sort();

describe("concepts match the shared fixtures", () => {
  it.each(cases)("$name", (c) => {
    for (const key of checked(c)) expect(detect(c.fen, key), key).toEqual(c[key]);
  });
});

describe("the mirrored board gives the mirrored facts", () => {
  it.each(cases)("$name", (c) => {
    const fen = mirror(c.fen);
    for (const key of checked(c)) {
      const expected = (c[key] as unknown[]).map((x) => flip(key, x));
      expect(ordered(detect(fen, key)), key).toEqual(ordered(expected));
    }
  });
});

/**
 * Reach for the case's square or file.
 * @param c - A reach case.
 * @param fen - The position, the case's own or its mirror.
 * @param color - The side whose pieces move.
 * @param square - The target square, mirrored with the board.
 */
function reachOf(c: ReachCase, fen: string, color: "w" | "b", square?: Square): number | null {
  return square ? squareReach(fen, color, square) : fileReach(fen, color, c.file ?? "a");
}

describe("reach matches the shared fixtures", () => {
  it.each(reachCases)("$name", (c) => {
    expect(reachOf(c, c.fen, c.color, c.square)).toBe(c.reach);
  });
});

describe("the mirrored board gives the same reach", () => {
  it.each(reachCases)("$name", (c) => {
    const square = c.square ? (flipSquare(c.square) as Square) : undefined;
    expect(reachOf(c, mirror(c.fen), swap(c.color) as "w" | "b", square)).toBe(c.reach);
  });
});

describe("concept details", () => {
  it("sorts rim outposts last", () => {
    const squares = outposts("4k3/2p5/8/N7/1P6/8/8/4K3 w - - 0 1").map((o) => o.square);
    expect(squares).toEqual(["c5", "a5"]);
  });

  it("names no piece for a rook on an outpost", () => {
    expect(outposts("4k3/2p5/8/R7/1P6/8/8/4K2N w - - 0 1").at(-1)).toEqual({
      square: "a5",
      color: "w",
      piece: null,
      rim: true,
    });
  });

  it("names no piece for an enemy knight on an outpost square", () => {
    expect(outposts("4k3/2p5/8/n7/1P6/8/8/4K2N w - - 0 1").at(-1)?.piece).toBeNull();
  });

  it("counts pawns and pieces for a sparse endgame", () => {
    expect(sparseEndgame("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")).toBe(false);
    expect(sparseEndgame("3qk3/pppp4/8/8/8/8/PP6/3QK3 w - - 0 1")).toBe(true);
    expect(fewPieces("r3k1n1/pppppppp/8/8/8/8/PPPPPPPP/R3KB2 w - - 0 1")).toBe(true);
    expect(fewPieces("r3kbn1/pppppppp/8/8/8/8/PPPPPPPP/R3KB2 w - - 0 1")).toBe(false);
    expect(fewPieces("r3kbn1/pppppppp/8/8/8/8/PPPPPPPP/R3KB2 w - - 0 1", 2, true)).toBe(true);
  });
});
