import { Chess } from "chess.js";
import type { Color, PieceSymbol, Square } from "chess.js";

/**
 * Positional concepts present on the board: pawn weaknesses, files, holes, outposts, rooks
 * (G5b). G5e tightens holes, outposts and files after the G5d hand labels, and adds open
 * diagonals.
 *
 * A port of `packages/chess-core-py/src/premove_chess/concepts.py`. Both ports must pass
 * `fixtures/concepts.json`. The Python module cites the Chessprogramming wiki page for each
 * definition. Board only, no engine. Each detector covers both sides and returns sorted plain
 * data. A "relative rank" counts from the side's own back rank: 0 is White's 1st or Black's 8th.
 */

/** A pawn of `color` on `square` that shows the concept. */
export interface Pawn {
  square: Square;
  color: Color;
}
/** A file of `color`. `file` is a letter. */
export interface SideFile {
  file: string;
  color: Color;
}
/** A file with no pawn of `color` and at least one enemy pawn. */
export type HalfOpenFile = SideFile;
/** A square no pawn of `color` can ever attack, on its 3rd or 4th rank, files c to f. */
export interface Hole {
  square: Square;
  color: Color;
}
/**
 * An outpost of `color`. `piece` is its knight or bishop on the square, else null. `rim` marks
 * the a and h files.
 */
export interface Outpost {
  square: Square;
  color: Color;
  piece: PieceSymbol | null;
  rim: boolean;
}
/** A bishop or queen with an open diagonal. `rising` is true for a1 to h8, false for a8 to h1. */
export interface Diagonal {
  square: Square;
  color: Color;
  rising: boolean;
}

/** A board with this many pawns or fewer, both sides together, is a pawn-sparse endgame. */
export const SPARSE_PAWNS = 6;
/** With queens off, a side with this many pieces or fewer, kings and pawns aside, has few. */
export const FEW_PIECES = 2;
/** A rook of `color` on `square` that shows the concept. */
export interface Rook {
  square: Square;
  color: Color;
}
/** A rook on a file with no own pawn. `open` is false when an enemy pawn stands on it. */
export interface RookFile {
  square: Square;
  color: Color;
  open: boolean;
}

const COLORS: Color[] = ["w", "b"];
const FILES = "abcdefgh";

const other = (color: Color): Color => (color === "w" ? "b" : "w");
const fileOf = (s: Square) => s.charCodeAt(0) - 97;
const rankOf = (s: Square) => Number(s[1]) - 1;
/**
 * The python-chess square index: a1 is 0, h8 is 63. Every list sorts by it.
 * @param s - A square.
 */
const index = (s: Square) => fileOf(s) + 8 * rankOf(s);
const at = (f: number, r: number): Square | undefined =>
  f >= 0 && f < 8 && r >= 0 && r < 8 ? (`${FILES[f] ?? "a"}${r + 1}` as Square) : undefined;
const bySquare = (a: { square: Square }, b: { square: Square }) =>
  index(a.square) - index(b.square);
const ALL: Square[] = [...Array(64).keys()].map((i) => at(i % 8, Math.floor(i / 8)) ?? "a1");

/**
 * The relative rank of the square for `color`.
 * @param s - A square.
 * @param color - The side whose back rank counts as 0.
 */
const rel = (s: Square, color: Color) => (color === "w" ? rankOf(s) : 7 - rankOf(s));
const shade = (s: Square) => (fileOf(s) + rankOf(s)) % 2;
const adjacent = (f: number) => [f - 1, f + 1].filter((x) => x >= 0 && x <= 7);

function pieces(chess: Chess, type: PieceSymbol, color: Color): Square[] {
  const out: Square[] = [];
  for (const row of chess.board())
    for (const p of row) if (p?.type === type && p.color === color) out.push(p.square);
  return out.sort((a, b) => index(a) - index(b));
}

/**
 * Relative ranks for `color` of the pawns of `side` on `files`.
 * @param chess - A position.
 * @param color - The side whose ranks count.
 * @param side - The side whose pawns are read.
 * @param files - Files, 0 for a.
 */
function pawnRanks(chess: Chess, color: Color, side: Color, files: number[]): number[] {
  return pieces(chess, "p", side)
    .filter((s) => files.includes(fileOf(s)))
    .map((s) => rel(s, color));
}

