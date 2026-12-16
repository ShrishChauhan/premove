import { Chess, type PieceSymbol, type Square } from "chess.js";

/** The faint piece the board draws for the game move (design row D11). */
export type Ghost = {
  /** The game move's target square. */
  square: string;
  side: "w" | "b";
  /** The piece letter, upper case, as the piece file names use it. */
  letter: string;
  /** Added to the square's label for screen readers. */
  label: string;
};

const NAMES: Record<PieceSymbol, string> = {
  p: "pawn",
  n: "knight",
  b: "bishop",
  r: "rook",
  q: "queen",
  k: "king",
};

/**
 * Builds the date line under the ghost, such as "Dec 2, you. Today, you.".
 *
 * @param playedAt - The game's time, ISO.
 * @param now - The current time.
 * @param timeZone - The zone that decides the day. The browser's zone when left out.
 * @returns The line. A game from another year adds the year. A game from today reads "Earlier today".
 */
export function ghostLine(playedAt: string, now: Date, timeZone?: string): string {
  const played = new Date(playedAt);
  const day = new Intl.DateTimeFormat("en-CA", { timeZone, dateStyle: "short" });
  if (day.format(played) === day.format(now)) return "Earlier today, you. Now, you.";
  const year = new Intl.DateTimeFormat("en-US", { timeZone, year: "numeric" });
  const sameYear = year.format(played) === year.format(now);
  const label = new Intl.DateTimeFormat("en-US", {
    timeZone,
    month: "short",
    day: "numeric",
    year: sameYear ? undefined : "numeric",
  }).format(played);
  return `${label}, you. Today, you.`;
}

/**
 * Finds the piece the game move moved, to draw it faint on its target square.
 *
 * @param fen - The item's start position.
 * @param uci - The game move.
 * @returns The ghost, or undefined when the start square is empty.
 */
export function ghostPiece(fen: string, uci: string): Ghost | undefined {
  const piece = new Chess(fen).get(uci.slice(0, 2) as Square);
  if (!piece) return undefined;
  const color = piece.color === "w" ? "white" : "black";
  return {
    square: uci.slice(2, 4),
    side: piece.color,
    letter: piece.type.toUpperCase(),
    label: `ghost ${color} ${NAMES[piece.type]}, your game move`,
  };
}
