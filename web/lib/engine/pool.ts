import {
  type AnalysisJob,
  type AnalyzedMove,
  type Eval,
  type Line,
  moverDrop,
} from "@premove/chess-core";
import { Chess } from "chess.js";

/** How far the engine searches each position. */
export type SearchLimit = { nodes: number } | { depth: number };

// Re-exported so engine code keeps one import path for its types.
export type { Line };

/** The result of one search. `lines` is empty when the position has no legal moves. */
export type Search = { lines: Line[]; ms: number };

/** One engine worker, as the pool sees it. Tests pass a fake. */
export type Engine = {
  /** `searchMoves` limits the root to those UCI moves: the coach's forbid probe (G2e3b). */
  analyze: (
    fen: string,
    limit: SearchLimit,
    multiPv: number,
    searchMoves?: string[],
  ) => Promise<Search>;
  quit: () => void;
};

/** The evals for one user move, with the engine time it took. */
export type MoveAnalysis = AnalyzedMove & {
  /** Engine time for this move, all searches of both passes. */
  ms: number;
  /** Engine searches in the kept pass: 0 (Lichess evals alone), 1 or 2. A Lichess move with lines has 1. */
  searches: number;
  /** Time of the search after the move in the kept pass, 0 when there was none. */
  afterMs: number;
  /** Engine time of the shallow pass, 0 without two-pass. */
  shallowMs: number;
  /**
   * The shallow-pass lines, set only when the full pass replaced them. The analysis upload
   * sends shallow lines, because ADR 0014 fixes the line search at the shallow limit.
   */
  shallowLines?: Line[];
};

/** Where a run stands. Games count only games that have jobs. */
export type Progress = {
  movesDone: number;
  movesTotal: number;
  gamesDone: number;
  gamesTotal: number;
  /** True once the first `PARTIAL_REPORT_GAMES` games, in job order, are done. */
  partialReady: boolean;
  /** Lichess moves whose line search is done, failed searches included. */
  linesDone: number;
  /** Lichess moves that get a line search: 0 without `lichessLines`. */
  linesTotal: number;
};

/** A shallow search on every move, and the full search only where the shallow drop is large. */
export type TwoPass = {
  /** The search limit of the shallow pass. */
  shallow: SearchLimit;
  /** The shallow drop in the mover's win chance, in points from 0 to 100, that flags a move. */
  threshold: number;
};

/** The settings for one run. */
export type PoolOptions = {
  createEngine: () => Promise<Engine>;
  size: number;
  /** The full search limit. */
  limit: SearchLimit;
  /** Two-pass setting. Without it, every engine move gets the full search only. */
  twoPass?: TwoPass;
  /**
   * The limit of a MultiPV 2 search before each Lichess-eval move. The move keeps its Lichess
   * evals and gains the lines, for its criticality. Without it, Lichess moves skip the engine.
   */
  lichessLines?: SearchLimit;
  signal?: AbortSignal;
  onProgress?: (progress: Progress) => void;
  /** Gets each analysis when it is ready. A Lichess move comes again when its lines arrive. */
  onAnalysis?: (analysis: MoveAnalysis) => void;
};

/** The result of a run. Failed moves are left out of `analyses`. */
export type PoolResult = { analyses: MoveAnalysis[]; failed: AnalysisJob[] };

/** The report shows partial results once this many games are analyzed (ADR 0011). */
export const PARTIAL_REPORT_GAMES = 20;

/** The full search limit (ADR 0011). */
export const FULL_LIMIT: SearchLimit = { nodes: 50_000 };

/** The shallow search limit (ADR 0012). ADR 0014 fixes the uploaded line search to it. */
export const SHALLOW_NODES = 10_000;

/**
 * The measured two-pass setting (ADR 0012): 10,000 nodes, then the full search at a drop of
 * 1 point or more. A new value needs a new measurement like C4b, not a code edit alone.
 */
export const TWO_PASS: TwoPass = { shallow: { nodes: SHALLOW_NODES }, threshold: 1 };

const MAX_WORKERS = 4;
const DEFAULT_WORKERS = 2;

