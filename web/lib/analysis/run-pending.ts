import { analysisJobs, type Game, parseChesscomGame, parseGame } from "@premove/chess-core";

import type { PendingGame, PendingResult, UploadOutcome } from "@/lib/analysis/api";
import { type AnalysisUpload, uploadBody } from "@/lib/analysis/upload-body";
import { analyzeGames, type Engine, FULL_LIMIT, TWO_PASS } from "@/lib/engine/pool";

/** Games asked for per `GET /games/pending` call. */
export const PENDING_BATCH = 10;

/**
 * Most games one open of the page analyzes, done and skipped together. The first sync stores
 * 100 games, so later opens work through the rest, newest first.
 */
export const MAX_GAMES_PER_OPEN = 20;

/** Where the run stands. Every kind but `running` ends it. */
export type PendingState =
  | { kind: "running"; done: number; skipped: number }
  | { kind: "done"; done: number; skipped: number }
  | { kind: "signed-out" }
  | { kind: "error" }
  | { kind: "cancelled" };

/** What the run calls. The page passes the real ones. Tests pass fakes. */
export type PendingDeps = {
  fetchPending: (limit: number, options: { signal?: AbortSignal }) => Promise<PendingResult>;
  upload: (
    gameId: string,
    body: AnalysisUpload,
    options: { signal?: AbortSignal },
  ) => Promise<UploadOutcome>;
  createEngine: () => Promise<Engine>;
  /** The number of engine workers, from `poolSize`. */
  size: number;
  signal?: AbortSignal;
  onUpdate: (state: PendingState) => void;
};

/**
 * Analyzes the user's pending games and uploads each one (ADR 0014, data path steps 1 and 2).
 *
 * Each game gets its own pool run with the report's settings, then one upload. A closed tab
 * loses at most the game in progress. A game whose export does not parse, whose moves fail
 * or that the API refuses is skipped. It stays pending, and the next open tries it again.
 *
 * @param deps - The API calls, the engine factory, the cancel signal and the update callback.
 * @returns The final state. `onUpdate` also gets it, and no update comes after it.
 */
export async function runPending(deps: PendingDeps): Promise<PendingState> {
  const { signal } = deps;
  const tried = new Set<string>();
  let done = 0;
  let skipped = 0;
  let ended = false;
  const update = (state: PendingState) => {
    if (!ended) deps.onUpdate(state);
  };
  const end = (state: PendingState) => {
    update(state);
    ended = true;
    return state;
  };
  const count = () => done + skipped;

  update({ kind: "running", done, skipped });
  try {
    while (count() < MAX_GAMES_PER_OPEN) {
      const result = await deps.fetchPending(PENDING_BATCH, { signal });
      if (signal?.aborted) return end({ kind: "cancelled" });
      if (result === "signed-out" || result === "error") return end({ kind: result });
      const fresh = result.games.filter((game) => !tried.has(game.id));
      if (!fresh.length) break;
      for (const pending of fresh) {
        if (count() >= MAX_GAMES_PER_OPEN) break;
        tried.add(pending.id);
        const outcome = await analyzeAndUpload(pending, deps);
        if (signal?.aborted) return end({ kind: "cancelled" });
        if (outcome === "signed-out" || outcome === "error") return end({ kind: outcome });
        if (outcome === "stored") done++;
        else skipped++;
        update({ kind: "running", done, skipped });
      }
    }
  } catch (error) {
    if (signal?.aborted) return end({ kind: "cancelled" });
    throw error;
  }
  return end({ kind: "done", done, skipped });
}

async function analyzeAndUpload(pending: PendingGame, deps: PendingDeps): Promise<UploadOutcome> {
  const game = parse(pending);
  if (!game) return "skipped";
  const jobs = analysisJobs(game, pending.color);
  let body: AnalysisUpload | null;
  if (!jobs.length) {
    body = uploadBody(game, [], []);
  } else {
    let analyses;
    try {
      ({ analyses } = await analyzeGames(jobs, {
        createEngine: deps.createEngine,
        size: deps.size,
        limit: FULL_LIMIT,
        twoPass: TWO_PASS,
        lichessLines: TWO_PASS.shallow,
        signal: deps.signal,
      }));
    } catch (error) {
      if (deps.signal?.aborted) throw error;
      // The engine did not start. The next game would fail the same way.
      return "error";
    }
    body = uploadBody(game, jobs, analyses);
  }
  if (!body) return "skipped";
  return deps.upload(pending.id, body, { signal: deps.signal });
}

// The provider picks the parser: Lichess export JSON or a Chess.com archive game.
function parse(pending: PendingGame): Game | undefined {
  try {
    const raw: unknown = JSON.parse(pending.export);
    const parsed = pending.provider === "chesscom" ? parseChesscomGame(raw) : parseGame(raw);
    return "moves" in parsed ? parsed : undefined;
  } catch {
    return undefined;
  }
}