/**
 * A pawn of `color` attacks `s`. Pawn geometry only, as python-chess `attackers`.
 * @param chess - A position.
 * @param color - The side of the pawn.
 * @param s - The attacked square.
 */
function pawnAttacks(chess: Chess, color: Color, s: Square): boolean {
  const back = color === "w" ? -1 : 1;
  return adjacent(fileOf(s)).some((f) => {
    const from = at(f, rankOf(s) + back);
    const p = from ? chess.get(from) : undefined;
    return p?.type === "p" && p.color === color;
  });
}

/**
 * No queens, and each side (or with `either`, one side) has `limit` or fewer knights, bishops
 * and rooks. Each concept picks its own `limit`.
 * @param fen - Any position.
 * @param limit - Most pieces a side may have.
 * @param either - True when one side with few pieces is enough.
 */
export function fewPieces(fen: string, limit = FEW_PIECES, either = false): boolean {
  const chess = new Chess(fen);
  if (COLORS.some((c) => pieces(chess, "q", c).length > 0)) return false;
  const few = COLORS.map(
    (c) => (["n", "b", "r"] as PieceSymbol[]).flatMap((t) => pieces(chess, t, c)).length <= limit,
  );
  return either ? few.some(Boolean) : few.every(Boolean);
}

/**
 * `SPARSE_PAWNS` or fewer pawns in all, or few pieces. Holes mean little here.
 * @param fen - Any position.
 */
export function sparseEndgame(fen: string): boolean {
  const chess = new Chess(fen);
  const pawnCount = COLORS.flatMap((c) => pieces(chess, "p", c)).length;
  return pawnCount <= SPARSE_PAWNS || fewPieces(fen);
}

/**
 * `color` has a knight, or a bishop on the colour of `s`.
 * @param chess - A position.
 * @param color - The side that would use the square.
 * @param s - A square.
 */
function usesSquare(chess: Chess, color: Color, s: Square): boolean {
  if (pieces(chess, "n", color).length > 0) return true;
  return pieces(chess, "b", color).some((b) => shade(b) === shade(s));
}

const ROOK_STEPS = [
  [1, 0],
  [-1, 0],
  [0, 1],
  [0, -1],
];
const BISHOP_STEPS = [
  [1, 1],
  [1, -1],
  [-1, 1],
  [-1, -1],
];

/**
 * Squares a slider on `from` moves to: empty squares and the first enemy piece on each line.
 * @param chess - A position.
 * @param from - The slider's square.
 * @param steps - File and rank steps.
 */
function slides(chess: Chess, from: Square, steps: number[][]): Square[] {
  const color = chess.get(from)?.color;
  const out: Square[] = [];
  for (const [df = 0, dr = 0] of steps) {
    let to = at(fileOf(from) + df, rankOf(from) + dr);
    while (to) {
      const p = chess.get(to);
      if (p?.color === color) break;
      out.push(to);
      if (p) break;
      to = at(fileOf(to) + df, rankOf(to) + dr);
    }
  }
  return out;
}

/**
 * Files a rook or queen of `color` stands on or moves to in one move.
 * @param chess - A position.
 * @param color - The side of the pieces.
 */
function reachableFiles(chess: Chess, color: Color): Set<string> {
  const out = new Set<string>();
  const add = (s: Square) => out.add(s[0] ?? "");
  for (const s of pieces(chess, "r", color)) [s, ...slides(chess, s, ROOK_STEPS)].forEach(add);
  for (const s of pieces(chess, "q", color))
    [s, ...slides(chess, s, [...ROOK_STEPS, ...BISHOP_STEPS])].forEach(add);
  return out;
}

type Shows = (chess: Chess, s: Square, color: Color) => boolean;

/**
 * Every pawn of both sides for which `shows` holds, by square.
 * @param fen - Any position.
 * @param shows - The test for one pawn.
 */
function pawns(fen: string, shows: Shows): Pawn[] {
  const chess = new Chess(fen);
  return COLORS.flatMap((color) =>
    pieces(chess, "p", color)
      .filter((s) => shows(chess, s, color))
      .map((square) => ({ square, color })),
  ).sort(bySquare);
}

