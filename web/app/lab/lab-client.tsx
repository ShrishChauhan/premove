"use client";

import {
  type AnalysisJob,
  analysisJobs,
  criticality,
  type CriticalityRates,
  criticalityRates,
  type Game,
  type Line,
  moveFacts,
  userColor,
} from "@premove/chess-core";
import { useRef, useState } from "react";

import { fetchGames } from "@/lib/lichess/games";
import {
  type MoveAnalysis,
  type SearchLimit,
  analyzeGames,
  FULL_LIMIT,
  PARTIAL_REPORT_GAMES,
  poolSize,
  TWO_PASS,
} from "@/lib/engine/pool";
import { ENGINE_URL, startEngine } from "@/lib/engine/worker-engine";

type Run = {
  workers: number;
  limit: SearchLimit;
  /** The two-pass setting (ADR 0012), null for a one-pass run. */
  twoPass: { shallow: SearchLimit; threshold: number } | null;
  /** Slowest engine load, in ms. */
  loadMs: number;
  /** Seconds from the start until the first 20 games were done. */
  partialSeconds?: number;
  totalSeconds?: number;
  engineMoves: number;
  /** Share of engine moves whose played move was not in the top 2 lines, in the kept pass. */
  secondSearchShare?: number;
  /** Engine time of all second searches, summed over workers, in seconds. */
  secondSearchSeconds?: number;
  /** Share of engine moves that got the full search. */
  flaggedShare?: number;
  /** The same share for the first 20 games only. Shows whether flagged moves cluster early. */
  partialFlaggedShare?: number;
  /** Engine time of the shallow pass, summed over workers, in seconds. */
  shallowSeconds?: number;
  /** Shallow against full lines on unflagged moves. Set on a two-pass run after a one-pass run. */
  criticality?: CriticalityCheck;
  /** Two one-pass runs and this two-pass run on the same moves (C6). */
  noise?: NoiseCheck;
  /** The order the jobs went to the pool. */
  order: Order;
  /** True when Lichess moves got a shallow line search (C7a). */
  lichessLines: boolean;
  failed?: number;
  cancelled?: boolean;
  error?: string;
};

type Report = {
  userAgent: string;
  cores: number;
  fetch?: { username: string; status?: number; ms: number; error?: string; games?: number };
  skippedGames?: number;
  /** True when Lichess evals were dropped, so the engine analyzes every move. */
  ignoreLichess?: boolean;
  moves?: { total: number; lichess: number; engine: number };
  run?: Run;
};

/** How well criticality from one set of lines matches criticality from reference lines. */
type CriticalityCheck = {
  /** Moves with lines in both runs. */
  compared: number;
  agreement: number;
  /** Moves that are critical with the full lines. Under 20 makes the result low confidence. */
  referenceCritical: number;
  precision: number;
  recall: number;
  lowConfidence: boolean;
  /** Counts by full-line label, then shallow-line label. */
  counts: Record<string, Record<string, number>>;
};

/** Normal sends the jobs in game order. Reverse sends the last game first. */
type Order = "normal" | "reverse";

/** One finished one-pass run, kept for the noise check. */
type OnePass = { order: Order; analyses: MoveAnalysis[] };

/**
 * The noise floor (C6). Runs A and B are one-pass runs in different job orders, so their
 * engines build different hash states. Run C is the two-pass run.
 */
type NoiseCheck = {
  orders: { a: Order; b: Order; c: Order };
  /** A against B on every engine move: the noise floor. */
  floorAll: CriticalityCheck;
  /** A against B on the moves C kept at the shallow pass. */
  floorShallow: CriticalityCheck;
  /** A against C on the same moves: the C5 check with a known noise floor. */
  depthShallow: CriticalityCheck;
  /** The card rates from each run's facts. C uses its kept lines, as the report will. */
  rates: { a: CriticalityRates; b: CriticalityRates; c: CriticalityRates };
};

