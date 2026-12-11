import type { Engine, Line, Search, SearchLimit } from "@/lib/engine/pool";
import { type InfoLine, parseBestMove, parseInfo, toWhiteEval } from "@/lib/engine/uci";

/** The Stockfish lite single-threaded build (ADR 0011), copied by `scripts/copy-engine.mjs`. */
export const ENGINE_URL = "/engine/stockfish-19-lite-single.js";

// A crashed worker (for example out of memory) sends no error event. A timeout ends the wait.
const TIMEOUT_MS = 120_000;

/** A running engine worker, with its load time. */
export type WorkerEngine = Engine & { loadMs: number };

/**
 * Starts a Stockfish worker and waits until it answers `readyok`.
 *
 * @param url - The engine script under `/engine/`.
 * @returns The engine, with its load time in ms.
 */
export async function startEngine(url: string): Promise<WorkerEngine> {
  const start = performance.now();
  const worker = new Worker(url);
  let listener: ((line: string) => void) | null = null;
  let fail: ((error: Error) => void) | null = null;
  worker.onmessage = (event: MessageEvent<string>) => listener?.(String(event.data));
  worker.onerror = (event) => fail?.(new Error(event.message || "engine worker failed"));

  const send = (command: string) => worker.postMessage(command);
  const waitFor = (done: (line: string) => boolean) =>
    new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("engine stopped answering")), TIMEOUT_MS);
      fail = reject;
      listener = (line) => {
        if (!done(line)) return;
        clearTimeout(timer);
        resolve();
      };
    });

  send("uci");
  await waitFor((line) => line === "uciok").catch((error) => {
    worker.terminate();
    throw error;
  });
  send("setoption name Hash value 16");
  // MultiPV 2 matches the report: the gap to the second move marks critical positions.
  let multiPv = 2;
  send(`setoption name MultiPV value ${multiPv}`);
  send("isready");
  await waitFor((line) => line === "readyok");
  const loadMs = performance.now() - start;

  async function analyze(
    fen: string,
    limit: SearchLimit,
    lineCount: number,
    searchMoves?: string[],
  ): Promise<Search> {
    if (lineCount !== multiPv) {
      // The engine is idle between searches, so it takes the option at once.
      multiPv = lineCount;
      send(`setoption name MultiPV value ${multiPv}`);
    }
    const infos: InfoLine[] = [];
    const begin = performance.now();
    const finished = waitFor((line) => {
      const info = parseInfo(line);
      if (info) infos[info.multipv - 1] = info;
      return parseBestMove(line) !== undefined;
    });
    send(`position fen ${fen}`);
    const go = "nodes" in limit ? `go nodes ${limit.nodes}` : `go depth ${limit.depth}`;
    send(searchMoves ? `${go} searchmoves ${searchMoves.join(" ")}` : go);
    await finished;
    const lines: Line[] = infos
      .filter(Boolean)
      .map((info) => ({ uci: info.move, eval: toWhiteEval(info.score, fen), pv: info.pv }));
    return { lines, ms: performance.now() - begin };
  }

  return { loadMs, analyze, quit: () => worker.terminate() };
}
