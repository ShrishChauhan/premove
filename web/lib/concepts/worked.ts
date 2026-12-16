import { Chess, type Move, type PieceSymbol } from "chess.js";

import { playUci, toFen } from "@/lib/session/position";

/** One step of a worked example (design row D23): the board after it and what changed. */
export type WorkedStep = { fen: string; lastMove?: string; text: string };

const PIECES: Record<PieceSymbol, string> = {
  p: "pawn",
  n: "knight",
  b: "bishop",
  r: "rook",
  q: "queen",
  k: "king",
};

// Move steps before the idea step. The last one plays the rest of the line.
const MOVE_STEPS = 2;

// Says one move in words, from chess.js facts only: piece, squares, capture, promotion, check.
function say(move: Move): string {
  const parts = [`${PIECES[move.piece]} from ${move.from} to ${move.to}`];
  if (move.captured) parts.push(`taking the ${PIECES[move.captured]}`);
  if (move.promotion) parts.push(`becoming a ${PIECES[move.promotion]}`);
  const end = move.san.endsWith("#")
    ? ", checkmate."
    : move.san.endsWith("+")
      ? ", with check."
      : ".";
  const text = parts.join(", ") + end;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// Says the opponent's reply, naming its side.
function sayReply(move: Move): string {
  const side = move.color === "w" ? "White" : "Black";
  const text = say(move);
  return `${side} answers: ${text.charAt(0).toLowerCase()}${text.slice(1)}`;
}

/**
 * Builds the steps of a worked example from the stored line and the detector's idea line.
 *
 * Each move step plays one user move and its reply. The last move step plays the rest of the
 * line. Then the idea step says what the detector found. So a line gives 2 or 3 steps. Every
 * word comes from the line or the idea, never from a guess.
 *
 * @param epd - The item position. The user moves first.
 * @param solution - The stored line in UCI: user move, reply, user move, and so on.
 * @param idea - What the detector found, from the API.
 * @returns The steps, or none when the first move is illegal.
 */
export function workedSteps(epd: string, solution: readonly string[], idea: string): WorkedStep[] {
  const chess = new Chess(toFen(epd));
  const steps: WorkedStep[] = [];
  let lines: string[] = [];
  let lastMove: string | undefined;
  for (const [ply, uci] of solution.entries()) {
    const move = playUci(chess, uci);
    if (!move) break;
    lines.push(ply % 2 === 0 ? say(move) : sayReply(move));
    lastMove = uci;
    const pairEnds = ply % 2 === 1 && steps.length < MOVE_STEPS - 1;
    if (pairEnds) {
      steps.push({ fen: chess.fen(), lastMove, text: lines.join(" ") });
      lines = [];
    }
  }
  if (lines.length > 0) steps.push({ fen: chess.fen(), lastMove, text: lines.join(" ") });
  const last = steps.at(-1);
  if (!last) return [];
  return [...steps, { fen: last.fen, lastMove: last.lastMove, text: idea }];
}
