import type { Game } from "./types";

/** Edges of the time-left buckets, in seconds: under 30 s, 30 to 120 s, over 120 s. */
export const CLOCK_BUCKET_LIMITS_S = [30, 120] as const;

/** How much time the mover had left before a move. */
export type ClockBucket = "under-30s" | "30-120s" | "over-120s";

// Lichess estimates a game at 40 moves: initial time plus 40 increments.
const ESTIMATED_MOVES = 40;

/**
 * Reads the mover's clock before a move: the clock after their previous move.
 *
 * @param game - A parsed game.
 * @param ply - The move's ply.
 * @returns Centiseconds left, or undefined for a game without clocks.
 */
export function timeLeftCs(game: Game, ply: number): number | undefined {
  if (!game.clock) return undefined;
  if (ply < 2) return game.clock.initialCs;
  return game.moves[ply - 2]?.clockAfterCs;
}

/**
 * Measures the time the mover spent on a move.
 *
 * @param game - A parsed game.
 * @param ply - The move's ply.
 * @returns Centiseconds spent, 0 or more, or undefined for a game without clocks.
 */
export function timeSpentCs(game: Game, ply: number): number | undefined {
  const left = timeLeftCs(game, ply);
  const after = game.moves[ply]?.clockAfterCs;
  if (!game.clock || left === undefined || after === undefined) return undefined;
  // Lichess adds the increment into the clock after a move, except on each side's first move.
  // Chess.com adds it on every move, the first included.
  const firstMoveIncrement = game.provider === "chesscom";
  const increment = ply < 2 && !firstMoveIncrement ? 0 : game.clock.incrementCs;
  // The export can store the initial clock a few centiseconds over, for example 30003.
  return Math.max(0, left + increment - after);
}

/**
 * Puts the time left before a move into a bucket.
 *
 * @param game - A parsed game.
 * @param ply - The move's ply.
 * @returns The bucket, or undefined for a game without clocks.
 */
export function clockBucket(game: Game, ply: number): ClockBucket | undefined {
  const left = timeLeftCs(game, ply);
  if (left === undefined) return undefined;
  const [low, high] = CLOCK_BUCKET_LIMITS_S;
  if (left < low * 100) return "under-30s";
  return left <= high * 100 ? "30-120s" : "over-120s";
}

/**
 * Gives the time a player can spend on an average move: the Lichess game estimate over 40 moves.
 *
 * @param game - A parsed game.
 * @returns Centiseconds per move, or undefined for a game without clocks.
 */
export function moveBudgetCs(game: Game): number | undefined {
  if (!game.clock) return undefined;
  return (game.clock.initialCs + ESTIMATED_MOVES * game.clock.incrementCs) / ESTIMATED_MOVES;
}
