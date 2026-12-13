import { Chess } from "chess.js";
import type { Color, PieceSymbol, Square } from "chess.js";

/**
 * Positional concepts present on the board: pawn weaknesses, files, holes, outposts, rooks
 * (G5b). G5e tightens holes, outposts and files after the G5d hand labels, and adds open
 * diagonals. G5f adds reach, the fewest moves a piece needs to a square or file, knight routes
 * to outposts and pawn levers.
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

/**
 * A knight of `color` on `square` that steps `to` a square one move from outpost `target`.
 */
export interface Route {
  square: Square;
  to: Square;
  target: Square;
  color: Color;
}

/** A pawn of `color` on `square` that pushes `to` a square where it attacks an enemy pawn. */
export interface Lever {
  square: Square;
  to: Square;
  color: Color;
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

const KNIGHT_STEPS = [
  [1, 2],
  [2, 1],
  [2, -1],
  [1, -2],
  [-1, -2],
  [-2, -1],
  [-2, 1],
  [-1, 2],
];
const STEPS: Partial<Record<PieceSymbol, number[][]>> = {
  n: KNIGHT_STEPS,
  b: BISHOP_STEPS,
  r: ROOK_STEPS,
  q: [...ROOK_STEPS, ...BISHOP_STEPS],
};

/** Reach counts moves up to this cap. Past it a square counts as out of reach. */
export const REACH_CAP = 3;

/** The board by square index, as python-chess counts squares. */
type Grid = ({ type: PieceSymbol; color: Color } | null)[];

function grid(chess: Chess): Grid {
  const out: Grid = new Array<Grid[number]>(64).fill(null);
  for (const row of chess.board())
    for (const p of row) if (p) out[index(p.square)] = { type: p.type, color: p.color };
  return out;
}

const nameOf = (i: number): Square => at(i % 8, Math.floor(i / 8)) ?? "a1";

/**
 * Squares a piece of `type` on `from` attacks. Sliders stop at the first piece.
 * @param g - The board.
 * @param type - A knight, bishop, rook or queen.
 * @param from - The piece's square index.
 */
function moves(g: Grid, type: PieceSymbol, from: number): number[] {
  const out: number[] = [];
  for (const [df = 0, dr = 0] of STEPS[type] ?? []) {
    let to = at((from % 8) + df, Math.floor(from / 8) + dr);
    while (to) {
      const i = index(to);
      out.push(i);
      if (type === "n" || g[i]) break;
      to = at((i % 8) + df, Math.floor(i / 8) + dr);
    }
  }
  return out;
}

/**
 * Squares a pawn of `by` attacks.
 * @param g - The board.
 * @param by - The side of the pawns.
 */
function pawnAttacked(g: Grid, by: Color): Set<number> {
  const out = new Set<number>();
  g.forEach((p, i) => {
    if (p?.type !== "p" || p.color !== by) return;
    for (const df of [-1, 1]) {
      const to = at((i % 8) + df, Math.floor(i / 8) + (by === "w" ? 1 : -1));
      if (to) out.add(index(to));
    }
  });
  return out;
}

/**
 * Fewest moves for a piece of `type` and `color` on `start` to a square that `hit` accepts,
 * up to the cap. The piece leaves `start`. No move lands on an own piece. A square in the
 * middle of the route is empty and not attacked by an enemy pawn. The last square may hold an
 * enemy piece.
 * @param g - The board.
 * @param start - The piece's square index.
 * @param type - The piece type.
 * @param color - The piece's side.
 * @param hit - The target test.
 */
function pieceReach(
  g: Grid,
  start: number,
  type: PieceSymbol,
  color: Color,
  hit: (i: number) => boolean,
): number | null {
  if (hit(start)) return 0;
  const board = [...g];
  board[start] = null;
  const unsafe = pawnAttacked(board, other(color));
  const seen = new Set([start]);
  let frontier = [start];
  for (let n = 1; n <= REACH_CAP; n++) {
    const stops: number[] = [];
    for (const s of frontier)
      for (const t of moves(board, type, s)) {
        if (seen.has(t) || board[t]?.color === color) continue;
        if (hit(t)) return n;
        seen.add(t);
        if (!board[t] && !unsafe.has(t)) stops.push(t);
      }
    frontier = stops;
  }
  return null;
}

function fewest(values: (number | null)[]): number | null {
  const known = values.filter((v): v is number => v !== null);
  return known.length > 0 ? Math.min(...known) : null;
}

/**
 * Fewest moves for a knight or a same-coloured bishop of `color` to `square`, up to 3. 0 when
 * one stands there. Null when none gets there within the cap.
 * @param fen - Any position.
 * @param color - The side whose pieces move.
 * @param square - The target square.
 */
export function squareReach(fen: string, color: Color, square: Square): number | null {
  const g = grid(new Chess(fen));
  const target = index(square);
  return fewest(
    g.map((p, i) =>
      p?.color === color &&
      (p.type === "n" || (p.type === "b" && shade(nameOf(i)) === shade(square)))
        ? pieceReach(g, i, p.type, color, (t) => t === target)
        : null,
    ),
  );
}

function fileReachIn(g: Grid, color: Color, file: number): number | null {
  return fewest(
    g.map((p, i) =>
      p?.color === color && (p.type === "r" || p.type === "q")
        ? pieceReach(g, i, p.type, color, (t) => t % 8 === file)
        : null,
    ),
  );
}

/**
 * Fewest moves for a rook or queen of `color` to any square of `file`, up to 3.
 * @param fen - Any position.
 * @param color - The side whose pieces move.
 * @param file - A file letter.
 */
export const fileReach = (fen: string, color: Color, file: string) =>
  fileReachIn(grid(new Chess(fen)), color, FILES.indexOf(file));

/**
 * A rook or queen of `color` stands on the file or reaches it in one move.
 * @param g - The board.
 * @param color - The side.
 * @param file - A file letter.
 */
function usable(g: Grid, color: Color, file: string): boolean {
  const reach = fileReachIn(g, color, FILES.indexOf(file));
  return reach !== null && reach <= 1;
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
  const g = grid(new Chess(fen));
  return openFiles(fen).flatMap((file) =>
    COLORS.filter((color) => usable(g, color, file)).map((color) => ({ file, color })),
  );
}

/**
 * Half-open files a side's rook or queen stands on or reaches in one move.
 * @param fen - Any position.
 */
export function usableHalfOpenFiles(fen: string): HalfOpenFile[] {
  const g = grid(new Chess(fen));
  return halfOpenFiles(fen).filter((h) => usable(g, h.color, h.file));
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
 * Knight moves that lower the knight's reach to an own outpost from 2 to 1. The move goes to an
 * empty square no enemy pawn attacks. Rim outposts and outposts an own piece holds do not
 * count. One knight move lowers reach by one at most. By square, then step.
 * @param fen - Any position.
 */
export function knightRoutes(fen: string): Route[] {
  const g = grid(new Chess(fen));
  const out: Route[] = [];
  for (const o of outposts(fen)) {
    const target = index(o.square);
    if (o.rim || g[target]?.color === o.color) continue;
    const hit = (i: number) => i === target;
    const unsafe = pawnAttacked(g, other(o.color));
    g.forEach((p, s) => {
      if (p?.type !== "n" || p.color !== o.color) return;
      if (pieceReach(g, s, "n", o.color, hit) !== 2) return;
      for (const t of moves(g, "n", s))
        if (!g[t] && !unsafe.has(t) && pieceReach(g, t, "n", o.color, hit) === 1)
          out.push({ square: nameOf(s), to: nameOf(t), target: o.square, color: o.color });
    });
  }
  return out.sort(
    (a, b) => bySquare(a, b) || index(a.to) - index(b.to) || index(a.target) - index(b.target),
  );
}

/**
 * Pawn pushes, one or two squares, after which the pawn attacks an enemy pawn (Kmoch). Captures
 * do not count. By square, then step.
 * @param fen - Any position.
 */
export function levers(fen: string): Lever[] {
  const chess = new Chess(fen);
  const out: Lever[] = [];
  for (const color of COLORS) {
    const up = color === "w" ? 1 : -1;
    for (const square of pieces(chess, "p", color)) {
      const one = at(fileOf(square), rankOf(square) + up);
      if (!one || chess.get(one)) continue;
      const pushes = [one];
      const two = at(fileOf(square), rankOf(square) + 2 * up);
      if (rel(square, color) === 1 && two && !chess.get(two)) pushes.push(two);
      const enemyPawn = (s: Square | undefined) => {
        const p = s ? chess.get(s) : undefined;
        return p?.type === "p" && p.color === other(color);
      };
      for (const to of pushes)
        if (adjacent(fileOf(to)).some((f) => enemyPawn(at(f, rankOf(to) + up))))
          out.push({ square, to, color });
    }
  }
  return out.sort((a, b) => bySquare(a, b) || index(a.to) - index(b.to));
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
