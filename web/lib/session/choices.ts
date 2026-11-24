import type { components } from "@premove/api-client";
import type { Line } from "@premove/chess-core";

import { toSan } from "@/lib/session/line";
import { seededOrder } from "@/lib/session/position";

/** One answer of a which-blunder item. */
export type Choice = { uci: string; san: string };

/** Choices for a which-blunder item, or a drop when the item no longer works. */
export type BlunderChoices = { drop: true } | { drop: false; choices: Choice[] };

/**
 * Builds the choices of a which-blunder item.
 *
 * @param fen - The item position.
 * @param playedUci - The move the user played in the game.
 * @param lines - The browser MultiPV 3 search, best first. It is deeper than the analysis pass.
 * @param seed - Any string, for example the item id.
 * @param role - The item role. A close item never drops: it was valid when it first showed.
 * @returns A drop when the played move is one of the top 2 lines, or fewer than 2 choices are
 *   left. Else the played move plus up to 2 other top moves, with no duplicates, in seeded order.
 */
export function blunderChoices(
  fen: string,
  playedUci: string,
  lines: Line[],
  seed: string,
  role: components["schemas"]["Role"],
): BlunderChoices {
  const close = role === "close";
  const topTwo = lines.slice(0, 2).map((l) => l.uci);
  if (!close && topTwo.includes(playedUci)) return { drop: true };
  const others = [...new Set(lines.map((l) => l.uci))].filter((u) => u !== playedUci);
  const ucis = [playedUci, ...others.slice(0, 2)];
  if (!close && ucis.length < 2) return { drop: true };
  const choices = ucis.map((uci) => ({ uci, san: toSan(fen, [uci])[0] ?? uci }));
  return { drop: false, choices: seededOrder(choices, seed) };
}
