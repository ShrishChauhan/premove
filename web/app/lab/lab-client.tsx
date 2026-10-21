"use client";

import { useRef, useState } from "react";

import { type Agreement, type BenchResult, agreement, runBench } from "@/app/lab/bench";
import type { Analysis, SearchLimit } from "@/lib/engine/worker-engine";
import { fetchGames } from "@/app/lab/games";
import { type UserPosition, userPositions } from "@/app/lab/positions";

const LITE = "stockfish-19-lite-single";
const FULL = "stockfish-19-single";
const WORKERS = [1, 2, 4];
// Each full worker loads a 99 MB network. Four of them only repeat the two-worker result.
const FULL_WORKERS = [1, 2];
const LIMITS: SearchLimit[] = [
  { nodes: 50_000 },
  { nodes: 100_000 },
  { nodes: 200_000 },
  { depth: 10 },
  { depth: 12 },
];
const REFERENCE_LIMIT: SearchLimit = { depth: 18 };
// Speed runs use an even sample of the positions, so the grid ends in minutes.
const SPEED_SAMPLE = 120;
// Quality compares the first positions of the sample with the deep reference.
const QUALITY_SAMPLE = 50;

type Run =
  | (Omit<BenchResult, "analyses"> & {
      agreement?: Agreement;
      /** Projected time for all positions of the 50 games at this speed. */
      secondsForAllPositions: number;
    })
  | { build: string; workers: number; limit: SearchLimit; error: string };

type Report = {
  userAgent: string;
  cores: number;
  fetch?: { username: string; status?: number; ms: number; error?: string; games?: number };
  positions?: number;
  sample?: number;
  reference?: { build: string; limit: SearchLimit; seconds: number };
  runs: Run[];
};

function evenSample<T>(items: T[], size: number): T[] {
  if (items.length <= size) return items;
  return Array.from({ length: size }, (_, i) => items[Math.floor((i * items.length) / size)]!);
}

/** Lab controls: fetch games, run the quality reference, run the speed grid, show JSON. */
export function LabClient() {
  const [username, setUsername] = useState("");
  const [includeFull, setIncludeFull] = useState(false);
  const [status, setStatus] = useState("idle");
  const [positions, setPositions] = useState<UserPosition[]>([]);
  const [reference, setReference] = useState<Analysis[]>([]);
  const [report, setReport] = useState<Report>({ userAgent: "", cores: 0, runs: [] });
  const jsonRef = useRef<HTMLPreElement>(null);
  const sample = evenSample(positions, SPEED_SAMPLE).map((position) => position.fen);

  async function onFetch() {
    setStatus("fetching");
    const device = { userAgent: navigator.userAgent, cores: navigator.hardwareConcurrency };
    setReport((r) => ({ ...r, ...device }));
    const result = await fetchGames(username);
    if (!result.ok) {
      setReport((r) => ({ ...r, fetch: { username, ...result } }));
      setStatus(`fetch failed: ${result.error}`);
      return;
    }
    const all = result.games.flatMap((game) => userPositions(game, username));
    setPositions(all);
    const { games, ...rest } = result;
    setReport((r) => ({
      ...r,
      fetch: { username, ...rest, games: games.length },
      positions: all.length,
      sample: Math.min(all.length, SPEED_SAMPLE),
    }));
    setStatus(`fetched ${games.length} games, ${all.length} positions`);
  }

  async function onReference() {
    setStatus("running reference");
    const run = await runBench(sample.slice(0, QUALITY_SAMPLE), LITE, 4, REFERENCE_LIMIT);
    setReference(run.analyses);
    const seconds = (run.endedAt - run.startedAt) / 1000;
    setReport((r) => ({ ...r, reference: { build: LITE, limit: REFERENCE_LIMIT, seconds } }));
    setStatus("done: reference");
  }

  async function onGrid() {
    const builds = includeFull ? [LITE, FULL] : [LITE];
    const total = positions.length;
    for (const build of builds) {
      for (const workers of build === FULL ? FULL_WORKERS : WORKERS) {
        for (const limit of LIMITS) {
          setStatus(`running ${build} ${JSON.stringify(limit)} x${workers}`);
          let row: Run;
          try {
            const { analyses, ...run } = await runBench(sample, build, workers, limit);
            const quality = reference.length
              ? agreement(analyses.slice(0, QUALITY_SAMPLE), reference)
              : undefined;
            const secondsForAllPositions = total / run.summary.positionsPerSecond;
            row = { ...run, agreement: quality, secondsForAllPositions };
          } catch (error) {
            row = { build, workers, limit, error: String(error) };
          }
          setReport((r) => ({ ...r, runs: [...r.runs, row] }));
          // A failed worker count fails at every limit. Skip the rest.
          if ("error" in row) break;
        }
      }
    }
    setStatus("done: grid");
  }

  const json = JSON.stringify(report, null, 2);
  const busy = status.startsWith("running") || status === "fetching";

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
          disabled={busy || !positions.length}
          onClick={onReference}
        >
          Run quality reference
        </button>
        <button
          className="rounded border px-3 py-1"
          disabled={busy || !positions.length}
          onClick={onGrid}
        >
          Run speed grid
        </button>
        <label className="flex items-center gap-1">
          <input
            type="checkbox"
            checked={includeFull}
            onChange={(event) => setIncludeFull(event.target.checked)}
          />
          Include the 99 MB full build
        </label>
      </div>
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
