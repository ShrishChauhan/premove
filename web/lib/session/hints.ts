import { Chess, type PieceSymbol, type Square } from "chess.js";

import { numberedLine, toSan } from "@/lib/session/line";
import type { Threat } from "@/lib/session/null-move";
import { playUci } from "@/lib/session/position";

const PIECE_NAMES: Record<PieceSymbol, string> = {
  p: "pawn",
  n: "knight",
  b: "bishop",
  r: "rook",
  q: "queen",
  k: "king",
};

/**
 * Tells whether a move captures, checks or promotes. Same rule as `is_forcing` in the API.
 *
 * @param fen - The position before the move.
 * @param uci - A legal move.
 * @returns True for a forcing move.
 */
export function isForcing(fen: string, uci: string): boolean {
  const move = playUci(new Chess(fen), uci);
  if (!move) return false;
  return move.isCapture() || move.isEnPassant() || move.isPromotion() || /[+#]/.test(move.san);
}

/**
 * Builds hint 1, a question that points at the idea.
 *
 * @param fen - The item position.
 * @param bestUci - The engine's best move.
 * @param threat - The opponent's threat from `findThreat`. Undefined in check, since passing is illegal.
 * @returns The threat question, the checks and captures question, or the least active piece question.
 */
export function hint1(fen: string, bestUci: string, threat: Threat | undefined): string {
  if (threat) return "What does your opponent threaten?";
  if (isForcing(fen, bestUci)) return "Which checks and captures do you have?";
  return "Which of your pieces does the least?";
}

/**
 * Builds hint 2, the text beside the marked squares. It names each marked square, so a screen
 * reader gets the same facts as the board.
 *
 * @param fen - The item position.
 * @param bestUci - The engine's best move.
 * @param threat - The opponent's threat in this position, when hint 1 found one.
 * @returns For example "Your knight on f3 is marked. What can it do?".
 */
export function hint2(fen: string, bestUci: string, threat?: Threat): string {
  const from = bestUci.slice(0, 2) as Square;
  const piece = new Chess(fen).get(from);
  const marked = `Your ${piece ? PIECE_NAMES[piece.type] : "piece"} on ${from} is marked.`;
  const to = threat?.uci.slice(2, 4);
  const threatText = !threat
    ? ""
    : to === from
      ? ` They threaten ${threat.san}.`
      : ` So is ${to}, where they threaten ${threat.san}.`;
  return `${marked}${threatText} What can it do?`;
}

/**
 * Picks the squares the board marks for a hint step.
 *
 * @param bestUci - The engine's best move.
 * @param step - The hint step reached, 0 to 3.
 * @param threat - The opponent's threat in this position, when hint 1 found one.
 * @returns Step 2: the piece to move, then the threat square. Step 3: the move. Else none.
 */
export function hintSquares(bestUci: string, step: number, threat?: Threat): string[] {
  const from = bestUci.slice(0, 2);
  if (step >= 3) return [from, bestUci.slice(2, 4)];
  if (step < 2) return [];
  const to = threat?.uci.slice(2, 4);
  return to && to !== from ? [from, to] : [from];
}

/**
 * Builds hint 3, the engine line in SAN.
 *
 * @param fen - The item position.
 * @param pv - The engine's best line in UCI.
 * @returns For example "The engine plays 1. Nf3 d5 2. c4.".
 */
export function hint3(fen: string, pv: readonly string[]): string {
  return `The engine plays ${numberedLine(fen, pv)}.`;
}

/**
 * Builds hint 3 of the G12 human source: the human-optimal move, with no engine line.
 *
 * @param fen - The item position.
 * @param uci - The move Maia-2 proposed and Stockfish confirmed within 50 cp.
 * @returns For example "Players near your rating find Nf3. It stays within half a pawn of the
 *   best move.".
 */
export function humanHint3(fen: string, uci: string): string {
  const [san] = toSan(fen, [uci]);
  return `Players near your rating find ${san ?? uci}. It stays within half a pawn of the best move.`;
}
