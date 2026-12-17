import type { Line } from "@premove/chess-core";
import { Chess } from "chess.js";

import type { Engine, SearchLimit } from "@/lib/engine/pool";
import { findThreat, nullMoveFen, type Threat } from "@/lib/session/null-move";
import { playUci } from "@/lib/session/position";

/** The node limit of every session search (plan decision 6). */
export const ITEM_LIMIT: SearchLimit = { nodes: 100_000 };

/** MultiPV of the item search. Which blunder needs the top 3 moves. */
export const ITEM_LINES = 3;

/** The depth of the two-futures searches (c9 PR D). */
export const DEEP_LIMIT: SearchLimit = { depth: 12 };

/** What one search was for. */
export type SearchKind = "item" | "threat" | "after" | "threat-after" | "deep";

/** The engine time of one search, for the lab page. */
export type Timing = { kind: SearchKind; ms: number };

/** The session searches of one engine. Each answer is kept for the whole session. */
export type ItemEngine = {
  /** MultiPV 3 lines in the item position, best first. */
  searchItem: (fen: string) => Promise<Line[]>;
  /** The threat in `fen`, from one null-move search. Undefined in check, with no search. */
  searchThreat: (fen: string) => Promise<Threat | undefined>;
  /** The best line after `uci` in `fen`. Empty when the move leaves no legal reply. */
  searchAfter: (fen: string, uci: string) => Promise<Line[]>;
  /** The threat after the first two plies of `best`, for the why check. */
  threatAfter: (fen: string, best: Line) => Promise<Threat | undefined>;
  /** `multiPv` lines in `fen` at depth 12, best first, for the two-futures step. */
  searchDeep: (fen: string, multiPv: number) => Promise<Line[]>;
  /** One entry per engine search, in run order. */
  timings: Timing[];
};

/**
 * Wraps an engine for one session.
 *
 * Every answer is memoized by position, so a repeat call cannot change an item mid-play. A
 * failed search leaves the memo, so the next call searches again. All searches run one at a
 * time on one queue: the worker engine has one listener, and parallel searches mix lines.
 *
 * The adapter never starts or ends the engine. The caller that starts it ends it: the session
 * page calls `engine.quit()` (the worker's `terminate`) when it unmounts.
 *
 * @param engine - Any engine, normally `startEngine(ENGINE_URL)`. Tests pass a fake.
 * @returns The session searches and their timings.
 */
export function itemEngine(engine: Engine): ItemEngine {
  const timings: Timing[] = [];
  let tail: Promise<unknown> = Promise.resolve();

  const analyze = (
    kind: SearchKind,
    fen: string,
    multiPv: number,
    limit = ITEM_LIMIT,
  ): Promise<Line[]> => {
    const run = tail.then(async () => {
      const search = await engine.analyze(fen, limit, multiPv);
      timings.push({ kind, ms: search.ms });
      return search.lines;
    });
    tail = run.catch(() => undefined);
    return run;
  };

  const memo = <T>(map: Map<string, Promise<T>>, key: string, search: () => Promise<T>) => {
    const known = map.get(key);
    if (known) return known;
    const answer = search();
    map.set(key, answer);
    answer.catch(() => map.delete(key));
    return answer;
  };

  const items = new Map<string, Promise<Line[]>>();
  const threats = new Map<string, Promise<Threat | undefined>>();
  const afters = new Map<string, Promise<Line[]>>();
  const threatsAfter = new Map<string, Promise<Threat | undefined>>();
  const deeps = new Map<string, Promise<Line[]>>();

  const searchItem = (fen: string) => memo(items, fen, () => analyze("item", fen, ITEM_LINES));

  // The null-move search and its threat, against the real eval of `best`.
  const nullSearch = async (kind: SearchKind, fen: string, best: Line | undefined) => {
    const nullFen = nullMoveFen(fen);
    if (!nullFen || !best) return undefined;
    return findThreat(fen, best, await analyze(kind, nullFen, 1));
  };

  const searchThreat = (fen: string) =>
    memo(threats, fen, async () => {
      // In check there is no threat question, so no search at all.
      if (!nullMoveFen(fen)) return undefined;
      const lines = await searchItem(fen);
      return nullSearch("threat", fen, lines[0]);
    });

  const searchAfter = (fen: string, uci: string) =>
    memo(afters, `${fen}|${uci}`, async () => {
      const chess = new Chess(fen);
      if (!playUci(chess, uci)) throw new Error(`illegal move ${uci}`);
      // No legal reply: the engine has no line, and the player judges mate or stalemate.
      if (chess.moves().length === 0) return [];
      return analyze("after", chess.fen(), 1);
    });

  const threatAfter = (fen: string, best: Line) => {
    const chess = new Chess(fen);
    const plies = (best.pv ?? [best.uci]).slice(0, 2);
    if (plies.length < 2 || !plies.every((uci) => playUci(chess, uci))) {
      return Promise.resolve(undefined);
    }
    // Rule 4: the best line's eval is the real eval two plies on, so one search is enough.
    const after = chess.fen();
    return memo(threatsAfter, after, () => nullSearch("threat-after", after, best));
  };

  const searchDeep = (fen: string, multiPv: number) =>
    memo(deeps, `${fen}|${multiPv}`, () => analyze("deep", fen, multiPv, DEEP_LIMIT));

  return { searchItem, searchThreat, searchAfter, threatAfter, searchDeep, timings };
}
