import type { Eval, Line } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import { whyProbes } from "@/lib/coach/why";
import type { Engine, SearchLimit } from "@/lib/engine/pool";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const LIMIT: SearchLimit = { nodes: 1000 };

/** Ra5 attacks the loose knight on h5. */
const THREAT = "4k3/8/8/7n/8/8/8/R5K1 w - - 0 1";
const AFTER = "4k3/8/8/R6n/8/8/8/6K1 b - - 1 1";
const FREE = "4k3/8/8/R6n/8/8/8/6K1 w - - 1 1";
const TAKEN = "4k3/8/8/7R/8/8/8/6K1 b - - 0 1";
/** Re1+ gives check, so there is no null move after it. */
const CHECKING = "4k3/8/8/7n/8/8/8/3R2K1 w - - 0 1";

type Call = { fen: string; searchMoves?: string[] };

function fakeEngine(lines: Record<string, Line>) {
  const calls: Call[] = [];
  const engine: Engine = {
    analyze: async (fen, limit, _multiPv, searchMoves) => {
      expect(limit).toBe(LIMIT);
      calls.push(searchMoves ? { fen, searchMoves } : { fen });
      const line = lines[searchMoves ? `${fen}|forbid` : fen];
      return { lines: line ? [line] : [], ms: 5 };
    },
    quit: () => {},
  };
  return { engine, calls };
}

describe("whyProbes", () => {
  it("searches the null move, the threat and the forbid probe", async () => {
    const { engine, calls } = fakeEngine({
      [FREE]: { uci: "a5h5", eval: cp(500), pv: ["a5h5", "e8d7"] },
      [TAKEN]: { uci: "e8d7", eval: cp(500), pv: ["e8d7"] },
      [`${AFTER}|forbid`]: { uci: "h5f6", eval: cp(150), pv: ["h5f6"] },
    });
    const out = await whyProbes(engine, THREAT, "a1a5", ["h5f4", "a5h5"], LIMIT);
    expect(out.positions).toEqual([
      { fen: FREE, cp: 500, pv: ["a5h5", "e8d7"] },
      { fen: TAKEN, cp: 500, pv: ["e8d7"] },
    ]);
    expect(out.forbids).toEqual([{ fen: AFTER, move: "h5f4", cp: 150, pv: ["h5f6"] }]);
    const forbid = calls.find((c) => c.searchMoves);
    expect(forbid?.searchMoves).not.toContain("h5f4");
    expect(forbid?.searchMoves?.length).toBeGreaterThan(1);
  });

  it("skips the null move after a check", async () => {
    const { engine, calls } = fakeEngine({});
    const out = await whyProbes(engine, CHECKING, "d1e1", ["e8d7"], LIMIT);
    expect(out.positions).toEqual([]);
    expect(calls.every((c) => c.searchMoves)).toBe(true);
  });

  it("sends nothing for a search with no line", async () => {
    const { engine } = fakeEngine({});
    const out = await whyProbes(engine, THREAT, "a1a5", [], LIMIT);
    expect(out).toEqual({ positions: [], forbids: [] });
  });
});
