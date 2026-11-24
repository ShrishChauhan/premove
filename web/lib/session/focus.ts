import type { components } from "@premove/api-client";

type Kind = components["schemas"]["StoredKind"];

/** How one item of the session ended. */
export type ItemResult = {
  kind: Kind;
  role: components["schemas"]["Role"];
  correct: boolean;
  skipped: boolean;
  /** True for a which-blunder item that no longer works. It is not a miss. */
  dropped: boolean;
};

/** One action for the next real game per item kind. Cowork reviews the wording. */
export const FOCUS: Record<Kind, string> = {
  better_move: "Before each move, compare two candidate moves, not just the first one.",
  which_blunder: "Before each move, ask what your opponent can do in reply.",
  anything_here: "When the position feels quiet, look for a forcing move anyway.",
  conversion: "When ahead, trade pieces and stop your opponent's counterplay first.",
  puzzle: "Before each move, list every check and capture for both sides.",
};

/**
 * Picks the next-game focus sentence at the end of a session.
 *
 * @param results - One result per item.
 * @returns The sentence for the kind with the most misses. A miss is an item not correct and not
 *   dropped. Ties and no misses use the warm-up item's kind.
 */
export function nextGameFocus(results: ItemResult[]): string {
  const misses = new Map<Kind, number>();
  for (const r of results) {
    if (!r.correct && !r.dropped) misses.set(r.kind, (misses.get(r.kind) ?? 0) + 1);
  }
  const most = Math.max(0, ...misses.values());
  const top = [...misses].filter(([, count]) => count === most).map(([kind]) => kind);
  const warmUp = results.find((r) => r.role === "warm_up")?.kind ?? results[0]?.kind ?? "puzzle";
  return FOCUS[most > 0 && top.length === 1 && top[0] ? top[0] : warmUp];
}
