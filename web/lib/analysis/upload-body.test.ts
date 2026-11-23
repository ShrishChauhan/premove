import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import {
  type AnalysisJob,
  analysisJobs,
  type Eval,
  type Game,
  moveFacts,
  parseGames,
} from "@premove/chess-core";
import { describe, expect, it } from "vitest";

import { MAX_PV_MOVES, UPLOAD_SEARCH, uploadBody } from "@/lib/analysis/upload-body";
import engine from "@/lib/engine/engine.json";
import { type MoveAnalysis, TWO_PASS } from "@/lib/engine/pool";

const fixture = resolve(process.cwd(), "../packages/chess-core/fixtures/lichess-50.ndjson");
const games = parseGames(readFileSync(fixture, "utf8")).games;
const openapi = JSON.parse(
  readFileSync(resolve(process.cwd(), "../packages/api-client/openapi.json"), "utf8"),
);

const cp = (value: number): Eval => ({ kind: "cp", cp: value });

// A fixture game with at least two user moves to analyze.
function gameWithJobs(): { game: Game; jobs: AnalysisJob[] } {
  for (const game of games) {
    const jobs = analysisJobs(game, "white");
    if (jobs.length >= 2) return { game, jobs };
  }
  throw new Error("no fixture game with two white jobs");
}

// An engine analysis whose best line is the played move, so the kept lines are legal.
function analysis(job: AnalysisJob, extra: Partial<MoveAnalysis> = {}): MoveAnalysis {
  return {
    gameId: job.gameId,
    ply: job.ply,
    source: "engine",
    evalBefore: cp(30),
    evalAfter: cp(20),
    lines: [
      { uci: job.uci, eval: cp(30), pv: [job.uci, "a7a6"] },
      { uci: "h2h3", eval: cp(10) },
    ],
    pass: "shallow",
    ms: 10,
    searches: 1,
    afterMs: 0,
    shallowMs: 10,
    ...extra,
  };
}

describe("UPLOAD_SEARCH", () => {
  it("matches the line search the API accepts (ADR 0014)", () => {
    expect(TWO_PASS.shallow).toEqual({ nodes: 10_000 });
    expect(UPLOAD_SEARCH).toEqual({ nodes: 10_000, multipv: 2, engine_sha256: engine.sha256 });
  });

  it("sends the same engine hash as the generated API schema", () => {
    const settings = openapi.components.schemas.SearchSettings.properties;
    expect(settings.engine_sha256.const).toBe(engine.sha256);
  });
});

describe("uploadBody", () => {
  it("sends each move's eval after, lines with PV and facts in snake case", () => {
    const { game, jobs } = gameWithJobs();
    const analyses = jobs.map((job) => analysis(job));

    const body = uploadBody(game, jobs, analyses);

    expect(body?.search).toEqual(UPLOAD_SEARCH);
    expect(body?.moves.map((m) => m.ply)).toEqual(jobs.map((j) => j.ply));
    const facts = moveFacts(game, jobs[0]!, analyses[0]!);
    expect(body?.moves[0]).toEqual({
      ply: jobs[0]!.ply,
      eval_after: cp(20),
      lines: [
        { eval: cp(30), pv: [jobs[0]!.uci, "a7a6"] },
        // A line without a PV sends its first move.
        { eval: cp(10), pv: ["h2h3"] },
      ],
      facts: expect.objectContaining({
        drop: facts.drop,
        error_class: facts.errorClass,
        missed_mate: facts.missedMate,
        phase: facts.phase,
        center: facts.center,
        motifs: facts.motifs,
      }),
    });
    expect(body?.moves[0]?.facts).not.toHaveProperty("gameId");
  });

  it("sends the shallow lines of a move the full pass re-searched", () => {
    const { game, jobs } = gameWithJobs();
    const shallowLines = [{ uci: jobs[0]!.uci, eval: cp(25), pv: [jobs[0]!.uci] }];
    const analyses = jobs.map((job, i) =>
      analysis(job, i === 0 ? { pass: "full", shallowLines } : {}),
    );

    const body = uploadBody(game, jobs, analyses);

    expect(body?.moves[0]?.lines).toEqual([{ eval: cp(25), pv: [jobs[0]!.uci] }]);
  });

  it("sends a Lichess move with the lines of its line search", () => {
    const { game, jobs } = gameWithJobs();
    const analyses = jobs.map((job) => analysis(job, { source: "lichess", pass: undefined }));

    const body = uploadBody(game, jobs, analyses);

    expect(body?.moves).toHaveLength(jobs.length);
    expect(body?.moves[0]?.lines[0]?.pv).toEqual([jobs[0]!.uci, "a7a6"]);
  });

  it("cuts the PV to the length the API accepts", () => {
    const { game, jobs } = gameWithJobs();
    const long = Array.from({ length: 30 }, () => "a2a3");
    const analyses = jobs.map((job) =>
      analysis(job, { lines: [{ uci: "a2a3", eval: cp(0), pv: long }] }),
    );

    const body = uploadBody(game, jobs, analyses);

    expect(body?.moves[0]?.lines[0]?.pv).toHaveLength(MAX_PV_MOVES);
  });

  it("leaves out a fact that moveFacts leaves undefined", () => {
    const { game, jobs } = gameWithJobs();
    // One line makes the position forced, and a forced position gets no time use.
    const analyses = jobs.map((job) => analysis(job, { lines: [{ uci: job.uci, eval: cp(0) }] }));

    const body = uploadBody(game, jobs, analyses);

    expect(moveFacts(game, jobs[0]!, analyses[0]!).timeUse).toBeUndefined();
    expect(body?.moves[0]?.facts.criticality).toBe("forced");
    expect(body?.moves[0]?.facts).not.toHaveProperty("time_use");
  });

  it("gives null when a move has no analysis", () => {
    const { game, jobs } = gameWithJobs();
    const analyses = jobs.slice(1).map((job) => analysis(job));

    expect(uploadBody(game, jobs, analyses)).toBeNull();
  });

  it("gives null when a move has no lines", () => {
    const { game, jobs } = gameWithJobs();
    const analyses = jobs.map((job, i) => analysis(job, i === 1 ? { lines: undefined } : {}));

    expect(uploadBody(game, jobs, analyses)).toBeNull();
  });

  it("sends no moves for a game without jobs", () => {
    const { game } = gameWithJobs();

    expect(uploadBody(game, [], [])).toEqual({ search: UPLOAD_SEARCH, moves: [] });
  });
});
