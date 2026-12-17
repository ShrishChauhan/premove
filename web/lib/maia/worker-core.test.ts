import { describe, expect, it } from "vitest";

import { MAIA_MOVES } from "@/lib/maia/encode";
import { createHandler, type RunModel } from "@/lib/maia/worker-core";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
const request = (fen: string, id = 1) => ({
  id,
  url: "/m.onnx",
  fen,
  eloSelf: 1500,
  eloOppo: 1700,
});

// A fake model that prefers e2e4 in its own frame. For black that is e7e5 on the board.
function fakeLoad(calls: { url: string; bins: number[][] }) {
  return async (url: string): Promise<RunModel> => {
    calls.url = url;
    return async (_boards, eloSelf, eloOppo) => {
      calls.bins.push([eloSelf, eloOppo]);
      const logits = new Float32Array(MAIA_MOVES.length);
      logits[MAIA_MOVES.indexOf("e2e4")] = 10;
      return logits;
    };
  };
}

describe("createHandler", () => {
  it("loads the model once and answers in the board's frame", async () => {
    const calls = { url: "", bins: [] as number[][] };
    let loads = 0;
    const load = fakeLoad(calls);
    const handle = createHandler((url) => {
      loads++;
      return load(url);
    });
    const white = await handle(request(START));
    const black = await handle(request(AFTER_E4, 2));
    expect(loads).toBe(1);
    expect(calls.url).toBe("/m.onnx");
    expect(calls.bins).toEqual([
      [5, 7],
      [5, 7],
    ]);
    expect(white.ok && white.moves[0]?.uci).toBe("e2e4");
    expect(black.ok && black.moves[0]?.uci).toBe("e7e5");
    expect(black.id).toBe(2);
  });

  it("reports a load failure as fatal", async () => {
    const handle = createHandler(async () => {
      throw new Error("404");
    });
    expect(await handle(request(START))).toEqual({ id: 1, ok: false, error: "404", fatal: true });
  });

  it("reports a bad FEN as not fatal", async () => {
    const handle = createHandler(fakeLoad({ url: "", bins: [] }));
    const reply = await handle(request("not a fen"));
    expect(reply.ok).toBe(false);
    expect(!reply.ok && reply.fatal).toBe(false);
  });
});
