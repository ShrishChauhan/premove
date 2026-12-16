"use client";

import { Chess, type PieceSymbol, type Square } from "chess.js";
import { useMemo, useState } from "react";

import type { Ghost } from "@/lib/session/ghost";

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
  /** Squares a hint marks. Their labels end in ", marked". */
  hinted?: readonly string[];
  /** A faint piece for the game move (design row D11). Its label joins the square's label. */
  ghost?: Ghost;
  /** Called with a legal move in UCI, with the promotion letter when there is one. No handler makes the board read-only. */
  onMove?: (uci: string) => void;
};

/** One square in display order: its name, its accessible label and its FEN letter. */
export type Cell = { square: Square; label: string; text: string };

/**
 * Tells the square colour. a1 is dark: file index plus rank is odd on dark squares.
 *
 * @param square - The square name.
 * @returns True for a dark square.
 */
export function isDark(square: Square): boolean {
  return (square.charCodeAt(0) - 97 + Number(square[1])) % 2 === 1;
}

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
 * Finds the legal targets of the picked piece. En passant counts as a capture (flag `e`).
 *
 * @param chess - The position.
 * @param from - The picked square, or null.
 * @returns Each target square with its mark.
 */
function targetsOf(chess: Chess, from: Square | null): Map<string, "move" | "capture"> {
  const marks = new Map<string, "move" | "capture">();
  if (!from) return marks;
  for (const move of chess.moves({ square: from, verbose: true })) {
    const capture = move.flags.includes("c") || move.flags.includes("e");
    marks.set(move.to, capture ? "capture" : "move");
  }
  return marks;
}

/**
 * Finds the king of the side to move when it is in check. Display only.
 *
 * @param chess - The position.
 * @returns The king square, or null.
 */
function checkedKing(chess: Chess): Square | null {
  if (!chess.inCheck()) return null;
  const turn = chess.turn();
  const king = chess
    .board()
    .flat()
    .find((p) => p?.type === "k" && p.color === turn);
  return king?.square ?? null;
}

/**
 * The session board: 64 buttons on Slate squares with the approved pieces. Tap a piece of the
 * side to move, then a target square. A pawn move to the last rank opens a promotion picker.
 *
 * It shows the v1 round 2 states the app can show: the hatched last move, the selected frame,
 * legal dots and capture rings for the picked piece, the check tint, and hint marks. Marks are data
 * attributes, styled in globals.css under "Session board".
 *
 * @param props - See {@link BoardProps}.
 * @returns The board.
 */
export function Board(props: BoardProps) {
  const { fen, orientation, disabled, lastMove, hinted = [], ghost, onMove } = props;
  const chess = useMemo(() => new Chess(fen), [fen]);
  // The selection belongs to one position. A new fen clears it without an effect.
  const [picked, setPicked] = useState<{ fen: string; from: Square } | null>(null);
  const [promotion, setPromotion] = useState<{ fen: string; uci: string } | null>(null);
  const readOnly = disabled || !onMove;
  const from = !readOnly && picked?.fen === fen ? picked.from : null;
  const pending = !readOnly && promotion?.fen === fen ? promotion.uci : null;
  const marked = lastMove ? [lastMove.slice(0, 2), lastMove.slice(2, 4)] : [];
  const targets = useMemo(() => targetsOf(chess, from), [chess, from]);
  const check = useMemo(() => checkedKing(chess), [chess]);
  const all = cells(chess, orientation);
  const leftFile = all[0]?.square[0];
  const bottomRank = all[63]?.square[1];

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
    <div className="flex flex-col gap-3">
      <div className="board grid aspect-square w-full grid-cols-8 rounded-sm">
        {all.map((cell) => {
          const dark = isDark(cell.square);
          const side = cell.text === cell.text.toUpperCase() ? "w" : "b";
          const ghostHere = ghost?.square === cell.square ? ghost : undefined;
          const label = hinted.includes(cell.square) ? `${cell.label}, marked` : cell.label;
          return (
            <button
              key={cell.square}
              type="button"
              className={`board-square ${dark ? "bg-board-dark" : "bg-board-light"}`}
              aria-label={ghostHere ? `${label}, ${ghostHere.label}` : label}
              aria-pressed={cell.square === from}
              data-shade={dark ? "dark" : "light"}
              data-piece={cell.text || undefined}
              data-last-move={marked.includes(cell.square) ? "true" : undefined}
              data-hint={hinted.includes(cell.square) ? "true" : undefined}
              data-target={targets.get(cell.square)}
              data-check={cell.square === check ? "true" : undefined}
              data-ghost={ghostHere ? "true" : undefined}
              disabled={readOnly}
              onClick={() => tap(cell.square)}
            >
              {cell.text && (
                // Plain img: tiny static SVGs, and next/image adds nothing here.
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={`/pieces/${side}${cell.text.toUpperCase()}.svg`}
                  alt=""
                  className="board-piece"
                  draggable={false}
                />
              )}
              {ghostHere && (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={`/pieces/${ghostHere.side}${ghostHere.letter}.svg`}
                  alt=""
                  className="board-piece board-ghost"
                  draggable={false}
                />
              )}
              {cell.square[0] === leftFile && (
                <span aria-hidden="true" className="board-rank">
                  {cell.square[1]}
                </span>
              )}
              {cell.square[1] === bottomRank && (
                <span aria-hidden="true" className="board-file">
                  {cell.square[0]}
                </span>
              )}
            </button>
          );
        })}
      </div>
      {pending && (
        <div role="group" aria-label="Promote to" className="flex flex-wrap gap-2">
          {PROMOTIONS.map((p) => (
            <button key={p.letter} type="button" className="pill" onClick={() => promote(p.letter)}>
              {p.name}
            </button>
          ))}
          <button type="button" className="pill" onClick={() => promote(null)}>
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}
