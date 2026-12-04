import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { parseChesscomGame } from "./chesscom";
import { clockBucket, timeLeftCs, timeSpentCs } from "./clock";
import { timeUse } from "./move-tags";
import type { Game, SkipReason } from "./types";

type Expected = {
  rated: boolean;
  speed: string;
  perf: string;
  createdAt: number;
  status: string;
  winner: "white" | "black" | null;
  players: Game["players"];
  clock: Game["clock"] | null;
  san: string[];
  uci: string[];
  clocksCs: number[] | null;
};
type Case = { name: string; note: string; id?: string; url?: string } & (
  { skip: SkipReason } | { game: Expected }
);

const read = (file: string) =>
  JSON.parse(readFileSync(new URL(`../fixtures/chesscom/${file}`, import.meta.url), "utf8"));

const raws: { uuid?: string; url: string }[] = read("games.json").games;
const cases: Case[] = read("expected.json").cases;

// Pairs each case with its raw game by uuid, or by url when the game has no uuid.
const rawFor = (c: Case) => {
  const raw = raws.find((r) => (c.id ? r.uuid === c.id : r.url === c.url));
  if (!raw) throw new Error(`no raw game for ${c.name}`);
  return raw;
};

const parsed = (name: string): Game => {
  const c = cases.find((x) => x.name === name)!;
  const result = parseChesscomGame(rawFor(c));
  if (!("moves" in result)) throw new Error(`${name} did not parse`);
  return result;
};

describe("the Chess.com fixtures", () => {
  it("has one case per raw game", () => {
    expect(cases.map(rawFor)).toHaveLength(raws.length);
    expect(new Set(cases.map((c) => c.name)).size).toBe(cases.length);
  });

  it.each(cases)("$name", (c) => {
    const result = parseChesscomGame(rawFor(c));
    if ("skip" in c) {
      expect(result).toEqual(c.id ? { id: c.id, reason: c.skip } : { reason: c.skip });
      return;
    }
    if (!("moves" in result)) throw new Error(`skipped: ${result.reason}`);
    const want = c.game;
    expect(result.id).toBe(c.id);
    expect(result.rated).toBe(want.rated);
    expect(result.speed).toBe(want.speed);
    expect(result.perf).toBe(want.perf);
    expect(result.createdAt).toBe(want.createdAt);
    expect(result.status).toBe(want.status);
    expect(result.winner).toBe(want.winner ?? undefined);
    expect(result.players).toEqual(want.players);
    expect(result.clock).toEqual(want.clock ?? undefined);
    expect(result.opening).toBeUndefined();
    expect(result.division).toEqual({});
    expect(result.moves.map((m) => m.san)).toEqual(want.san);
    expect(result.moves.map((m) => m.uci)).toEqual(want.uci);
    expect(result.moves.map((m) => m.ply)).toEqual(want.san.map((_, i) => i));
    const clocks = result.moves.map((m) => m.clockAfterCs);
    expect(clocks).toEqual(want.clocksCs ?? want.san.map(() => undefined));
    expect(JSON.stringify(result)).not.toContain("accurac");
  });
});

describe("parseChesscomGame", () => {
  it("keeps a clock on every ply of a repeated position", () => {
    const game = parsed("threefold-repetition");
    const position = (ply: number) => game.moves[ply]!.fenBefore.split(" ").slice(0, 4).join(" ");
    expect(position(0)).toBe(position(4));
    expect(game.moves.every((m) => m.clockAfterCs !== undefined)).toBe(true);
    expect(game.moves[0]!.clockAfterCs).not.toBe(game.moves[4]!.clockAfterCs);
  });

  it("reads tenths of a second as exact centiseconds", () => {
    expect(parsed("blitz-increment-mate").moves[2]!.clockAfterCs).toBe(17990);
  });

  it("chains fenBefore through each move", () => {
    const game = parsed("rapid-promotion");
    expect(game.moves[0]!.fenBefore).toBe(
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    );
    expect(game.moves[8]!.uci).toBe("b7a8q");
  });

  it("skips input that is not a game object", () => {
    expect(parseChesscomGame(null)).toEqual({ reason: "missing-fields" });
    expect(parseChesscomGame({ uuid: "u1" })).toEqual({ id: "u1", reason: "missing-fields" });
  });

  it("reads comments, NAGs and annotation marks around the moves", () => {
    const game = parseChesscomGame({
      uuid: "u2",
      rules: "chess",
      time_control: "60",
      time_class: "bullet",
      pgn: '[Event "x"]\n\n1. e4! $1 {[%clk 0:00:59]} { a note } 1... e5?! {[%clk 0:00:58.5]} *',
      white: { username: "A", result: "win" },
      black: { username: "B", result: "resigned" },
    });
    if (!("moves" in game)) throw new Error(game.reason);
    expect(game.moves.map((m) => [m.san, m.clockAfterCs])).toEqual([
      ["e4", 5900],
      ["e5", 5850],
    ]);
  });
});

describe("a daily game, which has no clock", () => {
  const game = parsed("daily-resign");

  it("gives no time data on any ply, never zero", () => {
    for (const move of game.moves) {
      expect(timeLeftCs(game, move.ply)).toBeUndefined();
      expect(timeSpentCs(game, move.ply)).toBeUndefined();
      expect(clockBucket(game, move.ply)).toBeUndefined();
      expect(timeUse(game, move.ply, "critical")).toBeUndefined();
      expect(timeUse(game, move.ply, "flexible")).toBeUndefined();
    }
  });
});

describe("the Chess.com clock rule", () => {
  // Chess.com adds the increment on every move, the first included. Real 3+1 games
  // read base plus increment on both clocks after move 1 (Cowork, 2026-12-05).
  const game = parsed("blitz-increment-mate");

  it("marks the game as Chess.com", () => {
    expect(game.provider).toBe("chesscom");
  });

  it("adds the increment on each side's first move", () => {
    // 18000 + 200 - 18190 and 18000 + 200 - 18150.
    expect(timeSpentCs(game, 0)).toBe(10);
    expect(timeSpentCs(game, 1)).toBe(50);
  });

  it("adds the increment on later moves too", () => {
    // 18190 + 200 - 17990.
    expect(timeSpentCs(game, 2)).toBe(400);
  });
});
