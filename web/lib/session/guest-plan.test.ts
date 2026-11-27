// The golden cases live in api/tests/fixtures/sessions/guest_sessions.json. The Python test
// `test_guest_golden_sessions` reads the same file, so both planner ports must agree.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import type { ErrorClass, Eval } from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import {
  type GuestMove,
  type PlannedGuestItem,
  planGuest,
  withGuestClose,
} from "@/lib/session/guest-plan";

type RawEval = { cp: number } | { mate: number };
type RawMove = {
  game_id: string;
  minutes: number;
  ply: number;
  epd: string;
  move_uci: string;
  best_move_uci: string;
  eval_before: RawEval;
  eval_after: RawEval;
  error: ErrorClass;
  tags: string[];
};
type Expected = Pick<PlannedGuestItem, "role" | "kind" | "epd" | "ply"> & {
  solution_uci: string[];
  game_id: string;
};
type Case = { name: string; minutes: 5 | 10; moves: RawMove[]; expected: Expected[] };

// Vitest runs in web/.
const fixture = resolve(process.cwd(), "../api/tests/fixtures/sessions/guest_sessions.json");
const { cases } = JSON.parse(readFileSync(fixture, "utf8")) as { cases: Case[] };

function toEval(raw: RawEval): Eval {
  return "cp" in raw ? { kind: "cp", cp: raw.cp } : { kind: "mate", mate: raw.mate };
}

function toMove(raw: RawMove): GuestMove {
  return {
    gameId: raw.game_id,
    playedAt: raw.minutes * 60_000,
    ply: raw.ply,
    epd: raw.epd,
    moveUci: raw.move_uci,
    bestMoveUci: raw.best_move_uci,
    evalBefore: toEval(raw.eval_before),
    evalAfter: toEval(raw.eval_after),
    error: raw.error,
    tags: raw.tags,
  };
}

function golden(name: string): GuestMove[] {
  const found = cases.find((c) => c.name === name);
  if (!found) throw new Error(`No case ${name}`);
  return found.moves.map(toMove);
}

function find(moves: GuestMove[], gameId: string, ply: number): GuestMove {
  const move = moves.find((m) => m.gameId.endsWith(gameId) && m.ply === ply);
  if (!move) throw new Error(`No move ${gameId}:${ply}`);
  return move;
}

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const summary = (items: PlannedGuestItem[]) =>
  items.map((item) => `${item.role} ${item.kind} ${item.gameId.slice(-1)}:${item.ply}`);

describe("planGuest golden cases", () => {
  it.each(cases.map((c) => [c.name, c] as const))("%s matches the Python planner", (_, c) => {
    const items = planGuest(c.moves.map(toMove), c.minutes);
    const fields = items.map((item) => ({
      role: item.role,
      kind: item.kind,
      epd: item.epd,
      solution_uci: item.solutionUci,
      game_id: item.gameId,
      ply: item.ply,
    }));
    expect(fields).toEqual(c.expected);
  });
});

describe("planGuest source rules", () => {
  const ten = golden("ten-minutes");
  it("asks for the best move after a thrown-away win", () => {
    // 400 to 50 cp: winning (above 70) to a draw (at most 65).
    const core = planGuest([find(ten, "1", 15), { ...find(ten, "2", 21), error: "mistake" }], 10);
    expect(summary(core)).toEqual(["warm_up better_move 1:15", "core conversion 2:21"]);
  });

  it("asks for the best move after a thrown-away draw", () => {
    // 0 to -350 cp: a draw (35 to 65) to a loss (at most 25).
    const core = planGuest([find(ten, "1", 15), find(ten, "3", 9)], 10);
    expect(summary(core)).toEqual(["warm_up better_move 1:15", "core conversion 3:9"]);
  });

  it("does not count a good move as a conversion miss", () => {
    const quiet = { ...find(ten, "3", 9), error: "good" as const };
    expect(planGuest([find(ten, "1", 15), quiet], 10)).toHaveLength(1);
  });

  it("asks for a forcing best move after a mistake that kept the result", () => {
    const core = planGuest([find(ten, "1", 15), find(ten, "2", 13)], 10);
    expect(summary(core)).toEqual(["warm_up better_move 1:15", "core better_move 2:13"]);
  });

  it("leaves an inaccuracy with a forcing best move out of better moves", () => {
    // Better moves need a mistake or worse. Anything-here needs a quiet best move.
    const forcing = { ...find(ten, "2", 13), error: "inaccuracy" as const };
    expect(planGuest([find(ten, "1", 15), forcing], 10)).toHaveLength(1);
  });

  it("asks for a quiet best move after an inaccuracy", () => {
    const core = planGuest([find(ten, "1", 15), find(ten, "2", 27)], 10);
    expect(summary(core)).toEqual(["warm_up better_move 1:15", "core anything_here 2:27"]);
  });

  it("asks which move was the blunder, with the played move as the solution", () => {
    const blunder = find(ten, "1", 19);
    const items = planGuest([find(ten, "1", 15), blunder], 10);
    // The same position is also an anything-here item. The which-blunder source comes first.
    expect(items[1]).toMatchObject({ kind: "which_blunder", solutionUci: [blunder.moveUci] });
  });

  it("gives each item an id from its game, ply and kind", () => {
    const [warmUp] = planGuest(ten, 10);
    expect(warmUp?.id).toBe(`${warmUp?.gameId}:15:better_move`);
  });
});

