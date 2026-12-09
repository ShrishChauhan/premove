import { Chess } from "chess.js";
import type { Color as ChessColor, Square } from "chess.js";

import type { Eval } from "./types";
import { winChance } from "./win-chance";

/**
 * Probe positions for the coach (G2c, design section 3).
 *
 * A key-piece probe removes one piece. The engine searches the probe position, and the drop
 * in the owner's win chance is the piece's real worth there. A pair probe removes two of the
 * five pieces with the largest effect, to find pieces that only matter together.
 */

/** One probe position and the squares whose pieces it removes. */
export type Probe = { kind: "key" | "pair"; squares: Square[]; fen: string };

/** A key-piece probe's square and its effect, from `effect`. */
export type PieceEffect = { square: Square; effect: number };

/** Only pieces this large get probes. Pawns and kings never do. */
const PROBED = new Set(["n", "b", "r", "q"]);
/** Pair probes use this many pieces, so at most 10 pairs. */
export const PAIR_PIECES = 5;
/** The castling right lost when the rook on this square goes. */
const ROOK_RIGHTS: Partial<Record<Square, string>> = { a1: "Q", h1: "K", a8: "q", h8: "k" };

const files = "abcdefgh";
/** Every square in python-chess order: a1, b1, ..., h8. */
const SQUARES: Square[] = Array.from(
  { length: 64 },
  (_, i) => `${files[i % 8] ?? "a"}${Math.floor(i / 8) + 1}` as Square,
);

/**
 * The position without the pieces on `squares`, or undefined when it is illegal.
 *
 * @param fen - Any position.
 * @param squares - Squares of knights, bishops, rooks or queens.
 * @returns The probe FEN. Undefined when the side not to move would stand in check.
 */
function without(fen: string, squares: Square[]): string | undefined {
  const chess = new Chess(fen);
  for (const s of squares) chess.remove(s);
  const fields = chess.fen().split(" ");
  let rights = fen.split(" ")[2] ?? "-";
  for (const s of squares) rights = rights.replace(ROOK_RIGHTS[s] ?? "#", "");
  fields[2] = rights === "" ? "-" : rights;
  const probe = fields.join(" ");
  const board = new Chess(probe, { skipValidation: true });
  const mover: ChessColor = board.turn();
  const other: ChessColor = mover === "w" ? "b" : "w";
  const king = board.findPiece({ type: "k", color: other })[0];
  if (!king || board.isAttacked(king, mover)) return undefined;
  return probe;
}

/**
 * One probe per knight, bishop, rook and queen of both sides.
 *
 * @param fen - Any position.
 * @returns Legal probes, in square order from a1 to h8.
 */
export function keyProbes(fen: string): Probe[] {
  const chess = new Chess(fen);
  const out: Probe[] = [];
  for (const square of SQUARES) {
    const piece = chess.get(square);
    if (!piece || !PROBED.has(piece.type)) continue;
    const probe = without(fen, [square]);
    if (probe) out.push({ kind: "key", squares: [square], fen: probe });
  }
  return out;
}

/**
 * Pairs of the `PAIR_PIECES` pieces with the largest effect.
 *
 * @param fen - The position of the key-piece probes.
 * @param effects - The key-piece probe results.
 * @returns Legal pair probes, the largest effects first. Each pair lists its squares in that order.
 */
export function pairProbes(fen: string, effects: readonly PieceEffect[]): Probe[] {
  const top = [...effects].sort((a, b) => b.effect - a.effect).slice(0, PAIR_PIECES);
  const out: Probe[] = [];
  top.forEach((a, i) => {
    for (const b of top.slice(i + 1)) {
      const probe = without(fen, [a.square, b.square]);
      if (probe) out.push({ kind: "pair", squares: [a.square, b.square], fen: probe });
    }
  });
  return out;
}

/**
 * The owner's loss in win chance when its piece is gone.
 *
 * @param base - The eval of the real position, from White's view.
 * @param probe - The eval of the probe position, from White's view.
 * @param owner - The color of the removed piece.
 * @param sideToMove - The side to move in both positions.
 * @returns Points from -100 to 100. Positive when the owner is worse off without the piece.
 */
export function effect(base: Eval, probe: Eval, owner: ChessColor, sideToMove: ChessColor): number {
  const side = sideToMove === "w" ? "white" : "black";
  const white = winChance(base, side) - winChance(probe, side);
  return owner === "w" ? white : -white;
}
