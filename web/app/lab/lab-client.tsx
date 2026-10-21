"use client";

import { type AnalysisJob, analysisJobs, userColor } from "@premove/chess-core";
import { useRef, useState } from "react";

import { fetchGames } from "@/app/lab/games";
import {
  type PassResult,
  type TwoPassRow,
  FLAG_THRESHOLDS,
  simulateTwoPass,
} from "@/app/lab/two-pass";
import { type MoveAnalysis, type SearchLimit, analyzeGames, poolSize } from "@/lib/engine/pool";
import { startEngine } from "@/lib/engine/worker-engine";

const ENGINE_URL = "/engine/stockfish-19-lite-single.js";
// ADR 0011: 50,000 nodes per search. This run is the reference for the two-pass experiment.
const LIMIT = { nodes: 50_000 };
// Session C4b: the shallow limits of the two-pass experiment, run in this order.
const SHALLOW_LIMITS = [{ nodes: 5_000 }, { nodes: 10_000 }];

type Run = {
  workers: number;
  limit: SearchLimit;
  /** Slowest engine load, in ms. */
  loadMs: number;
  /** Seconds from the start until the first 20 games were done. */
  partialSeconds?: number;
  totalSeconds?: number;
  engineMoves: number;
  /** Share of engine moves whose played move was not in the top 2 lines. */
  secondSearchShare?: number;
  /** Engine time of all second searches, summed over workers, in seconds. */
  secondSearchSeconds?: number;
  failed?: number;
  cancelled?: boolean;
  error?: string;
};

/** One engine pass, in run order. Later passes on a warm phone run slower. */
type Pass = { order: number; nodes: number; startSeconds: number; seconds: number };

type Report = {
  userAgent: string;
  cores: number;
  fetch?: { username: string; status?: number; ms: number; error?: string; games?: number };
  skippedGames?: number;
  /** True when Lichess evals were dropped, so the engine analyzes every move. */
  ignoreLichess?: boolean;
  moves?: { total: number; lichess: number; engine: number };
  run?: Run;
  shallowRuns?: Run[];
  passes?: Pass[];
  twoPass?: (TwoPassRow & { shallowNodes: number })[];
};

/** The reference run that the two-pass experiment compares against. */
type Reference = { jobs: AnalysisJob[]; result: PassResult; begin: number };

function summarize(analyses: MoveAnalysis[]) {
  const engine = analyses.filter((a) => a.source === "engine");
  const second = engine.filter((a) => a.searches === 2);
  return {
    engineMoves: engine.length,
    secondSearchShare: engine.length ? second.length / engine.length : 0,
    secondSearchSeconds: second.reduce((sum, a) => sum + a.afterMs, 0) / 1000,
  };
}

/**
 * Lab controls: fetch a user's games, analyze them with the engine pool, run the two-pass
 * experiment, show JSON.
 */
