import { Chess } from "chess.js";

import { isPuzzleMoveCorrect } from "@/lib/session/judge";
import { playUci, toFen } from "@/lib/session/position";

/** A puzzle in progress. `index` points at the user's next move in `solution`. */
export type PuzzleState = { fen: string; index: number; solution: readonly string[] };

/** The result of one user move. `reply` is the opponent's answer in SAN. */
export type PuzzleStep =
  | { result: "wrong"; state: PuzzleState }
  | { result: "correct"; reply: string; state: PuzzleState }
  | { result: "solved"; state: PuzzleState };

/** One ply of an engine line, with the position after it. */
export type Step = { fen: string; san: string };

/**
 * Starts a puzzle.
 *
 * @param epd - The item position. The user moves first.
 * @param solution - The stored line: user move, reply, user move, and so on.
 * @returns The state before the first user move.
 */
export function startPuzzle(epd: string, solution: readonly string[]): PuzzleState {
  return { fen: toFen(epd), index: 0, solution };
}

/**
 * Plays one user move and the opponent's reply.
 *
 * @param state - The current state.
 * @param uci - The user's move.
 * @returns `wrong` with the same state, `correct` with the reply played, or `solved`.
 */
export function playPuzzleMove(state: PuzzleState, uci: string): PuzzleStep {
  const { fen, index, solution } = state;
  const expected = solution[index];
  const isLast = index >= solution.length - 1;
  if (!expected || !isPuzzleMoveCorrect(fen, uci, expected, isLast)) {
    return { result: "wrong", state };
  }
  const chess = new Chess(fen);
  playUci(chess, uci);
  const replyUci = solution[index + 1];
  if (isLast || !replyUci) {
    return { result: "solved", state: { ...state, fen: chess.fen(), index: index + 1 } };
  }
  const reply = playUci(chess, replyUci);
  const next = { ...state, fen: chess.fen(), index: index + 2 };
  return { result: "correct", reply: reply?.san ?? "", state: next };
}

/**
 * Plays a line and records each position.
 *
 * @param fen - The start position.
 * @param pv - The line in UCI.
 * @returns One step per ply. It stops before the first illegal move.
 */
export function refutationSteps(fen: string, pv: readonly string[]): Step[] {
  const chess = new Chess(fen);
  const steps: Step[] = [];
  for (const uci of pv) {
    const move = playUci(chess, uci);
    if (!move) break;
    steps.push({ fen: chess.fen(), san: move.san });
  }
  return steps;
}

/**
 * Converts a line to SAN.
 *
 * @param fen - The start position.
 * @param ucis - The line in UCI.
 * @returns The SAN of each move, up to the first illegal move.
 */
export function toSan(fen: string, ucis: readonly string[]): string[] {
  return refutationSteps(fen, ucis).map((s) => s.san);
}

/**
 * Writes a line with move numbers, for example "1. Nf3 d5 2. c4" or "1... d5 2. c4".
 *
 * @param fen - The start position. Numbers start at its move number.
 * @param ucis - The line in UCI.
 * @returns The numbered line.
 */
export function numberedLine(fen: string, ucis: readonly string[]): string {
  const [, side, , , , number] = fen.split(" ");
  let moveNumber = Number(number) || 1;
  let white = side !== "b";
  const parts: string[] = [];
  toSan(fen, ucis).forEach((san, i) => {
    if (white) parts.push(`${moveNumber}. ${san}`);
    else parts.push(i === 0 ? `${moveNumber}... ${san}` : san);
    if (!white) moveNumber++;
    white = !white;
  });
  return parts.join(" ");
}
