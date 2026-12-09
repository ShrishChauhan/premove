import type { components } from "@premove/api-client";
import { effect, type Eval, keyProbes, pairProbes, type PieceEffect } from "@premove/chess-core";
import { Chess, type Color, type Square } from "chess.js";

import type { Engine, SearchLimit } from "@/lib/engine/pool";
import { nullMoveFen } from "@/lib/session/null-move";

/** The node limit of one probe search. Many probes run per move, so each is small. */
export const PROBE_LIMIT: SearchLimit = { nodes: 20_000 };

/** One probe search and what it showed. */
export type ProbeResult = {
  kind: "base" | "key" | "pair" | "null";
  /** The removed pieces. Empty for the base search and the null move. */
  squares: Square[];
  /** The best eval, from White's view. Undefined when the probe position has no legal move. */
  eval?: Eval;
  /**
   * The owner's loss in win chance without the pieces, or the mover's loss from passing. The
   * owner is the color of the first removed piece.
   */
  effect?: number;
  ms: number;
};

/** Every probe of one position, in run order, and the engine time of all of them. */
export type ProbeRun = { fen: string; results: ProbeResult[]; totalMs: number };

/**
 * Runs the base search, the key-piece probes, the top pairs and the null move (G2c).
 *
 * Searches run one at a time: the worker engine has one listener. The caller starts and ends
 * the engine.
 *
 * @param engine - Any engine, normally from the session pool. Tests pass a fake.
 * @param fen - The position to explain.
 * @returns The results. Only the base search when the position has no legal move.
 */
export async function runProbes(engine: Engine, fen: string): Promise<ProbeRun> {
  const chess = new Chess(fen);
  const mover: Color = chess.turn();
  const results: ProbeResult[] = [];
  const search = async (probeFen: string) => {
    const found = await engine.analyze(probeFen, PROBE_LIMIT, 1);
    return { eval: found.lines[0]?.eval, ms: found.ms };
  };

  const base = await search(fen);
  results.push({ kind: "base", squares: [], ...base });
  if (!base.eval) return done(fen, results);
  const baseEval = base.eval;
  const worth = (probe: Eval | undefined, owner: Color) =>
    probe ? effect(baseEval, probe, owner, mover) : undefined;
  const owner = (square: Square): Color => chess.get(square)?.color ?? mover;

  const keys: PieceEffect[] = [];
  for (const probe of keyProbes(fen)) {
    const [square] = probe.squares;
    if (!square) continue;
    const found = await search(probe.fen);
    const value = worth(found.eval, owner(square));
    results.push({
      kind: "key",
      squares: probe.squares,
      eval: found.eval,
      effect: value,
      ms: found.ms,
    });
    if (value !== undefined) keys.push({ square, effect: value });
  }

  for (const probe of pairProbes(fen, keys)) {
    const found = await search(probe.fen);
    const first = probe.squares[0] ?? "a1";
    results.push({
      kind: "pair",
      squares: probe.squares,
      eval: found.eval,
      effect: worth(found.eval, owner(first)),
      ms: found.ms,
    });
  }

  const passed = nullMoveFen(fen);
  if (passed) {
    const found = await search(passed);
    results.push({
      kind: "null",
      squares: [],
      eval: found.eval,
      effect: worth(found.eval, mover),
      ms: found.ms,
    });
  }
  return done(fen, results);
}

function done(fen: string, results: ProbeResult[]): ProbeRun {
  return { fen, results, totalMs: results.reduce((sum, r) => sum + r.ms, 0) };
}

/** One probe as the coach request carries it. */
export type CoachProbe = components["schemas"]["CoachProbe"];

/**
 * The probe results in the shape of the coach request (G2c2). The base search is left out:
 * the request carries it as `before`.
 *
 * @param run - The output of `runProbes`.
 * @returns One entry per probe, effects rounded to 0.1 points.
 */
export function toCoachProbes(run: ProbeRun): CoachProbe[] {
  return run.results.flatMap((r): CoachProbe[] => {
    if (r.kind === "base") return [];
    const value = r.eval?.kind === "mate" ? { mate: r.eval.mate } : r.eval ? { cp: r.eval.cp } : {};
    const effect = r.effect === undefined ? {} : { effect: Math.round(r.effect * 10) / 10 };
    return [{ kind: r.kind, squares: r.squares, ...value, ...effect }];
  });
}
