import type { Line } from "./types";
import { winChance } from "./win-chance";

/*
 * Two futures (c9 PR D): the fallback after the reveal gate failed twice
 * (plans/c9c-two-futures.md). It shows the game move line and the engine line with their win
 * chances, and names no change on the board.
 */

/** The most plies each future shows. */
export const FUTURE_PLIES = 6;

/** One future: its moves in UCI and the mover's win chance from its line eval. */
export type Future = { moves: string[]; win: number };

/** The game move line and the engine line from the same start. */
export type TwoFutures = { played: Future; best: Future };

/** Engine output for {@link twoFutures}. */
export type TwoFuturesInput = {
  /** The start position. Its side to move is the mover. */
  fen: string;
  /** The mover's game move, in UCI. */
  played: string;
  /** MultiPV lines in `fen`, best first. */
  lines: readonly Line[];
  /** The best line after the played move. Absent when the move leaves no legal reply. */
  after?: Line;
};

const movesOf = (line: Line) => line.pv ?? [line.uci];

/**
 * Builds the two futures from engine output. No engine call inside.
 *
 * @param input - See {@link TwoFuturesInput}.
 * @returns Both futures, or undefined with no best line other than the played move or no
 *   line after it. The best future is MultiPV 2 when the played move is best.
 */
export function twoFutures(input: TwoFuturesInput): TwoFutures | undefined {
  const { fen, played, lines, after } = input;
  const best = lines[0]?.uci === played ? lines[1] : lines[0];
  if (!best || !after) return undefined;
  const white = fen.split(" ")[1] !== "b";
  // winChance gives White's view. Only the mate 0 case reads the side to move.
  const forMover = (line: Line, whiteToMove: boolean) => {
    const chance = winChance(line.eval, whiteToMove ? "white" : "black");
    return white ? chance : 100 - chance;
  };
  return {
    played: {
      moves: [played, ...movesOf(after)].slice(0, FUTURE_PLIES),
      win: forMover(after, !white),
    },
    best: { moves: movesOf(best).slice(0, FUTURE_PLIES), win: forMover(best, white) },
  };
}