/**
 * Chooses the number of engine workers.
 *
 * @param cores - `navigator.hardwareConcurrency`, undefined when the browser does not say.
 * @returns One worker per core, at most 4. ADR 0011 measured no gain past 4.
 */
export function poolSize(cores: number | undefined): number {
  if (!cores || cores < 1) return DEFAULT_WORKERS;
  return Math.min(MAX_WORKERS, cores);
}

/**
 * Analyzes the user's moves with a pool of engine workers.
 *
 * Moves with Lichess evals skip the engine. Every other move gets a MultiPV 2 search before
 * the move. When the played move is not one of the two lines, a MultiPV 1 search after the
 * move gives its eval. With `twoPass`, these searches first run at the shallow limit. A move
 * whose shallow drop reaches the threshold gets them again at the full limit, on the same
 * worker. A failed move is retried once, from the start, on a new engine.
 *
 * With `lichessLines`, Lichess moves get a line search after every engine move. Their evals
 * exist from the start, so they count as done at once and the partial report never waits
 * for lines. A line search that fails twice leaves the move without lines.
 *
 * @param jobs - The moves, in game order, from `analysisJobs`.
 * @param options - Engine factory, pool size, search limits, cancel signal and progress callback.
 * @returns The analyses in job order, and the moves that failed twice.
 * @throws An `AbortError` when `signal` aborts. Every engine is stopped first.
 */
export async function analyzeGames(jobs: AnalysisJob[], options: PoolOptions): Promise<PoolResult> {
  const { createEngine, size, limit, twoPass, lichessLines, signal, onProgress, onAnalysis } =
    options;
  const results: (MoveAnalysis | undefined)[] = new Array(jobs.length);
  const failed = new Set<number>();
  const engines = new Set<Engine>();
  let stopped = false;

  const gameIds = [...new Set(jobs.map((j) => j.gameId))];
  const left = new Map(gameIds.map((id) => [id, 0]));
  for (const j of jobs) left.set(j.gameId, left.get(j.gameId)! + 1);
  const partialGames = gameIds.slice(0, PARTIAL_REPORT_GAMES);
  let movesDone = 0;
  let linesDone = 0;
  let linesTotal = 0;

  const report = () => {
    if (stopped) return;
    onProgress?.({
      movesDone,
      movesTotal: jobs.length,
      gamesDone: gameIds.filter((id) => left.get(id) === 0).length,
      gamesTotal: gameIds.length,
      partialReady: partialGames.every((id) => left.get(id) === 0),
      linesDone,
      linesTotal,
    });
  };
  const finish = (index: number) => {
    movesDone++;
    const id = jobs[index]!.gameId;
    left.set(id, left.get(id)! - 1);
  };

  const keep = (index: number, analysis: MoveAnalysis) => {
    results[index] = analysis;
    onAnalysis?.(analysis);
  };

  const queue: number[] = [];
  const lineQueue: number[] = [];
  jobs.forEach((j, index) => {
    if (j.lichess) {
      keep(index, fromLichess(j, j.lichess));
      finish(index);
      if (lichessLines) lineQueue.push(index);
    } else queue.push(index);
  });
  // Lines come last, so the engine moves keep the partial report timing of ADR 0012.
  linesTotal = lineQueue.length;
  queue.push(...lineQueue);
  report();

  const start = async () => {
    const engine = await createEngine();
    // A cancel during startup leaves no worker running.
    if (stopped) engine.quit();
    else engines.add(engine);
    return engine;
  };
  const replace = async (engine: Engine) => {
    engine.quit();
    engines.delete(engine);
    return start();
  };

  let next = 0;
  const worker = async () => {
    let engine = await start();
    while (!stopped && next < queue.length) {
      const index = queue[next++]!;
      const j = jobs[index]!;
      const run = (e: Engine) =>
        j.lichess
          ? addLines(e, j, results[index]!, lichessLines!)
          : analyzeTwoPass(e, j, limit, twoPass);
      let analysis: MoveAnalysis | undefined;
      try {
        analysis = await run(engine);
      } catch {
        if (stopped) return;
        engine = await replace(engine);
        try {
          analysis = await run(engine);
        } catch {
          if (stopped) return;
          // A Lichess move keeps its evals. Only engine moves fail.
          if (!j.lichess) failed.add(index);
          engine = await replace(engine);
        }
      }
      if (stopped) return;
      if (analysis) keep(index, analysis);
      if (j.lichess) linesDone++;
      else finish(index);
      report();
    }
  };

  const cancelled = new Promise<never>((_, reject) => {
    const onAbort = () => {
      stopped = true;
      engines.forEach((engine) => engine.quit());
      engines.clear();
      reject(new DOMException("Analysis cancelled", "AbortError"));
    };
    if (signal?.aborted) onAbort();
    else signal?.addEventListener("abort", onAbort, { once: true });
  });

  const workers = Math.min(size, queue.length);
  try {
    await Promise.race([Promise.all(Array.from({ length: workers }, worker)), cancelled]);
  } finally {
    engines.forEach((engine) => engine.quit());
    stopped = true;
  }
  return {
    analyses: results.filter((r): r is MoveAnalysis => r !== undefined),
    failed: [...failed].sort((a, b) => a - b).map((index) => jobs[index]!),
  };
}

