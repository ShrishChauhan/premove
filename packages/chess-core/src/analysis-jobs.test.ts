import { readFileSync } from "node:fs";

import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { analysisJobs, DEFAULT_MIDDLEGAME_PLY } from "./analysis-jobs";
import { parseGames } from "./parse";
import { userColor } from "./players";
import type { Game } from "./types";

const fixture = (name: string) =>
  readFileSync(new URL(`../fixtures/${name}`, import.meta.url), "utf8");

// The 50-game fixture is thibault's export.
const USER = "thibault";
const { games } = parseGames(fixture("lichess-50.ndjson"));
const summary: { id: string; evals: number }[] = JSON.parse(fixture("lichess-50.summary.json"));
const edge = parseGames(fixture("edge-cases.ndjson"));

const jobsFor = (game: Game) => {
  const color = userColor(game, USER);
  if (!color) throw new Error(`${USER} did not play ${game.id}`);
  return { color, jobs: analysisJobs(game, color) };
};

describe("analysisJobs", () => {
  it("starts at the middlegame ply", () => {
    for (const game of games.filter((g) => g.division.middle !== undefined)) {
      const { jobs } = jobsFor(game);
      for (const job of jobs) expect(job.ply).toBeGreaterThanOrEqual(game.division.middle!);
      const first = game.moves.find(
        (m) => m.ply >= game.division.middle! && m.color === jobsFor(game).color,
      );
      expect(jobs[0]?.ply).toBe(first?.ply);
    }
  });

  it("starts at ply 20 when Lichess sends no division", () => {
    const noDivision = games.filter((g) => g.division.middle === undefined);
    expect(noDivision.length).toBeGreaterThan(0);
    for (const game of noDivision) {
      const { jobs } = jobsFor(game);
      for (const job of jobs) expect(job.ply).toBeGreaterThanOrEqual(DEFAULT_MIDDLEGAME_PLY);
    }
  });

  it("lists only the user's moves, one job per move", () => {
    for (const game of games) {
      const { color, jobs } = jobsFor(game);
      const start = game.division.middle ?? DEFAULT_MIDDLEGAME_PLY;
      const expected = game.moves.filter((m) => m.color === color && m.ply >= start);
      expect(jobs.map((j) => j.ply)).toEqual(expected.map((m) => m.ply));
      expect(jobs.map((j) => j.uci)).toEqual(expected.map((m) => m.uci));
    }
  });

  it("gives no jobs for a game that ends before the middlegame", () => {
    const game = edge.games.find((g) => g.id === "noDivis")!;
    expect(game.moves.length).toBeLessThan(DEFAULT_MIDDLEGAME_PLY);
    expect(analysisJobs(game, "white")).toEqual([]);
  });

  it("sets fenAfter to the next move's fenBefore", () => {
    for (const game of games) {
      for (const job of jobsFor(game).jobs) {
        const next = game.moves[job.ply + 1];
        if (next) expect(job.fenAfter).toBe(next.fenBefore);
      }
    }
  });

  it("plays the last move with chess.js for its fenAfter", () => {
    const lastMoves = games.flatMap((game) => {
      const { jobs } = jobsFor(game);
      const last = jobs.at(-1);
      return last && last.ply === game.moves.length - 1 ? [last] : [];
    });
    expect(lastMoves.length).toBeGreaterThan(0);
    for (const job of lastMoves) {
      const chess = new Chess(job.fenBefore);
      chess.move({ from: job.uci.slice(0, 2), to: job.uci.slice(2, 4), promotion: job.uci[4] });
      expect(job.fenAfter).toBe(chess.fen());
    }
  });

  it("reuses Lichess evals before and after the move", () => {
    for (const game of games) {
      for (const job of jobsFor(game).jobs) {
        const before = game.moves[job.ply - 1]?.evalAfter;
        const after = game.moves[job.ply]?.evalAfter;
        if (before && after) expect(job.lichess).toEqual({ before, after });
        else expect(job.lichess).toBeUndefined();
      }
    }
  });

  it("matches the fixture summary: games without evals need the engine for every move", () => {
    const withoutEvals = new Set(summary.filter((g) => g.evals === 0).map((g) => g.id));
    expect(withoutEvals.size).toBe(10);
    for (const game of games) {
      const { jobs } = jobsFor(game);
      if (withoutEvals.has(game.id)) {
        expect(jobs.every((j) => j.lichess === undefined)).toBe(true);
      } else {
        // Lichess sends no eval after a mating move, so only that move can need the engine.
        const engine = jobs.filter((j) => j.lichess === undefined);
        expect(engine.every((j) => j.ply === game.moves.length - 1)).toBe(true);
      }
    }
  });
});
