import { type AnalysisJob, type AnalyzedMove, type Game, moveFacts } from "@premove/chess-core";

import type { GuestMove } from "@/lib/session/guest-plan";

/** The planner reads the newest 20 analyzed games, as `RECENT_GAMES` in the sessions store. */
const RECENT_GAMES = 20;

/**
 * Builds the planner's moves from the report's games and analyses, with the rule of
 * `load_inputs` in `api/src/premove/sessions/store.py`: the user's moves of the newest 20
 * analyzed games.
 *
 * Fields match what the upload stores in `move_analysis`. The ply is 1-based. The best move
 * and the eval before come from the first engine line. A move without an engine line stays out.
 *
 * @param games - The user's games.
 * @param jobs - The user's moves, from `analysisJobs`.
 * @param analyses - The evals and lines of the analyzed moves.
 * @returns The moves, newest game first. Evals stay in White's view, as `AnalyzedMove` holds them.
 */
export function guestMoves(
  games: Game[],
  jobs: AnalysisJob[],
  analyses: AnalyzedMove[],
): GuestMove[] {
  const byMove = new Map(analyses.map((a) => [`${a.gameId}:${a.ply}`, a]));
  const analyzed = new Set(analyses.map((a) => a.gameId));
  const recent = games
    .filter((game) => analyzed.has(game.id))
    .sort((a, b) => b.createdAt - a.createdAt || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    .slice(0, RECENT_GAMES);
  const moves: GuestMove[] = [];
  for (const game of recent) {
    for (const job of jobs) {
      if (job.gameId !== game.id) continue;
      const analysis = byMove.get(`${job.gameId}:${job.ply}`);
      const best = analysis?.lines?.[0];
      if (!analysis || !best) continue;
      const facts = moveFacts(game, job, analysis);
      moves.push({
        gameId: game.id,
        playedAt: game.createdAt,
        ply: job.ply + 1,
        epd: job.fenBefore.split(" ").slice(0, 4).join(" "),
        moveUci: job.uci,
        bestMoveUci: best.uci,
        evalBefore: best.eval,
        evalAfter: analysis.evalAfter,
        error: facts.errorClass,
        tags: facts.criticality ? [`criticality:${facts.criticality}`] : [],
      });
    }
  }
  return moves;
}
