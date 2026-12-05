import { Chess } from "chess.js";

import { cells } from "@/app/session/board";

/** Props of {@link LeakBoard}. */
export type LeakBoardProps = {
  /** The position before the missed move. */
  fen: string;
  /** The user's colour, shown at the bottom. */
  color: "white" | "black";
  /** Names the leak in the board label, after the side to move. */
  caption?: string;
};

/**
 * A static board for the leak position: Slate squares and piece images, no moves.
 * It uses the session board's square model, so square names match.
 *
 * @param props - See {@link LeakBoardProps}.
 * @returns One image for screen readers, labelled with the side to move and the caption.
 */
export function LeakBoard(props: LeakBoardProps) {
  const { fen, color, caption } = props;
  const chess = new Chess(fen);
  const toMove = chess.turn() === "w" ? "White" : "Black";
  const label = `Position, ${toMove} to move${caption ? `. ${caption}` : ""}`;
  return (
    <div
      role="img"
      aria-label={label}
      className="grid aspect-square w-full grid-cols-8 overflow-hidden rounded-sm"
    >
      {cells(chess, color).map(({ square, text }) => {
        // a1 is dark: file index plus rank is odd on dark squares.
        const dark = (square.charCodeAt(0) - 97 + Number(square[1])) % 2 === 1;
        const side = text === text.toUpperCase() ? "w" : "b";
        return (
          <div
            key={square}
            data-square={square}
            data-shade={dark ? "dark" : "light"}
            className={dark ? "bg-board-dark" : "bg-board-light"}
          >
            {text && (
              // Plain img: tiny static SVGs, and next/image adds nothing here.
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={`/pieces/${side}${text.toUpperCase()}.svg`}
                alt=""
                className="size-full"
                draggable={false}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
