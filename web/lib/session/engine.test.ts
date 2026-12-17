import type { Eval, Line } from "@premove/chess-core";
import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import type { Engine, SearchLimit } from "@/lib/engine/pool";
import { DEEP_LIMIT, ITEM_LIMIT, ITEM_LINES, itemEngine } from "@/lib/session/engine";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });

const START = new Chess().fen();
// Black to move is in check from the rook on e1.
const IN_CHECK = "4k3/8/8/8/8/8/8/4R1K1 b - - 0 1";
// White threatens nothing, but if White passes, Black mates with Rd1.
const BACK_RANK = "3r2k1/8/8/8/8/8/5PPP/6K1 w - - 0 1";

type Call = { fen: string; limit: SearchLimit; multiPv: number };

// A fake engine. It records calls, counts overlapping searches and fails on demand.
function fakeEngine(answer: (fen: string) => Line[] = () => [{ uci: "e2e4", eval: cp(30) }]) {
  const calls: Call[] = [];
  let running = 0;
  let maxRunning = 0;
  let failNext = 0;
  const engine: Engine = {
    analyze: async (fen, limit, multiPv) => {
      calls.push({ fen, limit, multiPv });
      running++;
      maxRunning = Math.max(maxRunning, running);
      await new Promise((resolve) => setTimeout(resolve, 1));
      running--;
      if (failNext > 0) {
        failNext--;
        throw new Error("engine failed");
      }
      return { lines: answer(fen), ms: 5 };
    },
    quit: () => {},
  };
  return {
    engine,
    calls,
    maxRunning: () => maxRunning,
    failOnce: () => {
      failNext = 1;
    },
  };
}

describe("itemEngine", () => {
  it("searches the item position once at MultiPV 3 and 100,000 nodes", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    const [a, b] = await Promise.all([items.searchItem(START), items.searchItem(START)]);
    expect(a).toBe(b);
    expect(fake.calls).toEqual([{ fen: START, limit: ITEM_LIMIT, multiPv: ITEM_LINES }]);
    expect(ITEM_LIMIT).toEqual({ nodes: 100_000 });
    expect(ITEM_LINES).toBe(3);
  });

  it("searches the threat once per position, reusing the item search", async () => {
    const fake = fakeEngine((fen) =>
      fen.includes(" w ")
        ? [{ uci: "h2h3", eval: cp(0) }]
        : [{ uci: "d8d1", eval: mate(-1), pv: ["d8d1"] }],
    );
    const items = itemEngine(fake.engine);
    await items.searchItem(BACK_RANK);
    const first = await items.searchThreat(BACK_RANK);
    const second = await items.searchThreat(BACK_RANK);
    expect(first).toEqual({ uci: "d8d1", san: "Rd1#", mate: true });
    expect(second).toBe(first);
    expect(fake.calls.map((c) => c.multiPv)).toEqual([3, 1]);
    expect(fake.calls[1]?.fen.split(" ")[1]).toBe("b");
  });

  it("runs no threat search when the mover is in check", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    expect(await items.searchThreat(IN_CHECK)).toBeUndefined();
    expect(fake.calls).toEqual([]);
  });

  it("keeps one after-move search per position and move", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    await items.searchAfter(START, "e2e4");
    await items.searchAfter(START, "e2e4");
    await items.searchAfter(START, "d2d4");
    expect(fake.calls.map((c) => [c.fen.split(" ")[0], c.multiPv])).toEqual([
      ["rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR", 1],
      ["rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR", 1],
    ]);
  });

  it("returns no lines and runs no search when the move ends the game", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    expect(await items.searchAfter("6k1/R4ppp/8/8/8/8/5PPP/6K1 w - - 0 1", "a7a8")).toEqual([]);
    expect(fake.calls).toEqual([]);
  });

  it("never runs two searches at once", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    await Promise.all([
      items.searchItem(START),
      items.searchAfter(START, "e2e4"),
      items.searchAfter(START, "g1f3"),
      items.searchThreat(START),
    ]);
    expect(fake.calls).toHaveLength(4);
    expect(fake.maxRunning()).toBe(1);
  });

  it("searches again after a failed search", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    fake.failOnce();
    await expect(items.searchItem(START)).rejects.toThrow("engine failed");
    await expect(items.searchItem(START)).resolves.toHaveLength(1);
    expect(fake.calls).toHaveLength(2);
  });

  it("plays two plies of the best line and runs one null-move search for the threat after", async () => {
    const fake = fakeEngine(() => [{ uci: "a1a2", eval: cp(0) }]);
    const items = itemEngine(fake.engine);
    const best: Line = { uci: "e2e4", eval: cp(30), pv: ["e2e4", "e7e5", "g1f3"] };
    expect(await items.threatAfter(START, best)).toBeUndefined();
    expect(fake.calls).toHaveLength(1);
    const call = fake.calls[0]!;
    expect(call.multiPv).toBe(1);
    // After 1. e4 e5 White is to move. The null-move position has Black to move.
    expect(call.fen.split(" ").slice(0, 2)).toEqual([
      "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR",
      "b",
    ]);
  });

  it("keeps one depth 12 search per position and MultiPV", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    const [a, b] = await Promise.all([items.searchDeep(START, 2), items.searchDeep(START, 2)]);
    expect(a).toBe(b);
    await items.searchDeep(START, 1);
    expect(fake.calls).toEqual([
      { fen: START, limit: DEEP_LIMIT, multiPv: 2 },
      { fen: START, limit: DEEP_LIMIT, multiPv: 1 },
    ]);
    expect(DEEP_LIMIT).toEqual({ depth: 12 });
    expect(items.timings.map((t) => t.kind)).toEqual(["deep", "deep"]);
  });

  it("records the time of each search", async () => {
    const fake = fakeEngine();
    const items = itemEngine(fake.engine);
    await items.searchItem(START);
    await items.searchAfter(START, "e2e4");
    expect(items.timings).toEqual([
      { kind: "item", ms: 5 },
      { kind: "after", ms: 5 },
    ]);
  });
});
