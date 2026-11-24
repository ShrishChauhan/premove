import type { Color, Eval } from "@premove/chess-core";
import type { Chess, Move } from "chess.js";

/**
 * Turns a stored EPD into a full FEN.
 *
 * @param epd - Board, side to move, castling and en passant, as `TodayItem.epd` holds them.
 * @returns The FEN with halfmove clock 0 and move number 1, which chess.js needs.
 */
export function toFen(epd: string): string {
  return `${epd} 0 1`;
}

/**
 * Reads the side to move.
 *
 * @param fen - Any position.
 * @returns The side to move.
 */
export function sideToMove(fen: string): Color {
  return fen.split(" ")[1] === "b" ? "black" : "white";
}

/**
 * Turns a White-view eval into the mover's view.
 *
 * @param value - An eval from White's view.
 * @param fen - The position. Its side to move is the mover.
 * @returns The same eval kind, with the sign flipped when Black moves.
 */
export function moverView(value: Eval, fen: string): Eval {
  if (sideToMove(fen) === "white") return value;
  return value.kind === "cp" ? { kind: "cp", cp: -value.cp } : { kind: "mate", mate: -value.mate };
}

/**
 * Plays a UCI move on a board.
 *
 * @param chess - The board. It changes when the move is legal.
 * @param uci - From and to squares, plus the promotion letter.
 * @returns The played move, or undefined when the move is illegal.
 */
export function playUci(chess: Chess, uci: string): Move | undefined {
  try {
    return chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  } catch {
    return undefined;
  }
}

/**
 * Shuffles items in an order fixed by a seed, so the same item always shows the same order.
 *
 * @param items - The items to order.
 * @param seed - Any string, for example the item id.
 * @returns A new array with the same items.
 */
export function seededOrder<T>(items: readonly T[], seed: string): T[] {
  // FNV-1a hash of the seed, then a linear congruential generator for Fisher-Yates.
  let state = 2166136261;
  for (let i = 0; i < seed.length; i++) state = Math.imul(state ^ seed.charCodeAt(i), 16777619);
  const next = () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 2 ** 32;
  };
  const order = [...items];
  for (let i = order.length - 1; i > 0; i--) {
    const j = Math.floor(next() * (i + 1));
    const item = order[i] as T;
    order[i] = order[j] as T;
    order[j] = item;
  }
  return order;
}
