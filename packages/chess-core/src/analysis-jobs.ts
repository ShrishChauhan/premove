import { Chess } from "chess.js";

import type { Color, Eval, Game } from "./types";

/** The first ply to analyze when Lichess sends no middlegame ply. */
export const DEFAULT_MIDDLEGAME_PLY = 20;

/** One user move that the report needs evals for. */
export type AnalysisJob = {
  gameId: string;
  ply: number;
  /** The move the user played, in UCI notation. */
  uci: string;
  fenBefore: string;
  fenAfter: string;
  /** Lichess evals before and after the move. When set, the move needs no engine search. */
  lichess?: { before: Eval; after: Eval };
};

/**
 * Lists the user's moves from the middlegame on, with the positions the engine needs.
 *
 * @param game - A parsed game.
 * @param color - The user's color in this game.
 * @returns One job per user move, in ply order.
 */
export function analysisJobs(game: Game, color: Color): AnalysisJob[] {
  const start = game.division.middle ?? DEFAULT_MIDDLEGAME_PLY;
  const jobs: AnalysisJob[] = [];
  for (const move of game.moves) {
    if (move.color !== color || move.ply < start) continue;
    const job: AnalysisJob = {
      gameId: game.id,
      ply: move.ply,
      uci: move.uci,
      fenBefore: move.fenBefore,
      fenAfter: game.moves[move.ply + 1]?.fenBefore ?? playMove(move.fenBefore, move.uci),
    };
    // Lichess evals are the evals after each ply, so the eval before this move is the previous one.
    const before = game.moves[move.ply - 1]?.evalAfter;
    if (before && move.evalAfter) job.lichess = { before, after: move.evalAfter };
    jobs.push(job);
  }
  return jobs;
}

function playMove(fen: string, uci: string): string {
  const chess = new Chess(fen);
  chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  return chess.fen();
}
