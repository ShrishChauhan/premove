import type { Line } from "@premove/chess-core";
import { Chess } from "chess.js";

import { moverView, playUci } from "@/lib/session/position";

/** A null-move gain for the opponent of at least this many centipawns is a threat. */
export const THREAT_CP = 200;

/** What the opponent would play if the mover passed. */
export type Threat = {
  uci: string;
  san: string;
  /** True when the threat is mate. */
  mate: boolean;
};

/**
 * Builds the position where the mover passes, for the threat search.
 *
 * @param fen - Any position.
 * @returns The FEN with the side to move swapped and no en passant square. Undefined when the
 *   side to move is in check: passing there is illegal and the threat question makes no sense.
 */
export function nullMoveFen(fen: string): string | undefined {
  if (new Chess(fen).inCheck()) return undefined;
  const fields = fen.split(" ");
  fields[1] = fields[1] === "w" ? "b" : "w";
  fields[3] = "-";
  return fields.join(" ");
}

/**
 * Finds what the opponent threatens, from a search of the null-move position.
 *
 * Mates are handled before centipawns and never subtracted as numbers.
 *
 * @param fen - The real position. Its side to move is the mover.
 * @param positionLine - The engine's best line in the real position.
 * @param nullLines - The engine's lines in `nullMoveFen(fen)`, best first.
 * @returns The threat, or undefined. No threat when the mover has mate. A null-move mate for the
 *   opponent is a threat, even when the mover is already mated. Else the opponent must gain
 *   `THREAT_CP` or more over the real eval.
 */
export function findThreat(fen: string, positionLine: Line, nullLines: Line[]): Threat | undefined {
  const nullBest = nullLines[0];
  const nullFen = nullMoveFen(fen);
  if (!nullBest || !nullFen) return undefined;
  const real = moverView(positionLine.eval, fen);
  // The null position keeps the mover's color, so the mover's view uses the real FEN.
  const passed = moverView(nullBest.eval, fen);
  if (real.kind === "mate" && real.mate > 0) return undefined;
  let mate = false;
  if (passed.kind === "mate") {
    if (passed.mate >= 0) return undefined;
    mate = true;
  } else if (real.kind === "mate" || real.cp - passed.cp < THREAT_CP) {
    return undefined;
  }
  const move = playUci(new Chess(nullFen), nullBest.uci);
  return move ? { uci: nullBest.uci, san: move.san, mate } : undefined;
}