const share = (part: number, all: number) => (all ? part / all : 0);
const moveKey = (gameId: string, ply: number) => `${gameId}:${ply}`;
// Engine moves only: the C5 and C6 checks compare engine lines, not lines on Lichess moves.
const linesByKey = (analyses: MoveAnalysis[]) =>
  new Map(
    analyses.flatMap((a) =>
      a.source === "engine" && a.lines ? [[moveKey(a.gameId, a.ply), a.lines]] : [],
    ),
  );

// Sends the jobs game by game, last game first. Plies stay in order inside a game.
function reverseGames(jobs: AnalysisJob[]): AnalysisJob[] {
  const ids = [...new Set(jobs.map((j) => j.gameId))].reverse();
  return ids.flatMap((id) => jobs.filter((j) => j.gameId === id));
}

function checkNoise(
  a: OnePass,
  b: OnePass,
  c: MoveAnalysis[],
  order: Order,
  jobs: AnalysisJob[],
  games: Game[],
): NoiseCheck {
  const shallowKeys = new Set(
    c.filter((m) => m.pass === "shallow").map((m) => moveKey(m.gameId, m.ply)),
  );
  const onShallow = (lines: Map<string, Line[]>) =>
    new Map([...lines].filter(([key]) => shallowKeys.has(key)));
  const aLines = linesByKey(a.analyses);
  const bLines = linesByKey(b.analyses);
  const gameById = new Map(games.map((g) => [g.id, g]));
  const jobByKey = new Map(jobs.map((j) => [moveKey(j.gameId, j.ply), j]));
  const rates = (analyses: MoveAnalysis[]) =>
    criticalityRates(
      analyses.flatMap((m) => {
        const game = gameById.get(m.gameId);
        const job = jobByKey.get(moveKey(m.gameId, m.ply));
        return game && job ? [moveFacts(game, job, m)] : [];
      }),
    );
  return {
    orders: { a: a.order, b: b.order, c: order },
    floorAll: compareLines(jobs, aLines, bLines),
    floorShallow: compareLines(jobs, aLines, onShallow(bLines)),
    depthShallow: compareLines(jobs, aLines, onShallow(linesByKey(c))),
    rates: { a: rates(a.analyses), b: rates(b.analyses), c: rates(c) },
  };
}

// The C5 check: shallow lines the two-pass run kept, against the last one-pass run.
function checkCriticality(
  analyses: MoveAnalysis[],
  jobs: AnalysisJob[],
  fullLines: Map<string, Line[]>,
): CriticalityCheck {
  return compareLines(jobs, fullLines, linesByKey(analyses.filter((a) => a.pass === "shallow")));
}

// Compares raw criticality labels on the moves that have lines in both maps.
function compareLines(
  jobs: AnalysisJob[],
  referenceLines: Map<string, Line[]>,
  otherLines: Map<string, Line[]>,
): CriticalityCheck {
  const fens = new Map(jobs.map((j) => [moveKey(j.gameId, j.ply), j.fenBefore]));
  const counts: Record<string, Record<string, number>> = {};
  let compared = 0;
  let agree = 0;
  let shallowCritical = 0;
  let referenceCritical = 0;
  let bothCritical = 0;
  for (const [key, lines] of otherLines) {
    const fen = fens.get(key);
    const full = referenceLines.get(key);
    if (!fen || !full) continue;
    const reference = criticality(fen, full) ?? "none";
    const shallow = criticality(fen, lines) ?? "none";
    compared++;
    if (reference === shallow) agree++;
    if (shallow === "critical") shallowCritical++;
    if (reference === "critical") referenceCritical++;
    if (reference === "critical" && shallow === "critical") bothCritical++;
    counts[reference] ??= {};
    counts[reference][shallow] = (counts[reference][shallow] ?? 0) + 1;
  }
  return {
    compared,
    agreement: share(agree, compared),
    referenceCritical,
    precision: share(bothCritical, shallowCritical),
    recall: share(bothCritical, referenceCritical),
    lowConfidence: referenceCritical < 20,
    counts,
  };
}