export function LabClient() {
  const [username, setUsername] = useState("");
  const [status, setStatus] = useState("idle");
  const [jobs, setJobs] = useState<AnalysisJob[]>([]);
  const [ignoreLichess, setIgnoreLichess] = useState(false);
  const [report, setReport] = useState<Report>({ userAgent: "", cores: 0 });
  const abortRef = useRef<AbortController | null>(null);
  const referenceRef = useRef<Reference | null>(null);
  const jsonRef = useRef<HTMLPreElement>(null);

  async function onFetch() {
    setStatus("fetching");
    referenceRef.current = null;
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
    const { games, skipped, ...rest } = result;
    setReport({
      ...device,
      fetch: { username, ...rest, games: games.length },
      skippedGames: skipped,
      moves: { total: all.length, lichess, engine: all.length - lichess },
    });
    setStatus(`fetched ${games.length} games, ${all.length} moves`);
  }

  // Runs the pool once with one search limit. Rejects with an AbortError on cancel.
  async function runPool(limit: { nodes: number }, used: AnalysisJob[], label: string) {
    const workers = poolSize(navigator.hardwareConcurrency);
    const controller = new AbortController();
    abortRef.current = controller;
    let loadMs = 0;
    let partialSeconds: number | undefined;
    const begin = performance.now();
    const seconds = () => (performance.now() - begin) / 1000;
    setStatus(`${label} 0/${used.length} moves`);
    try {
      const { analyses, failed } = await analyzeGames(used, {
        createEngine: async () => {
          const engine = await startEngine(ENGINE_URL);
          loadMs = Math.max(loadMs, engine.loadMs);
          return engine;
        },
        size: workers,
        limit,
        signal: controller.signal,
        onProgress: (p) => {
          if (p.partialReady && partialSeconds === undefined) partialSeconds = seconds();
          setStatus(
            `${label} ${p.movesDone}/${p.movesTotal} moves, ${p.gamesDone}/${p.gamesTotal} games`,
          );
        },
      });
      const totalSeconds = seconds();
      const run: Run = {
        workers,
        limit,
        loadMs,
        partialSeconds,
        totalSeconds,
        ...summarize(analyses),
        failed: failed.length,
      };
      const result: PassResult = { analyses, partialSeconds, totalSeconds };
      return { run, result, begin };
    } finally {
      abortRef.current = null;
    }
  }

  function failure(error: unknown, label: string) {
    const cancelled = error instanceof DOMException && error.name === "AbortError";
    setStatus(cancelled ? "cancelled" : `${label} failed: ${String(error)}`);
    return { cancelled, error: String(error) };
  }

  async function onAnalyze() {
    // Without Lichess evals every move goes to the engine: the worst case for time.
    const used: AnalysisJob[] = ignoreLichess
      ? jobs.map((j) => ({ ...j, lichess: undefined }))
      : jobs;
    const lichess = used.filter((j) => j.lichess).length;
    referenceRef.current = null;
    setReport((r) => ({
      ...r,
      ignoreLichess,
      moves: { total: used.length, lichess, engine: used.length - lichess },
      run: undefined,
      shallowRuns: undefined,
      passes: undefined,
      twoPass: undefined,
    }));
    try {
      const { run, result, begin } = await runPool(LIMIT, used, "analyzing");
      referenceRef.current = { jobs: used, result, begin };
      const pass = { order: 1, nodes: LIMIT.nodes, startSeconds: 0, seconds: result.totalSeconds };
      setReport((r) => ({ ...r, run, passes: [pass] }));
      setStatus("done: analysis");
    } catch (error) {
      const run = { workers: 0, limit: LIMIT, loadMs: 0, engineMoves: 0 };
      setReport((r) => ({ ...r, run: { ...run, ...failure(error, "analysis") } }));
    }
  }

  async function onExperiment() {
    const reference = referenceRef.current;
    if (!reference) return;
    const shallowRuns: Run[] = [];
    const passes: Pass[] = [];
    const twoPass: (TwoPassRow & { shallowNodes: number })[] = [];
    try {
      for (const [index, limit] of SHALLOW_LIMITS.entries()) {
        const { run, result, begin } = await runPool(limit, reference.jobs, "two-pass");
        shallowRuns.push(run);
        // The order and start times show how much a warm phone slows the later passes.
        passes.push({
          order: index + 2,
          nodes: limit.nodes,
          startSeconds: (begin - reference.begin) / 1000,
          seconds: result.totalSeconds,
        });
        for (const threshold of FLAG_THRESHOLDS) {
          const row = simulateTwoPass({
            jobs: reference.jobs,
            shallow: result,
            reference: reference.result,
            threshold,
          });
          twoPass.push({ shallowNodes: limit.nodes, ...row });
        }
      }
      setStatus("done: two-pass");
    } catch (error) {
      failure(error, "two-pass");
    } finally {
      setReport((r) => ({ ...r, shallowRuns, passes: [...(r.passes ?? []), ...passes], twoPass }));
    }
  }

  const json = JSON.stringify(report, null, 2);
  const running = status.startsWith("analyzing") || status.startsWith("two-pass");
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
          disabled={status !== "done: analysis"}
          onClick={onExperiment}
        >
          Run two-pass experiment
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
