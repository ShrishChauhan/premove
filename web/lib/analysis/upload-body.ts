import type { components } from "@premove/api-client";
import { type AnalysisJob, type Game, type Line, moveFacts } from "@premove/chess-core";

import engine from "@/lib/engine/engine.json";
import { type MoveAnalysis, SHALLOW_NODES } from "@/lib/engine/pool";

/** Body of `POST /games/{game_id}/analysis`, from the generated API client. */
export type AnalysisUpload = components["schemas"]["AnalysisUpload"];
type SearchSettings = components["schemas"]["SearchSettings"];
type UploadMove = components["schemas"]["UploadMove"];
type UploadFacts = components["schemas"]["UploadFacts"];

/** The API accepts at most this many PV moves per line. */
export const MAX_PV_MOVES = 20;

/**
 * The line search behind every uploaded line (ADR 0014): the shallow pass of ADR 0012.
 *
 * The generated type pins the hash to the API constant. An API test checks that constant
 * against `engine.json`, and a web test checks the generated schema, so the cast holds.
 */
export const UPLOAD_SEARCH: SearchSettings = {
  nodes: SHALLOW_NODES,
  multipv: 2,
  engine_sha256: engine.sha256 as SearchSettings["engine_sha256"],
};

/**
 * Builds the analysis upload of one game.
 *
 * Lines come from the shallow pass, also when the full pass set the evals. `eval_after` and
 * the facts come from the kept pass, as in the report.
 *
 * @param game - The parsed game.
 * @param jobs - The game's jobs from `analysisJobs`.
 * @param analyses - The pool's analyses for this game.
 * @returns The body, or null when a job has no analysis or no lines. An empty `jobs` list
 *   gives a body with no moves, which marks a short game analyzed.
 */
export function uploadBody(
  game: Game,
  jobs: AnalysisJob[],
  analyses: MoveAnalysis[],
): AnalysisUpload | null {
  const byPly = new Map(analyses.map((a) => [a.ply, a]));
  const moves: UploadMove[] = [];
  for (const job of jobs) {
    const analysis = byPly.get(job.ply);
    const lines = analysis?.shallowLines ?? analysis?.lines;
    if (!analysis || !lines?.length) return null;
    moves.push({
      ply: job.ply,
      eval_after: analysis.evalAfter,
      lines: lines.map(uploadLine),
      facts: uploadFacts(moveFacts(game, job, analysis)),
    });
  }
  return { search: UPLOAD_SEARCH, moves };
}

function uploadLine(line: Line): UploadMove["lines"][number] {
  const pv = line.pv?.length ? line.pv : [line.uci];
  return { eval: line.eval, pv: pv.slice(0, MAX_PV_MOVES) };
}

// chess-core names facts in camel case. The API takes snake case and no undefined values.
function uploadFacts(facts: ReturnType<typeof moveFacts>): UploadFacts {
  const out: UploadFacts = {
    drop: facts.drop,
    error_class: facts.errorClass,
    missed_mate: facts.missedMate,
    phase: facts.phase,
    center: facts.center,
    motifs: facts.motifs,
  };
  if (facts.clockBucket !== undefined) out.clock_bucket = facts.clockBucket;
  if (facts.criticality !== undefined) out.criticality = facts.criticality;
  if (facts.timeUse !== undefined) out.time_use = facts.timeUse;
  return out;
}
