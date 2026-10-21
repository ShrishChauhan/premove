import { type Analysis, type SearchLimit, startEngine } from "@/lib/engine/worker-engine";
import type { Score } from "@/lib/engine/uci";

/** Speed figures for one benchmark run. */
export type Summary = {
  count: number;
  positionsPerSecond: number;
  medianMs: number;
  p95Ms: number;
};

/** One benchmark run: one build, one worker count, one search limit. */
export type BenchResult = {
  build: string;
  workers: number;
  limit: SearchLimit;
  /** Slowest engine load in the run, in ms. */
  loadMs: number;
  /** Wall-clock start and end, to match memory samples taken outside the page. */
  startedAt: number;
  endedAt: number;
  summary: Summary;
  analyses: Analysis[];
};

/** Agreement of one run with the deep reference run, as shares from 0 to 1. */
export type Agreement = { positions: number; bestMoveMatch: number; evalGapOver50: number };

// A mate counts as a large centipawn value, so a mate and +3 differ by more than 50.
const MATE_CP = 10_000;

/**
 * Summarizes the per-position times of a run.
 *
 * @param times - Time per position, in ms.
 * @param wallMs - Wall-clock time of the whole run, in ms.
 * @returns Count, positions per second, median and p95 (nearest rank).
 */
export function summarize(times: number[], wallMs: number): Summary {
  if (times.length === 0) return { count: 0, positionsPerSecond: 0, medianMs: 0, p95Ms: 0 };
  const sorted = [...times].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  // Indexes below are inside the non-empty array.
  const median = sorted.length % 2 ? sorted[mid]! : (sorted[mid - 1]! + sorted[mid]!) / 2;
  return {
    count: times.length,
    positionsPerSecond: (times.length * 1000) / wallMs,
    medianMs: median,
    p95Ms: sorted[Math.ceil(sorted.length * 0.95) - 1]!,
  };
}

function toCp(score: Score): number {
  return "cp" in score ? score.cp : Math.sign(score.mate) * MATE_CP;
}

/**
 * Compares a run with a reference run on the same positions.
 *
 * @param run - Analyses from the run under test.
 * @param reference - Analyses from the deep reference run, in the same order.
 * @returns The share with the same best move, and the share with top evals over 50 cp apart.
 */
export function agreement(run: Analysis[], reference: Analysis[]): Agreement {
  const n = Math.min(run.length, reference.length);
  let same = 0;
  let gap = 0;
  for (let i = 0; i < n; i++) {
    const ours = run[i]!;
    const theirs = reference[i]!;
    if (ours.bestMove === theirs.bestMove) same++;
    const a = ours.lines[0];
    const b = theirs.lines[0];
    if (a && b && Math.abs(toCp(a.score) - toCp(b.score)) > 50) gap++;
  }
  return { positions: n, bestMoveMatch: n ? same / n : 0, evalGapOver50: n ? gap / n : 0 };
}

/**
 * Analyzes positions with a pool of engine workers and times it.
 *
 * @param fens - The positions.
 * @param build - The engine script name in `/engine/`, without `.js`.
 * @param workers - The number of engine workers.
 * @param limit - The search limit per position.
 * @returns The timings and the analyses, in the order of `fens`.
 */
export async function runBench(
  fens: string[],
  build: string,
  workers: number,
  limit: SearchLimit,
): Promise<BenchResult> {
  const startedAt = Date.now();
  const started = await Promise.allSettled(
    Array.from({ length: workers }, () => startEngine(`/engine/${build}.js`)),
  );
  const engines = started.flatMap((result) =>
    result.status === "fulfilled" ? [result.value] : [],
  );
  const failed = started.find((result) => result.status === "rejected");
  if (failed) {
    engines.forEach((engine) => engine.quit());
    throw failed.reason;
  }
  const analyses: Analysis[] = new Array(fens.length);
  let next = 0;
  const begin = performance.now();
  try {
    await Promise.all(
      engines.map(async (engine) => {
        while (next < fens.length) {
          const index = next++;
          analyses[index] = await engine.analyze(fens[index]!, limit);
        }
      }),
    );
  } finally {
    engines.forEach((engine) => engine.quit());
  }
  const wallMs = performance.now() - begin;
  return {
    build,
    workers,
    limit,
    loadMs: Math.max(...engines.map((engine) => engine.loadMs)),
    startedAt,
    endedAt: Date.now(),
    summary: summarize(
      analyses.map((analysis) => analysis.ms),
      wallMs,
    ),
    analyses,
  };
}