describe("planGuest warm-up", () => {
  const ten = golden("ten-minutes");
  const newest = ten.filter((m) => m.gameId.endsWith("1"));

  it("prefers the forcing error with the highest drop in the newest game", () => {
    // 1:19 drops more but its best move is quiet. 1:15 is forcing.
    expect(planGuest(newest, 10)[0]).toMatchObject({ role: "warm_up", ply: 15 });
  });

  it("takes the worst error when no error has a forcing best move", () => {
    const quiet = newest.filter((m) => m.ply === 19 || m.ply === 25);
    expect(planGuest(quiet, 10)[0]).toMatchObject({
      role: "warm_up",
      kind: "anything_here",
      ply: 19,
    });
  });

  it("gives a drop tie to the lowest ply", () => {
    const tied = [15, 11].map((ply) => ({
      ...find(ten, "1", ply),
      error: "mistake" as const,
      evalBefore: cp(0),
      evalAfter: cp(-150),
    }));
    expect(planGuest(tied, 10)[0]?.ply).toBe(11);
  });

  it("takes the first critical good move and asks for the played move", () => {
    const [warmUp] = planGuest(golden("quiet-newest-game"), 10);
    expect(warmUp).toMatchObject({ role: "warm_up", ply: 25, solutionUci: ["b3e6"] });
  });

  it("gives no warm-up when the newest game has nothing to train", () => {
    expect(planGuest(golden("nothing-to-train"), 10)).toEqual([]);
  });
});

describe("planGuest core", () => {
  it("takes one item per source per round, then fills from own games", () => {
    expect(summary(planGuest(golden("ten-minutes"), 10))).toEqual([
      "warm_up better_move 1:15",
      "core conversion 2:21",
      "core better_move 2:13",
      "core which_blunder 1:19",
      "core conversion 3:9",
    ]);
  });

  it("keeps two core items at 5 minutes", () => {
    expect(planGuest(golden("five-minutes"), 5)).toHaveLength(3);
  });

  it("takes the first order with the fewest same-kind neighbours", () => {
    // Planned order: conversion, then three better moves. No order avoids every pair.
    expect(summary(planGuest(golden("core-reorder"), 10))).toEqual([
      "warm_up better_move 1:15",
      "core better_move 2:13",
      "core conversion 2:21",
      "core better_move 3:9",
      "core better_move 3:11",
    ]);
  });

  it("never repeats a position", () => {
    const epds = planGuest(golden("ten-minutes"), 10).map((item) => item.epd);
    expect(new Set(epds).size).toBe(epds.length);
  });

  it("plans nothing without moves", () => {
    expect(planGuest([], 10)).toEqual([]);
  });
});

describe("withGuestClose", () => {
  it("replays the warm-up as the close item after the core", () => {
    const items = withGuestClose(planGuest(golden("ten-minutes"), 10));
    const warmUp = items[0];
    const close = items[items.length - 1];
    expect(items).toHaveLength(6);
    expect(close).toEqual({ ...warmUp, role: "close", id: `${warmUp?.id}:close` });
    expect(close?.id).not.toBe(warmUp?.id);
  });

  it("adds no close item without a warm-up", () => {
    expect(withGuestClose([])).toEqual([]);
  });
});
