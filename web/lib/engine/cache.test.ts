import { describe, expect, it } from "vitest";

import {
  addResult,
  type CacheRecord,
  type CacheStore,
  cacheKey,
  cachedEngine,
  ENGINE_ID,
  pickLines,
} from "@/lib/engine/cache";
import type { Engine, Line } from "@/lib/engine/pool";

const FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3";
const line = (uci: string, cp = 0): Line => ({ uci, eval: { kind: "cp", cp } });

// The in-memory store behind the IndexedDB interface. jsdom has no IndexedDB.
function memoryStore(): CacheStore & { records: Map<string, CacheRecord> } {
  const records = new Map<string, CacheRecord>();
  return {
    records,
    get: async (key) => records.get(key),
    put: async (record) => {
      records.set(record.key, record);
    },
  };
}

describe("cacheKey", () => {
  it("drops the fullmove number and keeps the halfmove clock", () => {
    const later = FEN.replace(/ 3$/, " 40");
    expect(cacheKey(later, 2, { nodes: 1 })).toBe(cacheKey(FEN, 2, { nodes: 1 }));
    const clock = FEN.replace(/ 2 3$/, " 9 3");
    expect(cacheKey(clock, 2, { nodes: 1 })).not.toBe(cacheKey(FEN, 2, { nodes: 1 }));
  });

  it("names the engine, MultiPV and limit kind, but not the limit value", () => {
    const key = cacheKey(FEN, 2, { nodes: 10_000 });
    expect(key).toContain(ENGINE_ID);
    expect(key).toBe(cacheKey(FEN, 2, { nodes: 50_000 }));
    expect(key).not.toBe(cacheKey(FEN, 1, { nodes: 10_000 }));
    expect(key).not.toBe(cacheKey(FEN, 2, { depth: 10 }));
  });
});

describe("pickLines", () => {
  const record = addResult(
    addResult(undefined, "k", { nodes: 10_000 }, [line("e2e4")], 1),
    "k",
    { nodes: 50_000 },
    [line("d2d4")],
    2,
  );

  it("takes the exact limit first", () => {
    expect(pickLines(record, { nodes: 10_000 })).toEqual([line("e2e4")]);
    expect(pickLines(record, { nodes: 50_000 })).toEqual([line("d2d4")]);
  });

  it("lets the smallest deeper result answer a shallower request", () => {
    expect(pickLines(record, { nodes: 5_000 })).toEqual([line("e2e4")]);
    expect(pickLines(record, { nodes: 20_000 })).toEqual([line("d2d4")]);
  });

  it("never answers with a shallower result", () => {
    expect(pickLines(record, { nodes: 60_000 })).toBeUndefined();
    expect(pickLines(undefined, { nodes: 1 })).toBeUndefined();
  });
});

describe("addResult", () => {
  it("replaces an equal limit and keeps at most 4 limits, the deepest ones", () => {
    let record: CacheRecord | undefined;
    for (const nodes of [1, 2, 3, 4, 5]) record = addResult(record, "k", { nodes }, [], nodes);
    record = addResult(record, "k", { nodes: 5 }, [line("e2e4")], 9);
    expect(record.results.map((r) => r.limit)).toEqual([2, 3, 4, 5]);
    expect(pickLines(record, { nodes: 5 })).toEqual([line("e2e4")]);
    expect(record.usedAt).toBe(9);
  });
});

describe("cachedEngine", () => {
  function counting() {
    const calls: string[] = [];
    let quits = 0;
    const engine: Engine = {
      analyze: async (fen) => {
        calls.push(fen);
        return { lines: [line("e2e4", 30)], ms: 5 };
      },
      quit: () => quits++,
    };
    return { calls, engine, quits: () => quits };
  }

  it("skips the engine for a repeat search", async () => {
    const store = memoryStore();
    const first = counting();
    const result = await cachedEngine(first.engine, store).analyze(FEN, { nodes: 10 }, 2);
    expect(result).toEqual({ lines: [line("e2e4", 30)], ms: 5 });

    const second = counting();
    const again = await cachedEngine(second.engine, store).analyze(FEN, { nodes: 10 }, 2);
    expect(again).toEqual({ lines: [line("e2e4", 30)], ms: 0 });
    expect(second.calls).toEqual([]);
  });

  it("searches again for a deeper request than the cache holds", async () => {
    const store = memoryStore();
    const engine = counting();
    const cached = cachedEngine(engine.engine, store);
    await cached.analyze(FEN, { nodes: 10 }, 2);
    await cached.analyze(FEN, { nodes: 20 }, 2);
    await cached.analyze(FEN, { nodes: 15 }, 2);
    expect(engine.calls).toHaveLength(2);
    expect(store.records.get(cacheKey(FEN, 2, { nodes: 10 }))?.results).toHaveLength(2);
  });

  it("always searches with searchMoves and stores nothing", async () => {
    const store = memoryStore();
    const engine = counting();
    const cached = cachedEngine(engine.engine, store);
    await cached.analyze(FEN, { nodes: 10 }, 1, ["e2e4"]);
    await cached.analyze(FEN, { nodes: 10 }, 1, ["e2e4"]);
    expect(engine.calls).toHaveLength(2);
    expect(store.records.size).toBe(0);
  });

  it("returns the search when the store fails", async () => {
    const broken: CacheStore = {
      get: () => Promise.reject(new Error("quota")),
      put: () => Promise.reject(new Error("quota")),
    };
    const engine = counting();
    const result = await cachedEngine(engine.engine, broken).analyze(FEN, { nodes: 10 }, 2);
    expect(result.lines).toEqual([line("e2e4", 30)]);
  });

  it("quits the engine", () => {
    const engine = counting();
    cachedEngine(engine.engine, memoryStore()).quit();
    expect(engine.quits()).toBe(1);
  });
});
