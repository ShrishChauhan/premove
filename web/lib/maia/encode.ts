// The Maia-2 input encoder, ported from maia2 0.11.0 (MIT, CSSLab) `preprocessing`.
// The model always sees white to move: for black, the board is mirrored and the moves are
// mirrored back. Tests compare it with the Python encoder on fixtures.json.
import { Chess } from "chess.js";

const FILES = "abcdefgh";
const PIECES = "PNBRQK";
const PLANES = 18;

const squareName = (square: number) => `${FILES[square % 8]}${Math.floor(square / 8) + 1}`;

function buildMoves(): string[] {
  const moves: string[] = [];
  // maia2 lists, for each square, the queen moves and then the knight moves of an empty
  // board, both from the highest target square down.
  for (let from = 0; from < 64; from++) {
    const queen: number[] = [];
    const knight: number[] = [];
    for (let to = 63; to >= 0; to--) {
      const files = Math.abs((to % 8) - (from % 8));
      const ranks = Math.abs(Math.floor(to / 8) - Math.floor(from / 8));
      if (to !== from && (files === 0 || ranks === 0 || files === ranks)) queen.push(to);
      if (files * ranks === 2) knight.push(to);
    }
    for (const to of [...queen, ...knight]) moves.push(squareName(from) + squareName(to));
  }
  // Then white promotions: straight, left, right, each as q, r, b, n.
  for (let file = 0; file < 8; file++) {
    for (const target of [file, file - 1, file + 1].filter((t) => t >= 0 && t < 8)) {
      for (const piece of "qrbn") moves.push(`${FILES[file]}7${FILES[target]}8${piece}`);
    }
  }
  return moves;
}

/** The 1,880 moves of the model's output, in maia2's order. */
export const MAIA_MOVES: readonly string[] = buildMoves();
const MOVE_INDEX = new Map(MAIA_MOVES.map((move, i) => [move, i]));

/**
 * Maps a rating to maia2's bin: 0 under 1100, 1 to 9 per 100 points, 10 from 2000.
 *
 * @param elo - A rating.
 * @returns The bin, 0 to 10.
 */
export function eloBin(elo: number): number {
  if (elo < 1100) return 0;
  if (elo >= 2000) return 10;
  return Math.floor((elo - 1100) / 100) + 1;
}

const swapCase = (text: string) =>
  [...text].map((c) => (c === c.toUpperCase() ? c.toLowerCase() : c.toUpperCase())).join("");

/**
 * Mirrors a FEN top to bottom and swaps the colors, as python-chess `Board.mirror()` does.
 *
 * @param fen - A FEN.
 * @returns The mirrored FEN.
 */
export function mirrorFen(fen: string): string {
  const [board = "", turn, castling = "-", ep = "-", ...clocks] = fen.trim().split(/\s+/);
  const rights = [..."KQkq"].filter((c) => castling.includes(swapCase(c))).join("");
  const mirroredEp = ep === "-" ? "-" : `${ep[0]}${9 - Number(ep[1])}`;
  return [
    swapCase(board.split("/").reverse().join("/")),
    turn === "w" ? "b" : "w",
    rights || "-",
    mirroredEp,
    ...clocks,
  ].join(" ");
}

/**
 * Mirrors a UCI move top to bottom. It maps moves between the model's frame and the board.
 *
 * @param uci - A move such as `e7e8q`.
 * @returns The mirrored move, such as `e2e1q`.
 */
export function mirrorUci(uci: string): string {
  const rank = (i: number) => String(9 - Number(uci[i]));
  return `${uci[0]}${rank(1)}${uci[2]}${rank(3)}${uci.slice(4)}`;
}

/** One position as the model takes it. */
export type MaiaInput = {
  /** 18 planes of 8 by 8, flat: plane * 64 + rank * 8 + file. */
  boards: Float32Array;
  /** Indices into `MAIA_MOVES` of the legal moves, in the model's frame. */
  legal: number[];
  /** True when black is to move, so the board was mirrored. */
  black: boolean;
};

/**
 * Encodes a position for Maia-2: 12 piece planes, the turn, 4 castling planes and the en
 * passant square, plus the legal moves.
 *
 * @param fen - The position.
 * @returns The model input.
 * @throws When chess.js rejects the FEN.
 */
export function encodePosition(fen: string): MaiaInput {
  const black = fen.trim().split(/\s+/)[1] === "b";
  const view = black ? mirrorFen(fen) : fen;
  const chess = new Chess(view);
  const [board = "", turn, castling = "-", ep = "-"] = view.split(" ");
  const boards = new Float32Array(PLANES * 64);
  board.split("/").forEach((row, i) => {
    let file = 0;
    for (const c of row) {
      if (c >= "1" && c <= "8") {
        file += Number(c);
        continue;
      }
      const plane = PIECES.indexOf(c.toUpperCase()) + (c === c.toUpperCase() ? 0 : 6);
      boards[plane * 64 + (7 - i) * 8 + file] = 1;
      file++;
    }
  });
  const fill = (plane: number) => boards.fill(1, plane * 64, plane * 64 + 64);
  if (turn === "w") fill(12);
  [..."KQkq"].forEach((right, i) => castling.includes(right) && fill(13 + i));
  if (ep !== "-") boards[17 * 64 + (Number(ep[1]) - 1) * 8 + FILES.indexOf(ep[0] ?? "")] = 1;
  const legal = chess
    .moves({ verbose: true })
    .map((move) => MOVE_INDEX.get(move.from + move.to + (move.promotion ?? "")))
    .filter((i): i is number => i !== undefined);
  return { boards, legal, black };
}

/** One legal move and the odds that a player of the given rating plays it. */
export type MoveOdds = { uci: string; p: number };

/**
 * Turns model logits into odds over the legal moves, highest first, in the board's frame.
 *
 * @param logits - The model's 1,880 move logits.
 * @param legal - The legal move indices from `encodePosition`.
 * @param black - True when black is to move.
 * @returns The legal moves with their odds. They sum to 1.
 */
export function moveOdds(logits: ArrayLike<number>, legal: number[], black: boolean): MoveOdds[] {
  const top = Math.max(...legal.map((i) => logits[i] ?? -Infinity));
  const weights = legal.map((i) => Math.exp((logits[i] ?? -Infinity) - top));
  const total = weights.reduce((sum, w) => sum + w, 0);
  return legal
    .map((i, k) => {
      const uci = MAIA_MOVES[i] ?? "";
      return { uci: black ? mirrorUci(uci) : uci, p: (weights[k] ?? 0) / total };
    })
    .sort((a, b) => b.p - a.p);
}
