import type { AnalysisJob, Eval } from "@premove/chess-core";

import { type MoveAnalysis, PARTIAL_REPORT_GAMES } from "@/lib/engine/pool";

// Lab code for session C4b. C5 writes the real win chance and error levels in chess-core.

/** Drops in the mover's win chance, in points from 0 to 100. The Lichess levels. */
export const ERROR_LEVELS = { inaccuracy: 5, mistake: 10, blunder: 15 } as const;

/** Shallow drops, in points, that flag a move for the full search. All stay below 5. */
export const FLAG_THRESHOLDS = [1, 2, 3, 5] as const;

/** A recall from fewer reference errors than this is marked low confidence. */
export const MIN_CONFIDENT_ERRORS = 20;

/** One value per error level. */
export type Levels<T> = Record<keyof typeof ERROR_LEVELS, T>;

/** One finished pool run, as the experiment needs it. */
export type PassResult = {
  analyses: MoveAnalysis[];
  /** Seconds until the partial report was ready. Undefined when the run never got there. */
  partialSeconds?: number;
  totalSeconds: number;
};

/** The projected result of two-pass analysis at one flag threshold. */
export type TwoPassRow = {
  threshold: number;
  /** Share of engine moves that the shallow pass flags. */
  flaggedShare: number;
  /** Reference errors at or above each level. */
  errors: Levels<number>;
  /** Share of those errors that the shallow pass flags. Null when there are none. */
  recall: Levels<number | null>;
  /** True when the level has fewer than `MIN_CONFIDENT_ERRORS` reference errors. */
  lowConfidence: Levels<boolean>;
  projectedPartialSeconds?: number;
  projectedTotalSeconds: number;
};

type Side = "white" | "black";

// Lichess clamps evals to 1,000 cp before the logistic curve.
const MAX_CP = 1000;
const CURVE = 0.00368208;

/**
 * Converts an eval to the chance to win, with the published Lichess formula.
 *
 * @param value - The eval, from White's view.
 * @param sideToMove - The side to move. It only decides who is mated at mate 0.
 * @returns White's win chance, from 0 to 100.
 */
export function winChance(value: Eval, sideToMove: Side): number {
  if (value.kind === "mate") {
    if (value.mate === 0) return sideToMove === "white" ? 0 : 100;
    return value.mate > 0 ? 100 : 0;
  }
  const cp = Math.max(-MAX_CP, Math.min(MAX_CP, value.cp));
  return 50 + 50 * (2 / (1 + Math.exp(-CURVE * cp)) - 1);
}

/**
 * Measures how much win chance the mover lost with the move.
 *
 * @param job - The move. The side to move in `fenBefore` is the mover.
 * @param analysis - The evals before and after the move.
 * @returns The drop in points. Negative when the evals say the move gained.
 */
export function moverDrop(job: AnalysisJob, analysis: MoveAnalysis): number {
  const mover = sideToMove(job.fenBefore);
  const other = mover === "white" ? "black" : "white";
  const before = winChance(analysis.evalBefore, mover);
  const after = winChance(analysis.evalAfter, other);
  return mover === "white" ? before - after : after - before;
}

/**
 * Projects two-pass analysis from a shallow run and the reference run on the same jobs.
 *
 * A move is flagged when its shallow drop is at least `threshold`. Flagged moves would get
 * the reference search. The projected time adds the reference time of flagged moves to the
 * shallow time. Lichess moves are left out.
 *
 * @param input - The runs to compare.
 * @param input.jobs - The jobs both runs analyzed, in job order.
 * @param input.shallow - The shallow run.
 * @param input.reference - The reference run at 50,000 nodes.
 * @param input.threshold - The shallow drop, in points, that flags a move.
 * @returns The flagged share, recall per error level and projected times.
 */
export function simulateTwoPass(input: {
  jobs: AnalysisJob[];
  shallow: PassResult;
  reference: PassResult;
  threshold: number;
}): TwoPassRow {
  const { jobs, shallow, reference, threshold } = input;
  const jobByKey = new Map(jobs.map((j) => [key(j), j]));
  const shallowByKey = new Map(shallow.analyses.map((a) => [key(a), a]));
  const partialGames = new Set(
    [...new Set(jobs.map((j) => j.gameId))].slice(0, PARTIAL_REPORT_GAMES),
  );

  const errors: Levels<number> = { inaccuracy: 0, mistake: 0, blunder: 0 };
  const caught: Levels<number> = { inaccuracy: 0, mistake: 0, blunder: 0 };
  const ms = { all: 0, flagged: 0, partialAll: 0, partialFlagged: 0 };
  let moves = 0;
  let flaggedMoves = 0;

  for (const ref of reference.analyses) {
    const j = jobByKey.get(key(ref));
    if (ref.source !== "engine" || !j) continue;
    const low = shallowByKey.get(key(ref));
    // A move without a shallow result would get the full search.
    const flagged = !low || moverDrop(j, low) >= threshold;
    const drop = moverDrop(j, ref);
    for (const level of LEVEL_NAMES) {
      if (drop < ERROR_LEVELS[level]) continue;
      errors[level]++;
      if (flagged) caught[level]++;
    }
    moves++;
    ms.all += ref.ms;
    if (flagged) {
      flaggedMoves++;
      ms.flagged += ref.ms;
    }
    if (partialGames.has(ref.gameId)) {
      ms.partialAll += ref.ms;
      if (flagged) ms.partialFlagged += ref.ms;
    }
  }

  const share = (part: number, all: number) => (all ? part / all : 0);
  const partial =
    shallow.partialSeconds !== undefined && reference.partialSeconds !== undefined
      ? shallow.partialSeconds + reference.partialSeconds * share(ms.partialFlagged, ms.partialAll)
      : undefined;
  return {
    threshold,
    flaggedShare: share(flaggedMoves, moves),
    errors,
    recall: mapLevels((level) => (errors[level] ? caught[level] / errors[level] : null)),
    lowConfidence: mapLevels((level) => errors[level] < MIN_CONFIDENT_ERRORS),
    projectedPartialSeconds: partial,
    projectedTotalSeconds:
      shallow.totalSeconds + reference.totalSeconds * share(ms.flagged, ms.all),
  };
}

const LEVEL_NAMES = Object.keys(ERROR_LEVELS) as (keyof typeof ERROR_LEVELS)[];

function mapLevels<T>(value: (level: keyof typeof ERROR_LEVELS) => T): Levels<T> {
  return { inaccuracy: value("inaccuracy"), mistake: value("mistake"), blunder: value("blunder") };
}

function key(move: { gameId: string; ply: number }): string {
  return `${move.gameId} ${move.ply}`;
}

function sideToMove(fen: string): Side {
  return fen.split(" ")[1] === "b" ? "black" : "white";
}
