import type { AnalysisJob } from "./analysis-jobs";
import { center, hangsPiece, missedCapture, splitObvious } from "./board-tags";
import type { Center } from "./board-tags";
import { clockBucket } from "./clock";
import type { ClockBucket } from "./clock";
import { criticality, errorClass, phase, timeUse } from "./move-tags";
import type { Criticality, ErrorClass, Phase, TimeUse } from "./move-tags";
import type { Eval, Game, Line } from "./types";
import { moverDrop } from "./win-chance";

/** The evals for one user move, from the engine or from Lichess. */
export type AnalyzedMove = {
  gameId: string;
  ply: number;
  source: "engine" | "lichess";
  /** Best eval before the move, from White's view. */
  evalBefore: Eval;
  /** Eval after the move the user played, from White's view. */
  evalAfter: Eval;
  /** The top 2 lines before the move. Lichess evals have none. */
  lines?: Line[];
  /** The pass whose evals this move keeps (ADR 0012). Engine moves only. One-pass runs keep "full". */
  pass?: "shallow" | "full";
};

/** A board fact that the report counts only on inaccuracies or worse. */
export type Motif = "hangs-piece" | "missed-capture";

/** Every tag of one user move that the report cards count. */
export type MoveFacts = {
  gameId: string;
  ply: number;
  /** The mover's drop in win chance, in points from 0 to 100. */
  drop: number;
  errorClass: ErrorClass;
  /** The mover had a forced mate before the move and none after it. */
  missedMate: boolean;
  phase: Phase;
  /** Undefined for a game without clocks. */
  clockBucket?: ClockBucket;
  /** Undefined for a move without engine lines, such as a Lichess eval. */
  criticality?: Criticality;
  timeUse?: TimeUse;
  center: Center;
  motifs: Motif[];
};

const GRADES: ErrorClass[] = ["good", "inaccuracy", "mistake", "blunder"];

/**
 * Collects every tag of one user move.
 *
 * @param game - The parsed game.
 * @param job - The move's analysis job. It gives the positions before and after the move.
 * @param analysis - The move's evals and lines.
 * @returns The move facts. A missed mate grades at least `mistake`. Motifs are set only on
 *   inaccuracies or worse.
 */
export function moveFacts(game: Game, job: AnalysisJob, analysis: AnalyzedMove): MoveFacts {
  const { fenBefore, ply } = job;
  const { evalBefore, evalAfter, lines } = analysis;
  const mover = fenBefore.split(" ")[1] === "b" ? -1 : 1;
  const missedMate = hasMate(evalBefore, mover) && !hasMate(evalAfter, mover);
  let grade = errorClass(fenBefore, evalBefore, evalAfter);
  // Win chance treats a won position as nearly 100, so a lost mate can grade as good.
  if (missedMate && GRADES.indexOf(grade) < GRADES.indexOf("mistake")) grade = "mistake";
  const best = lines?.[0]?.uci;
  const previous = game.moves[ply - 1];
  const position = splitObvious(criticality(fenBefore, lines), fenBefore, best ?? "", previous);
  const motifs: Motif[] = [];
  if (grade !== "good") {
    if (hangsPiece(job.fenAfter)) motifs.push("hangs-piece");
    if (best && missedCapture(fenBefore, job.uci, best)) motifs.push("missed-capture");
  }
  return {
    gameId: job.gameId,
    ply,
    drop: moverDrop(fenBefore, evalBefore, evalAfter),
    errorClass: grade,
    missedMate,
    phase: phase(game, ply),
    clockBucket: clockBucket(game, ply),
    criticality: position,
    timeUse: timeUse(game, ply, position),
    center: center(fenBefore),
    motifs,
  };
}

// Mate 0 after a move means the mover just mated, so it counts as a mate for the mover.
function hasMate(value: Eval, mover: number): boolean {
  return value.kind === "mate" && (value.mate === 0 || Math.sign(value.mate) === mover);
}
