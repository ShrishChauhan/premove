// Row G12: the human-optimal hint. Maia-2 at the user's rating proposes, Stockfish confirms
// within 50 cp. Any failure falls back to the engine hint (plans/g12-human-advice.md).
import type { components } from "@premove/api-client";
import { type Eval, INACCURACY_DROP, type Line, moverDrop } from "@premove/chess-core";
import { Chess } from "chess.js";

import { createMaia, type Maia, type MaiaConfig, maiaConfig } from "@/lib/maia/client";
import type { MoveOdds } from "@/lib/maia/encode";
import type { ItemEngine } from "@/lib/session/engine";
import { playUci } from "@/lib/session/position";

/** Maia-2's top moves that may become the hint (H4 card: k = 3). */
export const HUMAN_K = 3;
/** A confirmed move scores at most this far below the best, in centipawns. */
export const MARGIN_CP = 50;
/** A mate scores as this many centipawns, as in H4. */
export const MATE_CP = 100_000;
/** The whole proposal and its searches must finish within this time. */
export const HINT_BUDGET_MS = 3_000;
/** The device benchmark H3 part 3 stores. Nothing writes it yet, so no device passes. */
export const GATE_KEY = "premove-maia-gate";
const GATE_P95_MS = 150;
const GATE_MEM_MB = 600;

/** Why the human arm showed the engine hint. */
export type HintFallback = components["schemas"]["HintFallback"];
/** The move to hint, or why there is none. */
export type HumanHint =
  { status: "ok"; uci: string } | { status: "fallback"; reason: HintFallback };

/**
 * Reads an eval as centipawns for the side to move in `fen`.
 *
 * @param value - An eval from White's view.
 * @param fen - The position whose side to move is the mover.
 * @returns Centipawns for the mover. A mate is 100,000 with its sign.
 */
export function moverCp(value: Eval, fen: string): number {
  const white = fen.split(" ")[1] !== "b";
  const cp = value.kind === "cp" ? value.cp : value.mate > 0 ? MATE_CP : -MATE_CP;
  return white ? cp : -cp;
}

/**
 * Picks Maia-2's likeliest moves.
 *
 * @param odds - Move odds for the side to move.
 * @param k - How many to keep.
 * @returns Up to k moves, likeliest first, ties by move text.
 */
export function topMoves(odds: readonly MoveOdds[], k = HUMAN_K): string[] {
  const order = [...odds].sort((a, b) => b.p - a.p || (a.uci < b.uci ? -1 : 1));
  return order.slice(0, k).map((m) => m.uci);
}

/**
 * Applies the H4 rule. The best score is the item search's, or a candidate's when higher.
 * A candidate is confirmed within 50 cp of it, and when the own-game judge would accept it.
 *
 * @param fen - The item position.
 * @param best - The item search's best line.
 * @param top - Maia-2's top moves, likeliest first.
 * @param after - The eval after each candidate, from White's view.
 * @returns The first confirmed move that is not the engine best, else the engine best when
 *   confirmed, else undefined.
 */
export function chooseHumanMove(
  fen: string,
  best: Line,
  top: readonly string[],
  after: ReadonlyMap<string, Eval>,
): string | undefined {
  const scored = top.flatMap((uci) => {
    const value = after.get(uci);
    return value ? [{ uci, value, cp: moverCp(value, fen) }] : [];
  });
  const bestCp = Math.max(moverCp(best.eval, fen), ...scored.map((s) => s.cp));
  const confirmed = scored
    .filter((s) => s.cp >= bestCp - MARGIN_CP)
    .filter((s) => moverDrop(fen, best.eval, s.value) < INACCURACY_DROP)
    .map((s) => s.uci);
  return confirmed.find((uci) => uci !== best.uci) ?? confirmed.find((uci) => uci === best.uci);
}

/**
 * Tells whether this device passed the H3 phone gates. H3 part 3 stores the benchmark.
 *
 * @param storage - Where the result lives. Undefined outside the browser.
 * @returns True only for a stored result under both budgets.
 */
export function deviceGate(
  storage: Pick<Storage, "getItem"> | undefined = globalThis.localStorage,
): boolean {
  try {
    const raw = storage?.getItem(GATE_KEY);
    if (!raw) return false;
    const { v, p95Ms, memMb } = JSON.parse(raw) as Record<string, unknown>;
    return (
      v === 1 &&
      typeof p95Ms === "number" &&
      typeof memMb === "number" &&
      p95Ms < GATE_P95_MS &&
      memMb < GATE_MEM_MB
    );
  } catch {
    return false;
  }
}

/** What {@link findHumanHint} needs. Tests pass fakes. */
export type HintDeps = {
  config: MaiaConfig;
  gate: () => boolean;
  maia: () => Maia;
  budgetMs: number;
};

let shared: Maia | undefined;

/**
 * Gives the one Maia-2 client of the page. The hint and the G16 play-out share it.
 *
 * @returns The client. It starts its worker on the first call.
 */
export function sharedMaia(): Maia {
  return (shared ??= createMaia(maiaConfig()));
}

function defaultDeps(): HintDeps {
  return {
    config: maiaConfig(),
    gate: () => deviceGate(),
    maia: sharedMaia,
    budgetMs: HINT_BUDGET_MS,
  };
}

/** The item and the session engine. */
export type HintInput = {
  fen: string;
  elo: number | null | undefined;
  best: Line | undefined;
  engine: Pick<ItemEngine, "searchAfter">;
};

// The eval after a move, from White's view. No reply: a mate for the mover, else 0 cp.
async function evalAfter(input: HintInput, uci: string): Promise<Eval> {
  const lines = await input.engine.searchAfter(input.fen, uci);
  if (lines[0]) return lines[0].eval;
  const chess = new Chess(input.fen);
  const white = chess.turn() === "w";
  playUci(chess, uci);
  return chess.isCheckmate() ? { kind: "mate", mate: white ? 1 : -1 } : { kind: "cp", cp: 0 };
}

const fallback = (reason: HintFallback): HumanHint => ({ status: "fallback", reason });

/**
 * Finds the human-optimal hint for an own-game item. It never throws.
 *
 * @param input - The item position, the user's rating, the best line and the engine.
 * @param deps - The build settings, the device gate, Maia-2 and the time budget.
 * @returns The move, or the fallback reason in check order: off, no-model, gate, no-rating,
 *   then slow, failed or none.
 */
export async function findHumanHint(input: HintInput, deps = defaultDeps()): Promise<HumanHint> {
  if (!deps.config.enabled) return fallback("off");
  if (!deps.config.modelUrl) return fallback("no-model");
  if (!deps.gate()) return fallback("gate");
  const { elo, best } = input;
  if (elo == null || !best) return fallback("no-rating");
  const work = async (): Promise<HumanHint> => {
    const result = await deps.maia().predict(input.fen, elo, elo);
    if (result.status !== "ok") return fallback("failed");
    const top = topMoves(result.moves);
    const after = new Map<string, Eval>();
    // One at a time: the session engine runs one search at once.
    for (const uci of top) after.set(uci, await evalAfter(input, uci));
    const uci = chooseHumanMove(input.fen, best, top, after);
    return uci ? { status: "ok", uci } : fallback("none");
  };
  let timer: ReturnType<typeof setTimeout> | undefined;
  const slow = new Promise<HumanHint>((resolve) => {
    timer = setTimeout(() => resolve(fallback("slow")), deps.budgetMs);
  });
  const found = work().catch(() => fallback("failed"));
  return Promise.race([found, slow]).finally(() => clearTimeout(timer));
}
