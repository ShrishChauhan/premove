import { Chess, type PieceSymbol, type Square } from "chess.js";

import { numberedLine } from "@/lib/session/line";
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
 * Builds hint 2, a question about the piece to move.
 *
 * @param fen - The item position.
 * @param bestUci - The engine's best move.
 * @returns For example "What can your knight on f3 do?".
 */
export function hint2(fen: string, bestUci: string): string {
  const from = bestUci.slice(0, 2) as Square;
  const piece = new Chess(fen).get(from);
  return `What can your ${piece ? PIECE_NAMES[piece.type] : "piece"} on ${from} do?`;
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
