import { readFileSync, readdirSync } from "node:fs";

import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { parseGames } from "./parse";
import type { Eval, Game } from "./types";

const fixture = (name: string) =>
  readFileSync(new URL(`../fixtures/${name}`, import.meta.url), "utf8");

const real = fixture("lichess-50.ndjson");
const rawGames = real
  .trim()
  .split("\n")
  .map((line) => JSON.parse(line));
const { games, skipped } = parseGames(real);
const edge = parseGames(fixture("edge-cases.ndjson"));

const edgeGame = (id: string): Game => {
  const game = edge.games.find((g) => g.id === id);
  if (!game) throw new Error(`edge case ${id} did not parse`);
  return game;
};

describe("the 50-game fixture", () => {
  it("parses all 50 games", () => {
    expect(skipped).toEqual([]);
    expect(games).toHaveLength(50);
  });

  it("gives one move per SAN token", () => {
    games.forEach((game, i) => {
      expect(game.moves.map((m) => m.san).join(" ")).toBe(rawGames[i].moves);
    });
  });

  it("starts the clocks at the initial time on plies 0 and 1", () => {
    for (const game of games) {
      if (!game.clock) continue;
      const slack = game.clock.incrementCs + 100;
      for (const move of game.moves.slice(0, 2)) {
        expect(Math.abs(move.clockAfterCs! - game.clock.initialCs)).toBeLessThanOrEqual(slack);
      }
    }
  });

  it("gives every move a clock, because every fixture game has clocks", () => {
    for (const game of games) {
      expect(game.moves.every((m) => m.clockAfterCs !== undefined)).toBe(true);
    }
  });

  it("passes division values through unchanged", () => {
    games.forEach((game, i) => {
      expect(game.division).toEqual(rawGames[i].division ?? {});
    });
  });

  it("chains fenBefore from the start position through each SAN", () => {
    for (const game of games) {
      const chess = new Chess();
      for (const move of game.moves) {
        expect(move.fenBefore).toBe(chess.fen());
        chess.move(move.san);
      }
    }
  });

  it("matches lichess-50.summary.json", () => {
    const summary = JSON.parse(fixture("lichess-50.summary.json"));
    expect(
      games.map((g) => ({
        id: g.id,
        plies: g.moves.length,
        clocks: g.moves.filter((m) => m.clockAfterCs !== undefined).length,
        evals: g.moves.filter((m) => m.evalAfter !== undefined).length,
        division: g.division,
      })),
    ).toEqual(summary);
  });
});

// Each PGN comment is "{ [%eval 0.18] [%clk 0:10:00] }". PGN clocks are rounded to seconds.
// Move numbers end in a space, so the regex keeps evals like "0.18".
function pgnMoves(pgn: string) {
  const movetext = pgn.slice(pgn.lastIndexOf("]\n") + 2).replace(/\d+\.(\.\.)? /g, "");
  return [...movetext.matchAll(/(\S+)\s*\{([^}]*)\}/g)].map(([, san, comment]) => {
    const clk = comment!.match(/\[%clk (\d+):(\d+):(\d+)\]/)!;
    const seconds = Number(clk[1]) * 3600 + Number(clk[2]) * 60 + Number(clk[3]);
    const ev = comment!.match(/\[%eval ([^\]]+)\]/)?.[1];
    const evalAfter: Eval | undefined =
      ev === undefined
        ? undefined
        : ev.startsWith("#")
          ? { kind: "mate", mate: Number(ev.slice(1)) }
          : { kind: "cp", cp: Math.round(Number(ev) * 100) };
    return { san, seconds, evalAfter };
  });
}

describe("the PGN export", () => {
  const files = readdirSync(new URL("../fixtures/pgn", import.meta.url));

  it("has 5 games to compare", () => {
    expect(files).toHaveLength(5);
  });

  it("clocks and evals match the PGN export for 5 games", () => {
    for (const file of files) {
      const game = games.find((g) => g.id === file.replace(".pgn", ""))!;
      const pgn = pgnMoves(fixture(`pgn/${file}`));
      expect(pgn).toHaveLength(game.moves.length);
      const plies = [0, 1, 2, game.moves.length - 3, game.moves.length - 2, game.moves.length - 1];
      for (const ply of plies) {
        const move = game.moves[ply]!;
        const expected = pgn[ply]!;
        expect(move.san).toBe(expected.san);
        expect(Math.round(move.clockAfterCs! / 100)).toBe(expected.seconds);
        expect(move.evalAfter).toEqual(expected.evalAfter);
      }
    }
  });
});

describe("edge cases", () => {
  it("parses a game with no division into an empty division", () => {
    expect(edgeGame("noDivis").division).toEqual({});
  });

  it("parses a correspondence game with no clocks", () => {
    const game = edgeGame("corresp");
    expect(game.clock).toBeUndefined();
    expect(game.moves.every((m) => m.clockAfterCs === undefined)).toBe(true);
  });

  it("reads mate evals and leaves the eval after the mating move undefined", () => {
    const moves = edgeGame("mateEva").moves;
    expect(moves[0]!.evalAfter).toEqual({ kind: "cp", cp: -10 });
    expect(moves[1]!.evalAfter).toEqual({ kind: "mate", mate: -3 });
    expect(moves[2]!.evalAfter).toEqual({ kind: "mate", mate: -1 });
    expect(moves[3]!.evalAfter).toBeUndefined();
  });

  it("reads the clock settings in centiseconds", () => {
    expect(edgeGame("noDivis").clock).toEqual({ initialCs: 18000, incrementCs: 200 });
  });

  it.each([
    ["chess96", "variant"],
    ["fromPos", "from-position"],
    ["illegal", "illegal-move"],
    ["noMoves", "no-moves"],
  ])("skips %s with reason %s", (id, reason) => {
    expect(edge.skipped).toContainEqual({ id, reason });
  });

  it("skips a line with no id as missing-fields", () => {
    expect(edge.skipped).toContainEqual({ reason: "missing-fields" });
  });

  it("skips a line that is not JSON and ignores blank lines", () => {
    expect(edge.skipped).toContainEqual({ reason: "not-json" });
    expect(edge.games.length + edge.skipped.length).toBe(13);
  });

  it.each([
    ["castleK", 6, "e1g1"],
    ["castleK", 7, "e8g8"],
    ["castleQ", 8, "e1c1"],
    ["castleQ", 9, "e8c8"],
    ["promote", 8, "h7h8q"],
    ["enPassa", 4, "e5d6"],
  ])("gives %s ply %i the UCI %s", (id, ply, uci) => {
    expect(edgeGame(id).moves[ply]!.uci).toBe(uci);
  });
});
