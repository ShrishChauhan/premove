import { readFileSync, writeFileSync } from "node:fs";

import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { analysisJobs } from "./analysis-jobs";
import { parseGames } from "./parse";
import { userColor } from "./players";
import { buildReport } from "./report";
import type { Report } from "./report";
import type { SelfRating } from "./report-cards";
import type { AnalyzedMove } from "./report-facts";
import { MIN_SAMPLE } from "./report-rates";
import type { Rate } from "./report-rates";

const fixtureUrl = (name: string) => new URL(`../fixtures/${name}`, import.meta.url);
const { games } = parseGames(readFileSync(fixtureUrl("lichess-50.ndjson"), "utf8"));
const USER = "thibault";

// The golden: thibault's 50 games with committed analyses (fixtures/README.md).
describe("golden report", () => {
  const golden: { analyses: AnalyzedMove[] } = JSON.parse(
    readFileSync(fixtureUrl("golden-analyses.json"), "utf8"),
  );
  const selfRating: SelfRating = {
    strongest: "endgame",
    weakest: "time-pressure",
    frequency: "few-days",
  };
  const report = buildReport({ username: USER, games, analyses: golden.analyses, selfRating });

  it("matches golden-report.json", () => {
    // GOLDEN_WRITE=1 rewrites the expected file. Check the new file by hand before you commit it.
    if (process.env.GOLDEN_WRITE) {
      writeFileSync(fixtureUrl("golden-report.json"), `${JSON.stringify(report, null, 2)}\n`);
    }
    const expected: Report = JSON.parse(readFileSync(fixtureUrl("golden-report.json"), "utf8"));
    expect(JSON.parse(JSON.stringify(report))).toEqual(expected);
  });

  it("rests on every analyzed job", () => {
    const jobs = games.flatMap((g) => analysisJobs(g, userColor(g, USER)!));
    expect(golden.analyses).toHaveLength(jobs.length);
    expect(report.sample.positions).toBe(jobs.length);
  });

  it("gives a leak position that is legal and matches the game", () => {
    const position = report.leak.leak?.position;
    expect(position).toBeDefined();
    const game = games.find((g) => g.id === position!.gameId)!;
    expect(game.moves[position!.ply]!.uci).toBe(position!.played);
    expect(game.moves[position!.ply]!.fenBefore).toBe(position!.fen);
    const { solution } = position!;
    const chess = new Chess(position!.fen);
    expect(() =>
      chess.move({ from: solution.slice(0, 2), to: solution.slice(2, 4), promotion: solution[4] }),
    ).not.toThrow();
  });

  it("states a share only on 20 positions or more", () => {
    const rates: Rate[] = [
      ...Object.values(report.style.centers),
      report.style.criticalShare,
      ...Object.values(report.clock),
      ...Object.values(report.perception.areas),
    ];
    for (const r of rates) {
      expect(r.share !== undefined).toBe(r.total >= MIN_SAMPLE);
      expect(r.enough).toBe(r.total >= MIN_SAMPLE);
    }
  });
});
