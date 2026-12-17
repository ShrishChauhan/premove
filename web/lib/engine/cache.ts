import engine from "@/lib/engine/engine.json";
import type { Engine, Line, SearchLimit } from "@/lib/engine/pool";

/** The record shape. A new shape or a UCI parser change needs a new number. */
const CACHE_VERSION = 1;

/** The engine build. A new WASM file makes new keys, so old results stop matching. */
export const ENGINE_ID = `${engine.file}@${engine.wasm_sha256.slice(0, 12)}`;

/** Results kept per key, the deepest ones. Reports use 2 limits. */
const MAX_RESULTS = 4;

/** The cached searches of one position at one MultiPV and one limit kind. */
export type CacheRecord = {
  key: string;
  /** The last write or hit, in ms since 1970. Eviction drops the oldest first. */
  usedAt: number;
  /** One result per limit value, sorted by limit. */
  results: { limit: number; lines: Line[] }[];
};

/** Where records live: IndexedDB in the browser, a map in tests. Both may reject. */
export type CacheStore = {
  get: (key: string) => Promise<CacheRecord | undefined>;
  put: (record: CacheRecord) => Promise<void>;
};

const kindOf = (limit: SearchLimit) => ("nodes" in limit ? "nodes" : "depth");
const valueOf = (limit: SearchLimit) => ("nodes" in limit ? limit.nodes : limit.depth);

/**
 * Gives the cache key of a search. The limit value is not in it: one record holds every value.
 *
 * The FEN drops the fullmove number, which the search ignores. It keeps the halfmove clock,
 * since Stockfish scales its eval by the 50-move counter.
 *
 * @param fen - The searched position.
 * @param multiPv - The number of lines.
 * @param limit - The search limit. Only its kind, nodes or depth, enters the key.
 * @returns The key.
 */
export function cacheKey(fen: string, multiPv: number, limit: SearchLimit): string {
  const position = fen.trim().split(/\s+/).slice(0, 5).join(" ");
  return `v${CACHE_VERSION}|${ENGINE_ID}|${position}|pv${multiPv}|${kindOf(limit)}`;
}

/**
 * Finds the cached lines that answer a request.
 *
 * @param record - The record under the request's key, if any.
 * @param limit - The requested limit.
 * @returns The lines at exactly this limit, else at the smallest deeper limit, else undefined.
 */
export function pickLines(record: CacheRecord | undefined, limit: SearchLimit): Line[] | undefined {
  const wanted = valueOf(limit);
  return record?.results.find((result) => result.limit >= wanted)?.lines;
}

/**
 * Adds one search result to a record. An equal limit is replaced.
 *
 * @param record - The record so far, if any.
 * @param key - The key, from `cacheKey`.
 * @param limit - The limit of the search.
 * @param lines - The lines it found.
 * @param now - The time, in ms since 1970.
 * @returns A new record with at most 4 results, the deepest ones.
 */
export function addResult(
  record: CacheRecord | undefined,
  key: string,
  limit: SearchLimit,
  lines: Line[],
  now: number,
): CacheRecord {
  const value = valueOf(limit);
  const results = (record?.results ?? [])
    .filter((result) => result.limit !== value)
    .concat({ limit: value, lines })
    .sort((a, b) => a.limit - b.limit)
    .slice(-MAX_RESULTS);
  return { key, usedAt: now, results };
}

/**
 * Wraps an engine with the cache. A store failure never fails a search.
 *
 * A search with `searchMoves` skips the cache: it answers a narrower question.
 *
 * @param engine - The real engine, normally from `startEngine(ENGINE_URL)`.
 * @param store - The cache store, from `openEngineCache`.
 * @returns An engine. A hit returns `ms: 0`.
 */
export function cachedEngine(engine: Engine, store: CacheStore): Engine {
  return {
    analyze: async (fen, limit, multiPv, searchMoves) => {
      if (searchMoves) return engine.analyze(fen, limit, multiPv, searchMoves);
      const key = cacheKey(fen, multiPv, limit);
      const record = await store.get(key).catch(() => undefined);
      const hit = pickLines(record, limit);
      if (hit && record) {
        void store.put({ ...record, usedAt: Date.now() }).catch(() => {});
        return { lines: hit, ms: 0 };
      }
      const search = await engine.analyze(fen, limit, multiPv);
      await store.put(addResult(record, key, limit, search.lines, Date.now())).catch(() => {});
      return search;
    },
    quit: () => engine.quit(),
  };
}
