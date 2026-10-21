"use client";

import { type AnalysisJob, analysisJobs, userColor } from "@premove/chess-core";
import { useRef, useState } from "react";

import { fetchGames } from "@/app/lab/games";
import {
  type MoveAnalysis,
  type SearchLimit,
  analyzeGames,
  PARTIAL_REPORT_GAMES,
  poolSize,
  TWO_PASS,
} from "@/lib/engine/pool";
import { startEngine } from "@/lib/engine/worker-engine";

const ENGINE_URL = "/engine/stockfish-19-lite-single.js";
// ADR 0011: 50,000 nodes per full search.
const LIMIT = { nodes: 50_000 };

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

const share = (part: number, all: number) => (all ? part / all : 0);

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
  const [ignoreLichess, setIgnoreLichess] = useState(false);
  const [twoPass, setTwoPass] = useState(true);
  const [report, setReport] = useState<Report>({ userAgent: "", cores: 0 });
  const abortRef = useRef<AbortController | null>(null);
  const jsonRef = useRef<HTMLPreElement>(null);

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
    const used: AnalysisJob[] = ignoreLichess
      ? jobs.map((j) => ({ ...j, lichess: undefined }))
      : jobs;
    const lichess = used.filter((j) => j.lichess).length;
    const workers = poolSize(navigator.hardwareConcurrency);
    const setting = twoPass ? TWO_PASS : undefined;
    const base = { workers, limit: LIMIT, twoPass: setting ?? null };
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
        limit: LIMIT,
        twoPass: setting,
        signal: controller.signal,
        onProgress: (p) => {
          if (p.partialReady && partialSeconds === undefined) partialSeconds = seconds();
          setStatus(
            `analyzing ${p.movesDone}/${p.movesTotal} moves, ${p.gamesDone}/${p.gamesTotal} games`,
          );
        },
      });
      const run: Run = {
        ...base,
        loadMs,
        partialSeconds,
        totalSeconds: seconds(),
        ...summarize(analyses),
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
