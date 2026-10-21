import type { Color, Eval } from "./types";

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
export function winChance(value: Eval, sideToMove: Color): number {
  if (value.kind === "mate") {
    if (value.mate === 0) return sideToMove === "white" ? 0 : 100;
    return value.mate > 0 ? 100 : 0;
  }
  const cp = Math.max(-MAX_CP, Math.min(MAX_CP, value.cp));
  return 50 + 50 * (2 / (1 + Math.exp(-CURVE * cp)) - 1);
}

/**
 * Measures how much win chance the mover lost with a move.
 *
 * @param fenBefore - The position before the move. Its side to move is the mover.
 * @param evalBefore - The best eval before the move, from White's view.
 * @param evalAfter - The eval after the played move, from White's view.
 * @returns The drop in points, from 0 to 100. Negative when the evals say the move gained.
 */
export function moverDrop(fenBefore: string, evalBefore: Eval, evalAfter: Eval): number {
  const mover: Color = fenBefore.split(" ")[1] === "b" ? "black" : "white";
  const other: Color = mover === "white" ? "black" : "white";
  const before = winChance(evalBefore, mover);
  const after = winChance(evalAfter, other);
  return mover === "white" ? before - after : after - before;
}
