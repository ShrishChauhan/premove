import { Chess } from "chess.js";
import type { Color, Square } from "chess.js";

import { fewPieces } from "./concepts";

/** With queens off, a side with this many pieces or fewer, kings and pawns aside, ends the plan. */
export const STRUCTURE_PIECES = 2;

/**
 * Pawn structure classes from the pawns alone (G5c).
 *
 * A port of `packages/chess-core-py/src/premove_chess/structures.py`. Both ports must pass
 * `fixtures/structures.json`. The Python module cites the Wikipedia "Pawn structure" diagrams
 * and the Chessprogramming wiki for each class. Board only, no engine. Each class names the
 * side that holds it. Each pattern is written for White. Black uses it with ranks flipped.
 * G5e: IQP needs no enemy d-pawn, Maroczy needs an enemy d-pawn on d6 or d7, and no class is
 * named in an endgame: queens off and either side with `STRUCTURE_PIECES` or fewer pieces.
 */

/** The class `kind` held by `color`. */
export interface Structure {
  kind: string;
  color: Color;
}

/** Pawn squares as White sees them. "e2|e3" means either square. */
interface Pattern {
  own?: string[];
  enemy?: string[];
  noOwn?: string;
  noEnemy?: string;
}

const PATTERNS: Record<string, Pattern> = {
  benoni: { own: ["d5", "e4"], enemy: ["c5", "d6"], noEnemy: "e" },
  carlsbad: { own: ["d4", "e2|e3"], enemy: ["d5", "c6|c7"], noOwn: "c", noEnemy: "e" },
  "caro-slav": { own: ["c3", "e3"], enemy: ["d5"], noOwn: "d" },
  "french-chain": { own: ["d4", "e5"], enemy: ["d5", "e6"] },
  "hanging-pawns": { own: ["c4", "d4"], noOwn: "be", noEnemy: "cd" },
  iqp: { own: ["d4|d5"], noOwn: "ce", noEnemy: "d" },
  "kings-indian-chain": { own: ["d5", "e4"], enemy: ["d6", "e5"] },
  maroczy: { own: ["c4", "e4"], enemy: ["d6|d7"], noOwn: "d", noEnemy: "c" },
  stonewall: { own: ["d4", "e3", "f4"] },
};

/** Every class, sorted. */
export const KINDS = Object.keys(PATTERNS);

const other = (color: Color): Color => (color === "w" ? "b" : "w");

/**
 * A pawn of `side` stands on one of `squares`, flipped when Black holds the pattern.
 * @param chess - A position.
 * @param side - The side of the pawn.
 * @param squares - Squares as White sees them, split by "|".
 * @param holder - The side that holds the pattern.
 */
function has(chess: Chess, side: Color, squares: string, holder: Color): boolean {
  return squares.split("|").some((name) => {
    const rank = holder === "w" ? name[1] : String(9 - Number(name[1]));
    const p = chess.get(`${name[0] ?? "a"}${rank ?? "1"}` as Square);
    return p?.type === "p" && p.color === side;
  });
}

function noPawns(chess: Chess, side: Color, files: string): boolean {
  return chess
    .board()
    .flat()
    .every((p) => p?.type !== "p" || p.color !== side || !files.includes(p.square[0] ?? ""));
}

function holds(chess: Chess, pattern: Pattern, color: Color): boolean {
  return (
    (pattern.own ?? []).every((s) => has(chess, color, s, color)) &&
    (pattern.enemy ?? []).every((s) => has(chess, other(color), s, color)) &&
    noPawns(chess, color, pattern.noOwn ?? "") &&
    noPawns(chess, other(color), pattern.noEnemy ?? "")
  );
}

/**
 * Every class either side holds, sorted by kind, White first. None in an endgame.
 * @param fen - Any position.
 */
export function structures(fen: string): Structure[] {
  if (fewPieces(fen, STRUCTURE_PIECES, true)) return [];
  const chess = new Chess(fen);
  return KINDS.flatMap((kind) =>
    (["w", "b"] as Color[])
      .filter((color) => {
        const pattern = PATTERNS[kind];
        return pattern !== undefined && holds(chess, pattern, color);
      })
      .map((color) => ({ kind, color })),
  );
}