function fromLichess(j: AnalysisJob, lichess: { before: Eval; after: Eval }): MoveAnalysis {
  return {
    gameId: j.gameId,
    ply: j.ply,
    source: "lichess",
    evalBefore: lichess.before,
    evalAfter: lichess.after,
    ms: 0,
    searches: 0,
    afterMs: 0,
    shallowMs: 0,
  };
}

async function addLines(
  engine: Engine,
  j: AnalysisJob,
  analysis: MoveAnalysis,
  limit: SearchLimit,
): Promise<MoveAnalysis> {
  const search = await engine.analyze(j.fenBefore, limit, 2);
  if (!search.lines.length) throw new Error(`no engine line before ply ${j.ply} of ${j.gameId}`);
  return { ...analysis, lines: search.lines, ms: search.ms, searches: 1 };
}

async function analyzeTwoPass(
  engine: Engine,
  j: AnalysisJob,
  limit: SearchLimit,
  twoPass: TwoPass | undefined,
): Promise<MoveAnalysis> {
  if (!twoPass) return { ...(await analyzeMove(engine, j, limit)), pass: "full", shallowMs: 0 };
  const shallow = await analyzeMove(engine, j, twoPass.shallow);
  if (moverDrop(j.fenBefore, shallow.evalBefore, shallow.evalAfter) < twoPass.threshold) {
    return { ...shallow, pass: "shallow", shallowMs: shallow.ms };
  }
  const full = await analyzeMove(engine, j, limit);
  return {
    ...full,
    pass: "full",
    ms: shallow.ms + full.ms,
    shallowMs: shallow.ms,
    shallowLines: shallow.lines,
  };
}

// One pass for one move: the search before the move, and the search after it when needed.
async function analyzeMove(
  engine: Engine,
  j: AnalysisJob,
  limit: SearchLimit,
): Promise<Omit<MoveAnalysis, "pass" | "shallowMs">> {
  const before = await engine.analyze(j.fenBefore, limit, 2);
  const best = before.lines[0];
  if (!best) throw new Error(`no engine line before ply ${j.ply} of ${j.gameId}`);
  const base = { gameId: j.gameId, ply: j.ply, source: "engine" as const, evalBefore: best.eval };
  const played = before.lines.find((line) => line.uci === j.uci);
  if (played) {
    return {
      ...base,
      evalAfter: played.eval,
      lines: before.lines,
      ms: before.ms,
      searches: 1,
      afterMs: 0,
    };
  }
  const after = await engine.analyze(j.fenAfter, limit, 1);
  return {
    ...base,
    evalAfter: after.lines[0]?.eval ?? endEval(j.fenAfter),
    lines: before.lines,
    ms: before.ms + after.ms,
    searches: 2,
    afterMs: after.ms,
  };
}

// The engine sends no line for a position without legal moves. Mate stores mate 0, as Lichess does.
function endEval(fen: string): Eval {
  return new Chess(fen).isCheckmate() ? { kind: "mate", mate: 0 } : { kind: "cp", cp: 0 };
}
