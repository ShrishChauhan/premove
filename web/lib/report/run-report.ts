import {
  type AnalysisJob,
  analysisJobs,
  buildReport,
  type Report,
  userColor,
} from "@premove/chess-core";

import {
  analyzeGames,
  type Engine,
  FULL_LIMIT,
  type MoveAnalysis,
  type Progress,
  TWO_PASS,
} from "@/lib/engine/pool";
import type { FetchResult } from "@/lib/lichess/games";
import { guestMoves } from "@/lib/session/guest-moves";
import type { GuestMove } from "@/lib/session/guest-plan";

/** Why a report could not be made. The page shows one sentence for each. */
export type ReportError =
  | "unknown-user"
  | "no-games"
  | "rate-limited"
  | "offline"
  | "network"
  | "site-error"
  | "engine-failed";

/** Where the report flow stands. `done`, `error` and `cancelled` end the flow. */
export type ReportState =
  | { kind: "fetching" }
  | { kind: "analyzing"; progress: Progress; partial?: Report }
  | { kind: "done"; report: Report; failedMoves: number; guestMoves: GuestMove[] }
  | { kind: "error"; error: ReportError }
  | { kind: "cancelled" };

/** What the flow calls. The page passes the real ones. Tests pass fakes. */
export type ReportDeps = {
  fetchGames: (username: string, options: { signal?: AbortSignal }) => Promise<FetchResult>;
  createEngine: () => Promise<Engine>;
  /** The number of engine workers, from `poolSize`. */
  size: number;
  /** `navigator.onLine`. A failed fetch while offline gives `offline`, not `network`. */
  isOnline: () => boolean;
  signal?: AbortSignal;
  onUpdate: (state: ReportState) => void;
};

/**
 * Runs the instant report: fetch the games, analyze the user's moves, build the report.
 *
 * The analysis uses the full limit of ADR 0011, two-pass from ADR 0012 and shallow lines on
 * Lichess-eval moves. The partial report is built once, when the first 20 games are done.
 * It holds only games whose moves are all analyzed. The done state also holds the planner's
 * moves (`guestMoves`), since the move facts and engine lines are not kept after the report.
 *
 * @param username - The Lichess or Chess.com username, any case. Both parsers lowercase
 *   player ids, so `userColor` matches on either site.
 * @param deps - The fetch, the engine factory, the cancel signal and the update callback.
 *   The fetch picks the site.
 * @returns The final state. `onUpdate` also gets it, and no update comes after it.
 */
export async function runReport(username: string, deps: ReportDeps): Promise<ReportState> {
  const { signal } = deps;
  // c8: the slow slide leak waits behind a build flag. Only `true` turns it on.
  const slides = process.env.NEXT_PUBLIC_SLIDES_ENABLED === "true";
  let ended = false;
  const update = (state: ReportState) => {
    if (!ended) deps.onUpdate(state);
  };
  const end = (state: ReportState) => {
    update(state);
    ended = true;
    return state;
  };

  update({ kind: "fetching" });
  let result: FetchResult;
  try {
    result = await deps.fetchGames(username, { signal });
  } catch (error) {
    if (signal?.aborted) return end({ kind: "cancelled" });
    throw error;
  }
  if (signal?.aborted) return end({ kind: "cancelled" });
  if (!result.ok) return end({ kind: "error", error: fetchError(result, deps.isOnline()) });

  const games = result.games.filter((game) => userColor(game, username));
  const jobs: AnalysisJob[] = games.flatMap((game) =>
    analysisJobs(game, userColor(game, username)!),
  );
  if (!jobs.length) return end({ kind: "error", error: "no-games" });

  const jobCount = new Map<string, number>();
  for (const j of jobs) jobCount.set(j.gameId, (jobCount.get(j.gameId) ?? 0) + 1);
  const done = new Map<string, MoveAnalysis>();
  let partial: Report | undefined;
  const buildPartial = () => {
    const doneCount = new Map<string, number>();
    for (const a of done.values()) doneCount.set(a.gameId, (doneCount.get(a.gameId) ?? 0) + 1);
    const complete = games.filter((g) => doneCount.get(g.id) === jobCount.get(g.id));
    const ids = new Set(complete.map((g) => g.id));
    const analyses = [...done.values()].filter((a) => ids.has(a.gameId));
    return buildReport({ username, games: complete, analyses, slides });
  };

  try {
    const { analyses, failed } = await analyzeGames(jobs, {
      createEngine: deps.createEngine,
      size: deps.size,
      limit: FULL_LIMIT,
      twoPass: TWO_PASS,
      lichessLines: TWO_PASS.shallow,
      signal,
      onAnalysis: (a) => done.set(`${a.gameId}:${a.ply}`, a),
      onProgress: (progress) => {
        if (progress.partialReady && !partial) partial = buildPartial();
        update({ kind: "analyzing", progress, partial });
      },
    });
    const report = buildReport({ username, games, analyses, slides });
    const moves = guestMoves(games, jobs, analyses);
    return end({ kind: "done", report, failedMoves: failed.length, guestMoves: moves });
  } catch {
    if (signal?.aborted) return end({ kind: "cancelled" });
    return end({ kind: "error", error: "engine-failed" });
  }
}

function fetchError(result: Extract<FetchResult, { ok: false }>, online: boolean): ReportError {
  switch (result.error) {
    case "not-found":
      return "unknown-user";
    case "rate-limited":
      return "rate-limited";
    case "http":
      return "site-error";
    case "cors-or-network":
      return online ? "network" : "offline";
  }
}