const isolated: Shows = (chess, s, color) =>
  pawnRanks(chess, color, color, adjacent(fileOf(s))).length === 0;

/**
 * Pawns with no own pawn on an adjacent file.
 * @param fen - Any position.
 */
export const isolatedPawns = (fen: string) => pawns(fen, isolated);

/**
 * Pawns that share their file with another own pawn.
 * @param fen - Any position.
 */
export const doubledPawns = (fen: string) =>
  pawns(fen, (chess, s, color) => pawnRanks(chess, color, color, [fileOf(s)]).length > 1);

/**
 * Pawns with no enemy pawn ahead on the same or an adjacent file.
 * @param fen - Any position.
 */
export const passedPawns = (fen: string) =>
  pawns(fen, (chess, s, color) => {
    const f = fileOf(s);
    const ahead = pawnRanks(chess, color, other(color), [f, ...adjacent(f)]);
    return ahead.every((r) => r <= rel(s, color));
  });

/**
 * Pawns that no own pawn can ever defend and whose stop square an enemy pawn attacks.
 * Isolated pawns are left out. They show as `isolatedPawns`.
 * @param fen - Any position.
 */
export const backwardPawns = (fen: string) =>
  pawns(fen, (chess, s, color) => {
    const beside = pawnRanks(chess, color, color, adjacent(fileOf(s)));
    if (beside.length === 0 || beside.some((r) => r <= rel(s, color))) return false;
    const stop = at(fileOf(s), rankOf(s) + (color === "w" ? 1 : -1));
    return stop !== undefined && pawnAttacks(chess, other(color), stop);
  });

/**
 * Files with no pawns, as letters.
 * @param fen - Any position.
 */
export function openFiles(fen: string): string[] {
  const chess = new Chess(fen);
  const used = new Set(COLORS.flatMap((c) => pieces(chess, "p", c).map(fileOf)));
  return [...FILES].filter((_, f) => !used.has(f));
}

/**
 * Files with no own pawn and an enemy pawn, sorted by file, White first.
 * @param fen - Any position.
 */
export function halfOpenFiles(fen: string): HalfOpenFile[] {
  const chess = new Chess(fen);
  return [...FILES].flatMap((file, f) =>
    COLORS.filter(
      (color) =>
        pawnRanks(chess, color, color, [f]).length === 0 &&
        pawnRanks(chess, color, other(color), [f]).length > 0,
    ).map((color) => ({ file, color })),
  );
}

/**
 * Open files a side's rook or queen stands on or reaches in one move. By file, White first.
 * @param fen - Any position.
 */
export function usableOpenFiles(fen: string): SideFile[] {
  const chess = new Chess(fen);
  return openFiles(fen).flatMap((file) =>
    COLORS.filter((color) => reachableFiles(chess, color).has(file)).map((color) => ({
      file,
      color,
    })),
  );
}

/**
 * Half-open files a side's rook or queen stands on or reaches in one move.
 * @param fen - Any position.
 */
export function usableHalfOpenFiles(fen: string): HalfOpenFile[] {
  const chess = new Chess(fen);
  return halfOpenFiles(fen).filter((h) => reachableFiles(chess, h.color).has(h.file));
}

/**
 * No pawn of `by` stands on an adjacent file where it could advance to attack `s`.
 * @param chess - A position.
 * @param s - A square.
 * @param by - The side whose pawns are read.
 */
function neverAttacked(chess: Chess, s: Square, by: Color): boolean {
  return pawnRanks(chess, by, by, adjacent(fileOf(s))).every((r) => r >= rel(s, by));
}

/**
 * Squares on a side's 3rd and 4th rank, files c to f, that its pawns can never attack. The
 * square is empty or holds an enemy piece, the enemy can use it with a knight or bishop, and an
 * own pawn stands on an adjacent file. Pawn-sparse endgames have none.
 * @param fen - Any position.
 */
export function holes(fen: string): Hole[] {
  if (sparseEndgame(fen)) return [];
  const chess = new Chess(fen);
  return COLORS.flatMap((color) =>
    ALL.filter(
      (s) =>
        fileOf(s) >= 2 &&
        fileOf(s) <= 5 &&
        [2, 3].includes(rel(s, color)) &&
        chess.get(s)?.color !== color &&
        usesSquare(chess, other(color), s) &&
        pawnRanks(chess, color, color, adjacent(fileOf(s))).length > 0 &&
        neverAttacked(chess, s, color),
    ).map((square) => ({ square, color })),
  ).sort(bySquare);
}

