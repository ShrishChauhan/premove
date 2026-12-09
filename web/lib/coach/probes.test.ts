import type { Eval, Line } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import { PROBE_LIMIT, runProbes } from "@/lib/coach/probes";
import type { Engine, SearchLimit } from "@/lib/engine/pool";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });

/** White's queen and rook against a lone king. */
const ATTACK = "4k3/8/8/8/8/8/8/Q3K2R w K - 0 1";
const NO_QUEEN = "4k3/8/8/8/8/8/8/4K2R w K - 0 1";
/** White to move is in check, so there is no null move. */
const CHECKED = "4k3/8/8/8/8/8/4r3/Q3K2R w K - 0 1";
const MATED = "R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1";

function fakeEngine(evals: Record<string, Eval> = {}) {
  const calls: { fen: string; limit: SearchLimit }[] = [];
  const engine: Engine = {
    analyze: async (fen, limit) => {
      calls.push({ fen, limit });
      if (fen === MATED) return { lines: [], ms: 1 };
      const line: Line = { uci: "a1a8", eval: evals[fen] ?? cp(900) };
      return { lines: [line], ms: 10 };
    },
    quit: () => {},
  };
  return { engine, calls };
}

describe("runProbes", () => {
  it("searches the base, each key piece, the pairs and the null move", async () => {
    const { engine, calls } = fakeEngine({ [NO_QUEEN]: cp(500) });
    const run = await runProbes(engine, ATTACK);
    expect(run.results.map((r) => r.kind)).toEqual(["base", "key", "key", "pair", "null"]);
    expect(calls.every((c) => c.limit === PROBE_LIMIT)).toBe(true);
    expect(run.totalMs).toBe(50);
    const queen = run.results.find((r) => r.kind === "key" && r.squares[0] === "a1");
    expect(queen?.effect).toBeGreaterThan(5);
    expect(run.results.find((r) => r.kind === "pair")?.squares).toEqual(["a1", "h1"]);
  });

  it("skips the null move in check", async () => {
    const { engine } = fakeEngine();
    const run = await runProbes(engine, CHECKED);
    expect(run.results.some((r) => r.kind === "null")).toBe(false);
  });

  it("stops after the base search when there is no legal move", async () => {
    const { engine, calls } = fakeEngine();
    const run = await runProbes(engine, MATED);
    expect(run.results).toEqual([{ kind: "base", squares: [], eval: undefined, ms: 1 }]);
    expect(calls).toHaveLength(1);
  });
});
