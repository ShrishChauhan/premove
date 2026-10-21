import { type InfoLine, parseBestMove, parseInfo } from "@/lib/engine/uci";

/** How far the engine searches each position. */
export type SearchLimit = { nodes: number } | { depth: number };

/** The engine's answer for one position. */
export type Analysis = {
  bestMove: string | null;
  /** The last info line for each MultiPV rank, best first. */
  lines: InfoLine[];
  ms: number;
};

// A crashed worker (for example out of memory) sends no error event. A timeout ends the wait.
const TIMEOUT_MS = 120_000;

/** One running engine worker. */
export type Engine = {
  loadMs: number;
  analyze: (fen: string, limit: SearchLimit) => Promise<Analysis>;
  quit: () => void;
};

/**
 * Starts a Stockfish worker and waits until it answers `readyok`.
 *
 * @param url - The engine script under `/engine/`.
 * @returns The engine, with its load time in ms.
 */
export async function startEngine(url: string): Promise<Engine> {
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
  send("setoption name MultiPV value 2");
  send("isready");
  await waitFor((line) => line === "readyok");
  const loadMs = performance.now() - start;

  async function analyze(fen: string, limit: SearchLimit): Promise<Analysis> {
    const lines: InfoLine[] = [];
    let bestMove: string | null = null;
    const begin = performance.now();
    const finished = waitFor((line) => {
      const info = parseInfo(line);
      if (info) lines[info.multipv - 1] = info;
      const move = parseBestMove(line);
      if (move === undefined) return false;
      bestMove = move;
      return true;
    });
    send(`position fen ${fen}`);
    send("nodes" in limit ? `go nodes ${limit.nodes}` : `go depth ${limit.depth}`);
    await finished;
    return { bestMove, lines: lines.filter(Boolean), ms: performance.now() - begin };
  }

  return { loadMs, analyze, quit: () => worker.terminate() };
}