/**
 * Squares on a side's 4th to 6th rank, defended by its pawn, that no enemy pawn can attack.
 * The side needs a knight or a bishop of the square's colour. Rim squares sort last.
 * @param fen - Any position.
 */
export function outposts(fen: string): Outpost[] {
  const chess = new Chess(fen);
  const out: Outpost[] = [];
  for (const color of COLORS) {
    for (const square of ALL) {
      const here = chess.get(square);
      if (![3, 4, 5].includes(rel(square, color)) || here?.type === "p") continue;
      if (!usesSquare(chess, color, square)) continue;
      if (!pawnAttacks(chess, color, square)) continue;
      if (!neverAttacked(chess, square, other(color))) continue;
      const mine = here?.color === color && (here.type === "n" || here.type === "b");
      const rim = fileOf(square) === 0 || fileOf(square) === 7;
      out.push({ square, color, piece: mine ? here.type : null, rim });
    }
  }
  return out.sort((a, b) => Number(a.rim) - Number(b.rim) || bySquare(a, b));
}

/**
 * Sides with bishops on both light and dark squares, White first.
 * @param fen - Any position.
 */
export function bishopPair(fen: string): Color[] {
  const chess = new Chess(fen);
  return COLORS.filter((color) => {
    const shades = new Set(pieces(chess, "b", color).map((s) => (fileOf(s) + rankOf(s)) % 2));
    return shades.size === 2;
  });
}

/**
 * Rooks on the 7th rank with the enemy king on the 8th or an enemy pawn on the 7th.
 * @param fen - Any position.
 */
export function rooksOnSeventh(fen: string): Rook[] {
  const chess = new Chess(fen);
  return COLORS.flatMap((color) => {
    const king = pieces(chess, "k", other(color))[0];
    const targets =
      (king !== undefined && rel(king, color) === 7) ||
      pawnRanks(chess, color, other(color), [0, 1, 2, 3, 4, 5, 6, 7]).includes(6);
    return pieces(chess, "r", color)
      .filter((s) => rel(s, color) === 6 && targets)
      .map((square) => ({ square, color }));
  }).sort(bySquare);
}

/**
 * Rooks on a file with no own pawn. `open` tells an open file from a half-open one.
 * @param fen - Any position.
 */
export function rooksOnOpenFiles(fen: string): RookFile[] {
  const chess = new Chess(fen);
  return COLORS.flatMap((color) =>
    pieces(chess, "r", color)
      .filter((s) => pawnRanks(chess, color, color, [fileOf(s)]).length === 0)
      .map((square) => ({
        square,
        color,
        open: pawnRanks(chess, color, other(color), [fileOf(square)]).length === 0,
      })),
  ).sort(bySquare);
}

/**
 * Every square on the diagonal through `s`, itself included.
 * @param s - A square.
 * @param rising - True for the a1 to h8 direction.
 */
function diagonal(s: Square, rising: boolean): Square[] {
  const step = rising ? 1 : -1;
  const out: Square[] = [];
  for (let i = -7; i <= 7; i++) {
    const to = at(fileOf(s) + i, rankOf(s) + step * i);
    if (to) out.push(to);
  }
  return out;
}

/**
 * Bishops and queens on a diagonal of 4 or more squares with no own pawn. By square.
 * @param fen - Any position.
 */
export function openDiagonals(fen: string): Diagonal[] {
  const chess = new Chess(fen);
  const out: Diagonal[] = [];
  for (const color of COLORS) {
    const own = new Set(pieces(chess, "p", color));
    for (const square of [...pieces(chess, "b", color), ...pieces(chess, "q", color)])
      for (const rising of [false, true]) {
        const line = diagonal(square, rising);
        if (line.length >= 4 && !line.some((t) => own.has(t))) out.push({ square, color, rising });
      }
  }
  return out.sort((a, b) => bySquare(a, b) || Number(a.rising) - Number(b.rising));
}
