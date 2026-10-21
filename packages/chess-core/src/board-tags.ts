import { Chess } from "chess.js";
import type { Color, PieceSymbol, Square } from "chess.js";

import type { Criticality } from "./move-tags";
import type { Move } from "./types";

/**
 * Piece values in pawns. The king counts as priceless: it can never take a defended piece.
 */
export const PIECE_VALUES: Record<PieceSymbol, number> = {
  p: 1,
  n: 3,
  b: 3,
  r: 5,
  q: 9,
  k: Infinity,
};
/** An unblocked center with at most this many pawns on the d and e files is open. */
export const OPEN_CENTER_MAX_PAWNS = 2;
/** A check evasion is obvious only when the mover has at most this many legal moves. */
export const CHECK_EVASION_MAX_MOVES = 2;

/** The pawn structure in the center, from the pawns on the d and e files. */
export type Center = "open" | "closed" | "mixed";

/** The opponent's last move, for the recapture rule. */
export type PreviousMove = Pick<Move, "uci" | "san">;

const CENTER_FILES = ["d", "e"] as const;
const PIECES_THAT_HANG: PieceSymbol[] = ["n", "b", "r", "q"];

const other = (color: Color): Color => (color === "w" ? "b" : "w");
const target = (uci: string) => uci.slice(2, 4);

/**
 * Classifies the center from the pawns on the d and e files.
 *
 * @param fen - Any position.
 * @returns `closed` when a white and a black pawn block each other on the d or e file.
 *   `open` when no pawns block and at most `OPEN_CENTER_MAX_PAWNS` stand on those files.
 *   `mixed` otherwise.
 */
export function center(fen: string): Center {
  const chess = new Chess(fen);
  let pawns = 0;
  for (const file of CENTER_FILES) {
    for (let rank = 1; rank <= 8; rank++) {
      const piece = chess.get(`${file}${rank}` as Square);
      if (piece?.type !== "p") continue;
      pawns++;
      // A block: the black pawn stands one square in front of the white pawn.
      const ahead = rank < 8 ? chess.get(`${file}${rank + 1}` as Square) : undefined;
      if (piece.color === "w" && ahead?.type === "p" && ahead.color === "b") return "closed";
    }
  }
  return pawns <= OPEN_CENTER_MAX_PAWNS ? "open" : "mixed";
}

/**
 * Lists the pieces of one side that the other side can win.
 *
 * @param fen - Any position. The side to move does not matter.
 * @param color - The side whose pieces to check.
 * @returns Squares of knights, bishops, rooks and queens that are attacked, and either undefended
 *   or attacked by a cheaper piece. Sorted. Pins are ignored: a pinned piece still attacks and defends.
 */
export function hangingPieces(fen: string, color: Color): Square[] {
  const chess = new Chess(fen);
  const squares: Square[] = [];
  for (const piece of chess.board().flat()) {
    if (!piece || piece.color !== color || !PIECES_THAT_HANG.includes(piece.type)) continue;
    const attackers = chess.attackers(piece.square, other(color));
    if (attackers.length === 0) continue;
    const defended = chess.attackers(piece.square, color).length > 0;
    const cheapest = Math.min(...attackers.map((s) => PIECE_VALUES[chess.get(s)!.type]));
    if (!defended || cheapest < PIECE_VALUES[piece.type]) squares.push(piece.square);
  }
  return squares.sort();
}

/**
 * Checks whether a move left one of the mover's pieces hanging.
 *
 * @param fenAfter - The position after the move. The mover is the side not to move.
 * @returns True when the mover has a hanging piece. It may have hung before the move.
 */
export function hangsPiece(fenAfter: string): boolean {
  const mover = other(new Chess(fenAfter).turn());
  return hangingPieces(fenAfter, mover).length > 0;
}

/**
 * Checks whether the mover skipped a free piece that the engine would take.
 *
 * @param fenBefore - The position before the move.
 * @param playedUci - The move played.
 * @param bestUci - The engine's best move.
 * @returns True when the best move takes a hanging piece and the played move lands elsewhere.
 */
export function missedCapture(fenBefore: string, playedUci: string, bestUci: string): boolean {
  const opponent = other(new Chess(fenBefore).turn());
  const square = target(bestUci) as Square;
  return hangingPieces(fenBefore, opponent).includes(square) && target(playedUci) !== square;
}

/**
 * Splits critical positions into obvious and true critical ones.
 *
 * @param position - The criticality of the position before the move.
 * @param fenBefore - The position before the move.
 * @param bestUci - The engine's best move.
 * @param previous - The opponent's last move. Without it, the recapture rule is skipped.
 * @returns `obvious` for a critical position whose best move is easy to see: a check evasion with
 *   at most `CHECK_EVASION_MAX_MOVES` legal moves, a recapture, or the only legal capture.
 *   Any other value comes back unchanged.
 */
export function splitObvious(
  position: Criticality | undefined,
  fenBefore: string,
  bestUci: string,
  previous?: PreviousMove,
): Criticality | undefined {
  if (position !== "critical") return position;
  const chess = new Chess(fenBefore);
  const moves = chess.moves({ verbose: true });
  if (chess.inCheck() && moves.length <= CHECK_EVASION_MAX_MOVES) return "obvious";
  // The square the opponent just captured on now holds their piece, so landing there takes it back.
  if (previous?.san.includes("x") && target(previous.uci) === target(bestUci)) return "obvious";
  const captures = moves.filter((m) => m.captured);
  if (captures.length === 1 && captures[0]?.lan === bestUci) return "obvious";
  return "critical";
}
