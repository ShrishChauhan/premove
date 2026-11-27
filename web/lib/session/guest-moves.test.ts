import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import {
  type AnalysisJob,
  type AnalyzedMove,
  analysisJobs,
  type Game,
  moveFacts,
  parseGames,
  userColor,
} from "@premove/chess-core";
import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { guestMoves } from "@/lib/session/guest-moves";

// thibault's last 50 games. Vitest runs in web/.
const fixture = resolve(process.cwd(), "../packages/chess-core/fixtures/lichess-50.ndjson");
const games = parseGames(readFileSync(fixture, "utf8")).games;
const USER = "thibault";
const jobsOf = (list: Game[]) => list.flatMap((g) => analysisJobs(g, userColor(g, USER)!));

// The first two legal moves as engine lines. The best line is up 30 cp for White.
function analyzed(job: AnalysisJob, withLines = true): AnalyzedMove {
  const moves = new Chess(job.fenBefore).moves({ verbose: true }).slice(0, 2);
  return {
    gameId: job.gameId,
    ply: job.ply,
    source: "engine",
    evalBefore: { kind: "cp", cp: 30 },
    evalAfter: { kind: "cp", cp: -200 },
    lines: withLines
      ? moves.map((m, i) => ({ uci: m.lan, eval: { kind: "cp", cp: 30 - 100 * i } }))
      : undefined,
  };
}

function gameWith(color: "white" | "black"): Game {
  const game = games.find((g) => userColor(g, USER) === color && jobsOf([g]).length);
  if (!game) throw new Error(`No ${color} game`);
  return game;
}

describe("guestMoves", () => {
  it("turns each analyzed user move into a planner move", () => {
    const game = gameWith("white");
    const [job] = jobsOf([game]);
    if (!job) throw new Error("No job");
    const analysis = analyzed(job);
    const [move] = guestMoves([game], [job], [analysis]);
    const facts = moveFacts(game, job, analysis);
    expect(move).toEqual({
      gameId: game.id,
      playedAt: game.createdAt,
      // move_analysis stores plies 1-based.
      ply: job.ply + 1,
      epd: job.fenBefore.split(" ").slice(0, 4).join(" "),
      moveUci: job.uci,
      bestMoveUci: analysis.lines?.[0]?.uci,
      evalBefore: { kind: "cp", cp: 30 },
      evalAfter: { kind: "cp", cp: -200 },
      error: facts.errorClass,
      tags: facts.criticality ? [`criticality:${facts.criticality}`] : [],
    });
  });

  it("keeps White's view for a move by Black", () => {
    const game = gameWith("black");
    const [job] = jobsOf([game]);
    if (!job) throw new Error("No job");
    const [move] = guestMoves([game], [job], [analyzed(job)]);
    expect(move?.epd.split(" ")[1]).toBe("b");
    expect(move?.evalBefore).toEqual({ kind: "cp", cp: 30 });
    expect(move?.evalAfter).toEqual({ kind: "cp", cp: -200 });
    // Up 30 to down 200 for White is a gain for Black.
    expect(move?.error).toBe("good");
  });

  it("leaves out a move without an engine line", () => {
    const game = gameWith("white");
    const jobs = jobsOf([game]).slice(0, 2);
    const [first, second] = jobs;
    if (!first || !second) throw new Error("Too few jobs");
    const moves = guestMoves([game], jobs, [analyzed(first, false), analyzed(second)]);
    expect(moves.map((m) => m.ply)).toEqual([second.ply + 1]);
  });

  it("reads only the newest 20 analyzed games", () => {
    const list = games.slice(0, 25);
    const jobs = jobsOf(list);
    // The newest game has no analysis, so it does not count toward the 20.
    const newest = [...list].sort((a, b) => b.createdAt - a.createdAt)[0];
    const analyses = jobs.filter((j) => j.gameId !== newest?.id).map((j) => analyzed(j));
    const kept = new Set(guestMoves(list, jobs, analyses).map((m) => m.gameId));
    const expected = list
      .filter((g) => g.id !== newest?.id && jobsOf([g]).length)
      .sort((a, b) => b.createdAt - a.createdAt)
      .slice(0, 20)
      .map((g) => g.id);
    expect([...kept].sort()).toEqual([...expected].sort());
  });
});
