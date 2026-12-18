import type { Eval, Line } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import {
  endWin,
  PARTNER_GAP,
  partnerMove,
  PLAY_OUT_MOVES,
  playMove,
  type PlayOut,
  playOutBlock,
  type PlayOutBlockInput,
  playOutOver,
  playOutText,
  referenceFen,
  startPlayOut,
} from "@/lib/session/play-out";

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const line = (value: Eval, pv: string[] = ["e2e4"]): Line => ({
  uci: pv[0] ?? "",
  eval: value,
  pv,
});

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const BLACK = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
// White mates with Qh5xf7 after 1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6.
const SCHOLAR = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4";
// Black to move is stalemated.
const STALEMATE = "k7/2Q5/1K6/8/8/8/8/8 b - - 0 1";
// White to move is mated.
const MATED = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3";

// Knights shuffle out and back, so every move stays legal.
const SHUFFLE = ["g1f3", "g8f6", "f3g1", "f6g8"];

function play(state: PlayOut, moves: readonly string[]): PlayOut {
  return moves.reduce<PlayOut>((s, uci) => {
    const next = playMove(s, uci);
    if (!next) throw new Error(`refused ${uci}`);
    return next;
  }, state);
}

describe("startPlayOut", () => {
  it("gives the user the side to move", () => {
    expect(startPlayOut(START)).toMatchObject({
      fen: START,
      user: "white",
      moves: [],
      userMoves: 0,
    });
    expect(startPlayOut(BLACK).user).toBe("black");
  });
});

describe("playMove", () => {
  it("counts only the user's moves", () => {
    const state = play(startPlayOut(START), ["g1f3", "g8f6", "f3g1"]);

    expect(state.userMoves).toBe(2);
    expect(state.moves).toEqual(["g1f3", "g8f6", "f3g1"]);
  });

  it("refuses an illegal move", () => {
    expect(playMove(startPlayOut(START), "e2e5")).toBeUndefined();
  });

  it("refuses a move once the play-out is over", () => {
    const moves = Array.from({ length: 16 }, (_, i) => SHUFFLE[i % 4] ?? "");
    const over = play(startPlayOut(START), moves);

    expect(playMove(over, "g1f3")).toBeUndefined();
  });
});

describe("playOutOver", () => {
  it("ends after the partner answers the user's 8th move", () => {
    const moves = Array.from({ length: 16 }, (_, i) => SHUFFLE[i % 4] ?? "");
    const afterUser = play(startPlayOut(START), moves.slice(0, 15));

    expect(afterUser.userMoves).toBe(PLAY_OUT_MOVES);
    expect(playOutOver(afterUser)).toBe(false);
    expect(playOutOver(play(afterUser, moves.slice(15)))).toBe(true);
  });

  it("ends early at mate", () => {
    const state = play(startPlayOut(SCHOLAR), ["h5f7"]);

    expect(state.userMoves).toBe(1);
    expect(playOutOver(state)).toBe(true);
  });

  it("is open at the start", () => {
    expect(playOutOver(startPlayOut(START))).toBe(false);
  });
});

describe("partnerMove", () => {
  it("plays Maia-2's top move", () => {
    const odds = [
      { uci: "e7e5", p: 0.2 },
      { uci: "c7c5", p: 0.5 },
    ];

    expect(partnerMove(odds)).toBe("c7c5");
  });

  it("breaks a tie by move text", () => {
    expect(
      partnerMove([
        { uci: "e7e5", p: 0.4 },
        { uci: "c7c5", p: 0.4 },
      ]),
    ).toBe("c7c5");
  });

  it("gives nothing for no odds", () => {
    expect(partnerMove([])).toBeUndefined();
  });

  it("plays 200 points above the user", () => {
    expect(PARTNER_GAP).toBe(200);
  });
});

describe("endWin", () => {
  it("reads the first line for the user's colour", () => {
    expect(endWin(START, "white", [line(cp(0))])).toBe(50);
    expect(endWin(START, "white", [line(cp(300))])).toBeGreaterThan(70);
    expect(endWin(START, "black", [line(cp(300))])).toBeLessThan(30);
  });

  it("scores mate as 0 or 100 and a draw as 50 with no search", () => {
    expect(endWin(MATED, "white", [])).toBe(0);
    expect(endWin(MATED, "black", [])).toBe(100);
    expect(endWin(STALEMATE, "white", [])).toBe(50);
  });

  it("gives nothing with no line in an open position", () => {
    expect(endWin(START, "white", [])).toBeUndefined();
  });
});

describe("referenceFen", () => {
  it("plays the best line from the start", () => {
    expect(referenceFen(START, line(cp(20), ["e2e4"]))).toBe(BLACK);
  });

  it("stops at 16 plies", () => {
    const pv = Array.from({ length: 20 }, (_, i) => SHUFFLE[i % 4] ?? "");
    const capped = referenceFen(START, line(cp(0), pv));

    expect(capped.split(" ").slice(0, 4).join(" ")).toBe(START.split(" ").slice(0, 4).join(" "));
    expect(capped.split(" ")[5]).toBe("9");
  });

  it("stops at the first illegal move", () => {
    expect(referenceFen(START, line(cp(0), ["e2e4", "e2e4"]))).toBe(BLACK);
  });
});

describe("playOutBlock", () => {
  const open: PlayOutBlockInput = {
    flag: true,
    config: { enabled: true, modelUrl: "https://example.test/maia.onnx" },
    gate: () => true,
    playOut: { arm: "play", elo: 1500 },
    skipped: false,
  };

  it("offers the step when every check passes", () => {
    expect(playOutBlock(open)).toBeUndefined();
  });

  it("checks in order: off, no-model, gate, no-rating, skipped, control", () => {
    const closed: PlayOutBlockInput = {
      flag: true,
      config: { enabled: true, modelUrl: "" },
      gate: () => false,
      playOut: { arm: "control", elo: null },
      skipped: true,
    };

    expect(playOutBlock({ ...closed, flag: false })).toBe("off");
    expect(playOutBlock({ ...closed, config: { enabled: false, modelUrl: "x" } })).toBe("off");
    expect(playOutBlock(closed)).toBe("no-model");
    expect(playOutBlock({ ...closed, config: open.config })).toBe("gate");
    expect(playOutBlock({ ...closed, config: open.config, gate: open.gate })).toBe("no-rating");
    const rated = { ...closed, config: open.config, gate: open.gate };
    expect(playOutBlock({ ...rated, playOut: { arm: "control", elo: 1500 } })).toBe("skipped");
    expect(playOutBlock({ ...rated, playOut: { arm: "control", elo: 1500 }, skipped: false })).toBe(
      "control",
    );
  });
});

describe("playOutText", () => {
  it("gives both rounded numbers and names no concept", () => {
    expect(playOutText(41.2, 63.4)).toBe("You kept 41% win chance. Best play keeps 63%.");
  });
});
