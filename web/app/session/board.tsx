"use client";

import { Chess, type PieceSymbol, type Square } from "chess.js";
import { useMemo, useState } from "react";

const PIECE_NAMES: Record<PieceSymbol, string> = {
  p: "pawn",
  n: "knight",
  b: "bishop",
  r: "rook",
  q: "queen",
  k: "king",
};

const PROMOTIONS = [
  { letter: "q", name: "Queen" },
  { letter: "r", name: "Rook" },
  { letter: "b", name: "Bishop" },
  { letter: "n", name: "Knight" },
] as const;

const FILES = ["a", "b", "c", "d", "e", "f", "g", "h"];

/** Props of {@link Board}. */
export type BoardProps = {
  /** The position to show. */
  fen: string;
  /** The side shown at the bottom. */
  orientation: "white" | "black";
  /** True makes the board read-only. */
  disabled?: boolean;
  /** The move to mark, in UCI. */
  lastMove?: string;
  /** Called with a legal move in UCI, with the promotion letter when there is one. No handler makes the board read-only. */
  onMove?: (uci: string) => void;
};

/** One square in display order: its name, its accessible label and its FEN letter. */
export type Cell = { square: Square; label: string; text: string };

/**
 * Builds the 64 squares in display order.
 *
 * @param chess - The position.
 * @param orientation - The side at the bottom.
 * @returns Rows from top to bottom, files from left to right.
 */
export function cells(chess: Chess, orientation: "white" | "black"): Cell[] {
  const ranks = orientation === "white" ? [8, 7, 6, 5, 4, 3, 2, 1] : [1, 2, 3, 4, 5, 6, 7, 8];
  const files = orientation === "white" ? FILES : [...FILES].reverse();
  return ranks.flatMap((rank) =>
    files.map((file) => {
      const square = `${file}${rank}` as Square;
      const piece = chess.get(square);
      if (!piece) return { square, label: square, text: "" };
      const color = piece.color === "w" ? "white" : "black";
      const text = piece.color === "w" ? piece.type.toUpperCase() : piece.type;
      return { square, label: `${square} ${color} ${PIECE_NAMES[piece.type]}`, text };
    }),
  );
}

/**
 * A plain board of 64 buttons. Tap a piece of the side to move, then a target square.
 * A pawn move to the last rank opens a promotion picker. Unstyled: C6b adds the look.
 *
 * @param props - See {@link BoardProps}.
 * @returns The board.
 */
export function Board(props: BoardProps) {
  const { fen, orientation, disabled, lastMove, onMove } = props;
  const chess = useMemo(() => new Chess(fen), [fen]);
  // The selection belongs to one position. A new fen clears it without an effect.
  const [picked, setPicked] = useState<{ fen: string; from: Square } | null>(null);
  const [promotion, setPromotion] = useState<{ fen: string; uci: string } | null>(null);
  const readOnly = disabled || !onMove;
  const from = !readOnly && picked?.fen === fen ? picked.from : null;
  const pending = !readOnly && promotion?.fen === fen ? promotion.uci : null;
  const marked = lastMove ? [lastMove.slice(0, 2), lastMove.slice(2, 4)] : [];

  function tap(square: Square) {
    if (readOnly || pending) return;
    const piece = chess.get(square);
    if (piece && piece.color === chess.turn()) {
      setPicked({ fen, from: square });
      return;
    }
    setPicked(null);
    if (!from) return;
    const moves = chess.moves({ square: from, verbose: true }).filter((m) => m.to === square);
    if (moves.length === 0) return;
    if (moves.some((m) => m.promotion)) setPromotion({ fen, uci: from + square });
    else onMove?.(from + square);
  }

  function promote(letter: string | null) {
    setPromotion(null);
    if (pending && letter) onMove?.(pending + letter);
  }

  return (
    <div>
      <div className="grid grid-cols-8">
        {cells(chess, orientation).map((cell) => (
          <button
            key={cell.square}
            type="button"
            className="aspect-square"
            aria-label={cell.label}
            aria-pressed={cell.square === from}
            data-last-move={marked.includes(cell.square) ? "true" : undefined}
            disabled={readOnly}
            onClick={() => tap(cell.square)}
          >
            {cell.text}
          </button>
        ))}
      </div>
      {pending && (
        <div role="group" aria-label="Promote to">
          {PROMOTIONS.map((p) => (
            <button key={p.letter} type="button" onClick={() => promote(p.letter)}>
              {p.name}
            </button>
          ))}
          <button type="button" onClick={() => promote(null)}>
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}
