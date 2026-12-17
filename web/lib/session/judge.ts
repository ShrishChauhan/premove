import { type Eval, INACCURACY_DROP, type Line, moverDrop } from "@premove/chess-core";
import { Chess } from "chess.js";

import { playUci } from "@/lib/session/position";

/** The result of an own-game move. `needs-engine` asks the caller to search the new position. */
export type Verdict = "correct" | "wrong" | "needs-engine";

/**
 * Judges a move on an own-game item.
 *
 * @param fen - The item position.
 * @param moveUci - The user's move. The promotion letter counts.
 * @param solutionUci - The stored solution.
 * @param best - The engine's best line in the item position.
 * @param after - The eval after the user's move, from White's view, when the caller searched it.
 * @returns `correct` for the solution, or for a move that loses less than `INACCURACY_DROP`
 *   points of win chance. `needs-engine` for another move without `after`.
 */
export function isOwnGameCorrect(
  fen: string,
  moveUci: string,
  solutionUci: string,
  best: Line,
  after?: Eval,
): Verdict {
  if (moveUci === solutionUci) return "correct";
  if (!after) return "needs-engine";
  return moverDrop(fen, best.eval, after) < INACCURACY_DROP ? "correct" : "wrong";
}

/** c9 PR A: a move within 2 points of the best gets full credit. */
export const FULL_CREDIT_DROP = 2;

/**
 * Grades a solving own-game move by how close it came to the best, for `attempts.score`.
 *
 * @param drop - The mover's win-chance drop against the engine's best line.
 * @returns 1 within `FULL_CREDIT_DROP` points, 0 at `INACCURACY_DROP` or more, linear between.
 */
export function ownGameScore(drop: number): number {
  if (drop <= FULL_CREDIT_DROP) return 1;
  if (drop >= INACCURACY_DROP) return 0;
  return (INACCURACY_DROP - drop) / (INACCURACY_DROP - FULL_CREDIT_DROP);
}

/**
 * Judges one user move of a Lichess puzzle.
 *
 * @param fen - The position before the move.
 * @param moveUci - The user's move. The promotion letter counts.
 * @param expectedUci - The stored move.
 * @param isLast - True on the puzzle's last move.
 * @returns True for the stored move. On the last move, any mate also counts, as on Lichess.
 */
export function isPuzzleMoveCorrect(
  fen: string,
  moveUci: string,
  expectedUci: string,
  isLast: boolean,
): boolean {
  if (moveUci === expectedUci) return true;
  if (!isLast) return false;
  const chess = new Chess(fen);
  return playUci(chess, moveUci) !== undefined && chess.isCheckmate();
}
