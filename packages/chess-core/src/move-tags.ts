import { DEFAULT_MIDDLEGAME_PLY } from "./analysis-jobs";
import { CLOCK_BUCKET_LIMITS_S, moveBudgetCs, timeLeftCs, timeSpentCs } from "./clock";
import type { Eval, Game, Line } from "./types";
import { moverDrop } from "./win-chance";

/** Win-chance drop, in points, that makes a move an inaccuracy. Lichess uses the same level. */
export const INACCURACY_DROP = 5;
/** Win-chance drop, in points, that makes a move a mistake. */
export const MISTAKE_DROP = 10;
/** Win-chance drop, in points, that makes a move a blunder. */
export const BLUNDER_DROP = 15;
/** Gap between the two best moves, in points, that makes a position critical. */
export const CRITICAL_GAP = 10;
/** A gap under this many points makes a position flexible. */
export const FLEXIBLE_GAP = 2;
/** A move faster than this share of the move budget is fast. */
export const FAST_SHARE = 0.5;
/** A move slower than this share of the move budget is slow. */
export const SLOW_SHARE = 2;

/** How much win chance a move lost. */
export type ErrorClass = "good" | "inaccuracy" | "mistake" | "blunder";

/** The phase of the game at a move. */
export type Phase = "opening" | "middlegame" | "endgame";

/**
 * How many moves keep the eval. Critical: only one good move. Obvious: a critical position whose
 * best move is easy to see (`splitObvious` in `board-tags.ts`). Flexible: several good moves.
 * Forced: one legal move. Normal: the rest.
 */
export type Criticality = "critical" | "obvious" | "normal" | "flexible" | "forced";

/** A mismatch between time spent and how much the position needed it. */
export type TimeUse = "rushed-critical" | "slow-flexible";

/**
 * Grades a move by the mover's drop in win chance, with the Lichess levels.
 *
 * @param fenBefore - The position before the move.
 * @param evalBefore - The best eval before the move, from White's view.
 * @param evalAfter - The eval after the played move, from White's view.
 * @returns The error class.
 */
export function errorClass(fenBefore: string, evalBefore: Eval, evalAfter: Eval): ErrorClass {
  const drop = moverDrop(fenBefore, evalBefore, evalAfter);
  if (drop >= BLUNDER_DROP) return "blunder";
  if (drop >= MISTAKE_DROP) return "mistake";
  return drop >= INACCURACY_DROP ? "inaccuracy" : "good";
}

/**
 * Finds the phase of a move from the Lichess division.
 *
 * @param game - A parsed game.
 * @param ply - The move's ply.
 * @returns The phase. Without a Lichess middlegame ply, the middlegame starts at ply 20.
 */
export function phase(game: Game, ply: number): Phase {
  const { middle, end } = game.division;
  if (end !== undefined && ply >= end) return "endgame";
  return ply >= (middle ?? DEFAULT_MIDDLEGAME_PLY) ? "middlegame" : "opening";
}

/**
 * Measures how many moves keep the eval, from the gap between the two best lines.
 *
 * @param fenBefore - The position before the move. Its side to move is the mover.
 * @param lines - The engine's top 2 lines before the move, best first.
 * @returns The criticality, or undefined when the move has no lines (Lichess evals).
 */
export function criticality(fenBefore: string, lines: Line[] | undefined): Criticality | undefined {
  const [best, second] = lines ?? [];
  if (!best) return undefined;
  if (!second) return "forced";
  // The gap is the drop the mover takes by playing the second-best move.
  const gap = moverDrop(fenBefore, best.eval, second.eval);
  if (gap >= CRITICAL_GAP) return "critical";
  return gap < FLEXIBLE_GAP ? "flexible" : "normal";
}

/**
 * Flags time spent that does not fit the position.
 *
 * @param game - A parsed game.
 * @param ply - The move's ply.
 * @param position - The criticality of the position before the move.
 * @returns `rushed-critical` for a fast move on a critical position with 30 s or more left.
 *   `slow-flexible` for a slow move on a flexible position. Undefined otherwise.
 */
export function timeUse(
  game: Game,
  ply: number,
  position: Criticality | undefined,
): TimeUse | undefined {
  const spent = timeSpentCs(game, ply);
  const left = timeLeftCs(game, ply);
  const budget = moveBudgetCs(game);
  if (spent === undefined || left === undefined || budget === undefined) return undefined;
  // Under 30 s the clock forces fast moves, so a fast move there is no choice.
  if (
    position === "critical" &&
    spent < FAST_SHARE * budget &&
    left >= CLOCK_BUCKET_LIMITS_S[0] * 100
  ) {
    return "rushed-critical";
  }
  if (position === "flexible" && spent > SLOW_SHARE * budget) return "slow-flexible";
  return undefined;
}
