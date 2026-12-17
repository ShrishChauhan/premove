import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { analysisJobs } from "./analysis-jobs";
import { parseGames } from "./parse";
import { userColor } from "./players";
import { buildReport, shareCard } from "./report";
import type { AnalyzedMove } from "./report-facts";
import type { LeakCard } from "./report-leak";
import { material } from "./slides";

const fixtureUrl = (name: string) => new URL(`../fixtures/${name}`, import.meta.url);
const { games } = parseGames(readFileSync(fixtureUrl("lichess-50.ndjson"), "utf8"));
const USER = "thibault";

// Flat evals: every move is good, so only the join and the counts matter.
const flat = (gameId: string, ply: number, uci: string, source: AnalyzedMove["source"]) => {
  const zero = { kind: "cp" as const, cp: 0 };
  const analysis: AnalyzedMove = { gameId, ply, source, evalBefore: zero, evalAfter: zero };
  if (source === "engine") analysis.lines = [{ uci, eval: zero }];
  return analysis;
};

describe("buildReport", () => {
  const two = games.slice(0, 2);
  const jobs = two.flatMap((g) => analysisJobs(g, userColor(g, USER)!));

  it("joins analyses by game id and ply and leaves jobs without one out", () => {
    const analyses = jobs
      .slice(1)
      .map((j, i) => flat(j.gameId, j.ply, j.uci, i % 2 ? "lichess" : "engine"));
    const report = buildReport({ username: USER, games: two, analyses });
    expect(report.sample.positions).toBe(jobs.length - 1);
    expect(report.sample.engineMoves + report.sample.lichessMoves).toBe(jobs.length - 1);
    expect(report.sample.lichessMoves).toBe(Math.floor((jobs.length - 1) / 2));
    expect(report.sample.games).toBe(2);
  });

  it("counts only games with an analyzed move", () => {
    const first = jobs.filter((j) => j.gameId === two[0]!.id);
    const analyses = first.map((j) => flat(j.gameId, j.ply, j.uci, "engine"));
    expect(buildReport({ username: USER, games: two, analyses }).sample.games).toBe(1);
  });

  it("skips games the user did not play", () => {
    const stranger = { ...two[0]!, players: { white: { userId: "a" }, black: { userId: "b" } } };
    const analyses = jobs.map((j) => flat(j.gameId, j.ply, j.uci, "engine"));
    const report = buildReport({ username: USER, games: [stranger, two[1]!], analyses });
    expect(report.sample.games).toBe(1);
    expect(report.perception.frequency.games).toBe(1);
  });
});

describe("buildReport with slides", () => {
  const two = games
    .filter((g) => userColor(g, USER) && analysisJobs(g, userColor(g, USER)!).length >= 12)
    .slice(0, 2);
  // The user's evals in centipawns over 7 own moves: a quiet slide from about 59 to 41.
  const SLIDE = [100, 60, 20, -20, -60, -100, -100, -100];

  // Each game slides on the first 7 own moves with equal material at both ends. Other moves are flat.
  const analyses = two.flatMap((game) => {
    const color = userColor(game, USER)!;
    const jobs = analysisJobs(game, color);
    const at = jobs.findIndex(
      (j, i) => i + 6 < jobs.length && material(j.fenBefore) === material(jobs[i + 4]!.fenBefore),
    );
    if (at < 0) throw new Error(`No quiet stretch in ${game.id}.`);
    const sign = color === "white" ? 1 : -1;
    return jobs.map((j, i) => {
      const k = i - at;
      const cp = (n: number) => ({ kind: "cp" as const, cp: sign * (SLIDE[n] ?? 0) });
      const analysis = flat(j.gameId, j.ply, j.uci, "lichess");
      if (k < 0 || k > 6) return analysis;
      return { ...analysis, evalBefore: cp(k), evalAfter: cp(k + 1) };
    });
  });

  it("finds the slides from the user's side when asked", () => {
    const report = buildReport({ username: USER, games: two, analyses, slides: true });
    expect(report.leak.slide).toMatchObject({ games: 2, total: 2 });
  });

  it("leaves the slide leak out by default", () => {
    expect(buildReport({ username: USER, games: two, analyses }).leak.slide).toBeUndefined();
  });
});

describe("shareCard", () => {
  it("copies the sample and the biggest leak", () => {
    const sample = { games: 50, positions: 900, engineMoves: 800, lichessMoves: 100 };
    const leaks: LeakCard = {
      leak: { id: "time-trouble", cost: 120.5, moves: 9, games: 6, positions: 900 },
      candidates: [],
    };
    expect(shareCard("Thibault", sample, leaks)).toEqual({
      username: "Thibault",
      games: 50,
      positions: 900,
      leak: { id: "time-trouble", cost: 120.5, moves: 9 },
    });
    expect(shareCard("Thibault", sample, { candidates: [] }).leak).toBeUndefined();
  });
});
