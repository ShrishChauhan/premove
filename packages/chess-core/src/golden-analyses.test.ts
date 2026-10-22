// Writes fixtures/golden-analyses.json for the golden report. Runs only with GOLDEN_ANALYZE=1:
// GOLDEN_ANALYZE=1 npx vitest run golden-analyses
// It follows analyzeMove in web/lib/engine/pool.ts, one pass at 50,000 nodes.
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

import { Chess } from "chess.js";
import { describe, it } from "vitest";

import { analysisJobs } from "./analysis-jobs";
import { parseGames } from "./parse";
import { userColor } from "./players";
import type { AnalyzedMove } from "./report-facts";
import type { Eval, Line } from "./types";

const USER = "thibault";
const NODES = 50_000;
const ENGINE = new URL(
  "../../../node_modules/stockfish/bin/stockfish-19-lite-single.js",
  import.meta.url,
);
const fixture = (name: string) => new URL(`../fixtures/${name}`, import.meta.url);

// A UCI engine on stdin and stdout. Each call waits for the line that ends with `until`.
function startEngine() {
  const child = spawn(process.execPath, [fileURLToPath(ENGINE)]);
  const lines = createInterface({ input: child.stdout });
  let waiting: { until: string; seen: string[]; done: (seen: string[]) => void } | undefined;
  lines.on("line", (line) => {
    if (!waiting) return;
    waiting.seen.push(line);
    if (line.startsWith(waiting.until)) {
      const { seen, done } = waiting;
      waiting = undefined;
      done(seen);
    }
  });
  const send = (command: string, until: string) =>
    new Promise<string[]>((done) => {
      waiting = { until, seen: [], done };
      child.stdin.write(`${command}\n`);
    });
  return { send, quit: () => child.kill() };
}

type Engine = ReturnType<typeof startEngine>;

// Scores come from the side to move. The report stores evals from White's view. The last info
// line of each MultiPV wins, bounds included, as in web/lib/engine/worker-engine.ts.
async function search(engine: Engine, fen: string, multiPv: number): Promise<Line[]> {
  await engine.send("ucinewgame\nisready", "readyok");
  await engine.send(`setoption name MultiPV value ${multiPv}\nisready`, "readyok");
  const seen = await engine.send(`position fen ${fen}\ngo nodes ${NODES}`, "bestmove");
  const sign = fen.split(" ")[1] === "b" ? -1 : 1;
  const lines = new Map<number, Line>();
  for (const line of seen) {
    const m = /multipv (\d+) score (cp|mate) (-?\d+).* pv (\S+)/.exec(line);
    if (!m) continue;
    // `|| 0` turns -0 into 0, as toWhiteEval in web/lib/engine/uci.ts does.
    const value = sign * Number(m[3]) || 0;
    const evaluation: Eval =
      m[2] === "cp" ? { kind: "cp", cp: value } : { kind: "mate", mate: value };
    lines.set(Number(m[1]), { uci: m[4]!, eval: evaluation });
  }
  return [...lines.keys()].sort().map((k) => lines.get(k)!);
}

// The engine sends no line for a position without legal moves. Mate stores mate 0, as Lichess does.
const endEval = (fen: string): Eval =>
  new Chess(fen).isCheckmate() ? { kind: "mate", mate: 0 } : { kind: "cp", cp: 0 };

describe.skipIf(!process.env.GOLDEN_ANALYZE)("golden analyses", () => {
  it("writes fixtures/golden-analyses.json", { timeout: 3_600_000 }, async () => {
    const { games } = parseGames(readFileSync(fixture("lichess-50.ndjson"), "utf8"));
    const engine = startEngine();
    await engine.send("uci", "uciok");
    const analyses: AnalyzedMove[] = [];
    for (const game of games) {
      const color = userColor(game, USER);
      if (!color) continue;
      for (const j of analysisJobs(game, color)) {
        const base = { gameId: j.gameId, ply: j.ply };
        if (j.lichess) {
          analyses.push({
            ...base,
            source: "lichess",
            evalBefore: j.lichess.before,
            evalAfter: j.lichess.after,
          });
          continue;
        }
        const lines = await search(engine, j.fenBefore, 2);
        const played = lines.find((l) => l.uci === j.uci);
        const evalAfter = played
          ? played.eval
          : ((await search(engine, j.fenAfter, 1))[0]?.eval ?? endEval(j.fenAfter));
        analyses.push({
          ...base,
          source: "engine",
          evalBefore: lines[0]!.eval,
          evalAfter,
          lines,
          pass: "full",
        });
      }
    }
    engine.quit();
    const about = `Analyses of ${USER}'s moves in lichess-50.ndjson for the golden report (C6a). Lichess evals where the export has them, else stockfish 19.0.1 lite single, MultiPV 2, ${NODES} nodes, ucinewgame before each search.`;
    const body = analyses.map((a) => `    ${JSON.stringify(a)}`).join(",\n");
    writeFileSync(
      fixture("golden-analyses.json"),
      `{\n  "about": ${JSON.stringify(about)},\n  "analyses": [\n${body}\n  ]\n}\n`,
    );
  });
});