function summarize(analyses: MoveAnalysis[]) {
  const engine = analyses.filter((a) => a.source === "engine");
  const second = engine.filter((a) => a.searches === 2);
  const gameIds = [...new Set(analyses.map((a) => a.gameId))];
  const partialGames = new Set(gameIds.slice(0, PARTIAL_REPORT_GAMES));
  const partial = engine.filter((a) => partialGames.has(a.gameId));
  const flagged = (list: MoveAnalysis[]) => list.filter((a) => a.pass === "full").length;
  return {
    engineMoves: engine.length,
    secondSearchShare: share(second.length, engine.length),
    secondSearchSeconds: second.reduce((sum, a) => sum + a.afterMs, 0) / 1000,
    flaggedShare: share(flagged(engine), engine.length),
    partialFlaggedShare: share(flagged(partial), partial.length),
    shallowSeconds: engine.reduce((sum, a) => sum + a.shallowMs, 0) / 1000,
  };
}

/** Lab controls: fetch a user's games, analyze them with the engine pool, show JSON. */
export function LabClient() {
  const [username, setUsername] = useState("");
  const [status, setStatus] = useState("idle");
  const [jobs, setJobs] = useState<AnalysisJob[]>([]);
  const [games, setGames] = useState<Game[]>([]);
  const [reverse, setReverse] = useState(false);
  const [ignoreLichess, setIgnoreLichess] = useState(false);
  const [twoPass, setTwoPass] = useState(true);
  const [lichessLines, setLichessLines] = useState(true);
  const [report, setReport] = useState<Report>({ userAgent: "", cores: 0 });
  const abortRef = useRef<AbortController | null>(null);
  const jsonRef = useRef<HTMLPreElement>(null);
  // The full lines of the last one-pass run, for the criticality check.
  const fullLinesRef = useRef(new Map<string, Line[]>());
  // The last two one-pass runs, for the noise check.
  const onePassRef = useRef<OnePass[]>([]);

  async function onFetch() {
    setStatus("fetching");
    const device = { userAgent: navigator.userAgent, cores: navigator.hardwareConcurrency };
    setReport(device);
    const result = await fetchGames(username);
    if (!result.ok) {
      setReport({ ...device, fetch: { username, ...result } });
      setStatus(`fetch failed: ${result.error}`);
      return;
    }
    const all = result.games.flatMap((game) => {
      const color = userColor(game, username);
      return color ? analysisJobs(game, color) : [];
    });
    const lichess = all.filter((j) => j.lichess).length;
    setJobs(all);
    setGames(result.games);
    onePassRef.current = [];
    const { games, skipped, ...rest } = result;
    setReport({
      ...device,
      fetch: { username, ...rest, games: games.length },
      skippedGames: skipped,
      moves: { total: all.length, lichess, engine: all.length - lichess },
    });
    setStatus(`fetched ${games.length} games, ${all.length} moves`);
  }

  async function onAnalyze() {
    // Without Lichess evals every move goes to the engine: the worst case for time.
    const kept: AnalysisJob[] = ignoreLichess
      ? jobs.map((j) => ({ ...j, lichess: undefined }))
      : jobs;
    const order: Order = reverse ? "reverse" : "normal";
    const used = reverse ? reverseGames(kept) : kept;
    const lichess = used.filter((j) => j.lichess).length;
    const workers = poolSize(navigator.hardwareConcurrency);
    const setting = twoPass ? TWO_PASS : undefined;
    const base = { workers, limit: FULL_LIMIT, twoPass: setting ?? null, order, lichessLines };
    setReport((r) => ({
      ...r,
      ignoreLichess,
      moves: { total: used.length, lichess, engine: used.length - lichess },
      run: undefined,
    }));
    const controller = new AbortController();
    abortRef.current = controller;
    let loadMs = 0;
    let partialSeconds: number | undefined;
    const begin = performance.now();
    const seconds = () => (performance.now() - begin) / 1000;
    setStatus(`analyzing 0/${used.length} moves`);
    try {
      const { analyses, failed } = await analyzeGames(used, {
        createEngine: async () => {
          const engine = await startEngine(ENGINE_URL);
          loadMs = Math.max(loadMs, engine.loadMs);
          return engine;
        },
        size: workers,
        limit: FULL_LIMIT,
        twoPass: setting,
        lichessLines: lichessLines ? TWO_PASS.shallow : undefined,
        signal: controller.signal,
        onProgress: (p) => {
          if (p.partialReady && partialSeconds === undefined) partialSeconds = seconds();
          setStatus(
            `analyzing ${p.movesDone}/${p.movesTotal} moves, ${p.gamesDone}/${p.gamesTotal} games`,
          );
        },
      });
      if (!setting) {
        fullLinesRef.current = linesByKey(analyses);
        onePassRef.current = [...onePassRef.current, { order, analyses }].slice(-2);
      }
      const compare = setting && fullLinesRef.current.size > 0;
      const [a, b] = onePassRef.current;
      const run: Run = {
        ...base,
        loadMs,
        partialSeconds,
        totalSeconds: seconds(),
        ...summarize(analyses),
        criticality: compare ? checkCriticality(analyses, used, fullLinesRef.current) : undefined,
        noise: setting && a && b ? checkNoise(a, b, analyses, order, used, games) : undefined,
        failed: failed.length,
      };
      setReport((r) => ({ ...r, run }));
      setStatus("done: analysis");
    } catch (error) {
      const cancelled = error instanceof DOMException && error.name === "AbortError";
      setStatus(cancelled ? "cancelled" : `analysis failed: ${String(error)}`);
      const run = { ...base, loadMs, engineMoves: 0, cancelled, error: String(error) };
      setReport((r) => ({ ...r, run }));
    } finally {
      abortRef.current = null;
    }
  }

  const json = JSON.stringify(report, null, 2);
  const running = status.startsWith("analyzing");
  const busy = running || status === "fetching";

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 p-6">
      <h1 className="text-3xl font-semibold">Engine lab</h1>
      <div className="flex flex-wrap items-center gap-2">
        <input
          aria-label="Lichess username"
          className="rounded border px-2 py-1"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
        />
        <button className="rounded border px-3 py-1" disabled={busy} onClick={onFetch}>
          Fetch games
        </button>
        <button
          className="rounded border px-3 py-1"
          disabled={busy || !jobs.length}
          onClick={onAnalyze}
        >
          Analyze
        </button>
        <button
          className="rounded border px-3 py-1"
          disabled={!running}
          onClick={() => abortRef.current?.abort()}
        >
          Cancel
        </button>
      </div>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={ignoreLichess}
          disabled={busy}
          onChange={(event) => setIgnoreLichess(event.target.checked)}
        />
        Ignore Lichess evals
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={twoPass}
          disabled={busy}
          onChange={(event) => setTwoPass(event.target.checked)}
        />
        Two-pass
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={lichessLines}
          disabled={busy}
          onChange={(event) => setLichessLines(event.target.checked)}
        />
        Lines on Lichess moves
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={reverse}
          disabled={busy}
          onChange={(event) => setReverse(event.target.checked)}
        />
        Reverse game order
      </label>
      <p data-testid="lab-status">{status}</p>
      <button
        className="self-start rounded border px-3 py-1"
        onClick={() => {
          // Plain http on a LAN address has no clipboard API. Select the text for a manual copy.
          if (navigator.clipboard) void navigator.clipboard.writeText(json);
          else if (jsonRef.current) window.getSelection()?.selectAllChildren(jsonRef.current);
        }}
      >
        Copy JSON
      </button>
      <pre ref={jsonRef} data-testid="lab-json" className="overflow-x-auto text-xs">
        {json}
      </pre>
    </main>
  );
}
