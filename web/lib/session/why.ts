import { criticality, hangingPieces, type Line, PIECE_VALUES } from "@premove/chess-core";
import { Chess, type Color } from "chess.js";

import type { Threat } from "@/lib/session/null-move";
import { moverView, playUci, seededOrder } from "@/lib/session/position";

/** A reason a move is good. The answer is the first true one in this order. */
export type Fact = "mate" | "promotes" | "material" | "stops-threat";

/** A "why" question: one true fact and two false ones, in seeded order. */
export type WhyCheck = { answer: Fact; choices: Fact[] };

/** Input of `whyCheck`. */
export type WhyInput = {
  fen: string;
  /** The engine's MultiPV lines in the item position, best first. */
  lines: Line[];
  /** The threat before the best move, from `findThreat`. */
  threatBefore?: Threat;
  /** The threat after the best move and the opponent's reply, from `findThreat`. */
  threatAfter?: Threat;
  /** The item's stored solution line. Its first move must be the engine's best move. */
  solution: readonly string[];
  /** Any string, for example the item id. */
  seed: string;
};

// Promotes comes before material: a promotion in the window also raises the material balance.
const FACTS: readonly Fact[] = ["mate", "promotes", "material", "stops-threat"];
/** Plies of a line that count for material and promotion. */
const WINDOW_PLIES = 6;
/** A material gain of this many pawns or more counts. */
const MATERIAL_GAIN = 2;

// The mover's material minus the opponent's, in pawns. Kings are left out.
function balance(chess: Chess, mover: Color): number {
  let total = 0;
  for (const piece of chess.board().flat()) {
    if (!piece || piece.type === "k") continue;
    total += piece.color === mover ? PIECE_VALUES[piece.type] : -PIECE_VALUES[piece.type];
  }
  return total;
}

/**
 * Lists the facts that one engine line shows.
 *
 * @param fen - The item position. Its side to move is the mover.
 * @param line - One engine line.
 * @param threatBefore - The threat in the item position.
 * @param threatAfter - The threat after the line's first two plies.
 * @returns Mate when the eval is a mate for the mover. Material and promotes from the first
 *   `WINDOW_PLIES` plies of the line. Stops-threat when a threat exists before and not after.
 */
export function lineFacts(
  fen: string,
  line: Line,
  threatBefore?: Threat,
  threatAfter?: Threat,
): Set<Fact> {
  const facts = new Set<Fact>();
  const value = moverView(line.eval, fen);
  if (value.kind === "mate" && value.mate > 0) facts.add("mate");
  const chess = new Chess(fen);
  const mover = chess.turn();
  const start = balance(chess, mover);
  for (const uci of (line.pv ?? [line.uci]).slice(0, WINDOW_PLIES)) {
    const move = playUci(chess, uci);
    if (!move) break;
    if (move.color === mover && move.isPromotion()) facts.add("promotes");
  }
  if (balance(chess, mover) - start >= MATERIAL_GAIN) facts.add("material");
  if (threatBefore && !threatAfter) facts.add("stops-threat");
  return facts;
}

/**
 * Lists every fact true anywhere in the position, so none of them shows as a false choice.
 *
 * @param fen - The item position.
 * @param lines - All engine lines in the position.
 * @param threatBefore - The threat in the item position.
 * @param solution - The item's stored solution line. Its facts count too.
 * @returns The facts of all lines, plus material for a hanging opponent piece, promotes for a
 *   legal promotion, mate for a move that mates at once, and stops-threat when a threat exists.
 */
export function positionFacts(
  fen: string,
  lines: Line[],
  threatBefore?: Threat,
  solution: readonly string[] = [],
): Set<Fact> {
  const facts = new Set<Fact>();
  const stored: Line = { uci: solution[0] ?? "", eval: { kind: "cp", cp: 0 }, pv: [...solution] };
  for (const line of [...lines, stored]) for (const fact of lineFacts(fen, line)) facts.add(fact);
  const chess = new Chess(fen);
  const opponent = chess.turn() === "w" ? "b" : "w";
  if (hangingPieces(fen, opponent).length > 0) facts.add("material");
  const moves = chess.moves({ verbose: true });
  if (moves.some((m) => m.isPromotion())) facts.add("promotes");
  if (moves.some((m) => matesAtOnce(fen, m.lan))) facts.add("mate");
  if (threatBefore) facts.add("stops-threat");
  return facts;
}

// The board after `uci` is checkmate. A rules check, with no engine.
function matesAtOnce(fen: string, uci: string): boolean {
  const chess = new Chess(fen);
  return playUci(chess, uci) !== undefined && chess.isCheckmate();
}

// The second key of the answer. Mate needs the line itself to reach checkmate on the board.
function certified(fen: string, line: Line, fact: Fact): boolean {
  if (fact !== "mate") return true;
  const chess = new Chess(fen);
  return (line.pv ?? [line.uci]).every((uci) => playUci(chess, uci)) && chess.isCheckmate();
}

/**
 * Builds the "why" question: before the answer (row G4) or after a correct first move (D5).
 *
 * The answer needs two keys: the engine's best line shows it, and the stored solution starts
 * with the engine's best move. A mate must also replay to checkmate. Each false choice shows in
 * no engine line, not in the stored line, and not on the board.
 *
 * @param input - The position, its lines, both threats, the stored solution and the seed.
 * @returns The question, or undefined when the position is not critical, the engine and the
 *   stored solution disagree, the best line shows no certified fact, or fewer than 2 facts
 *   are false for the whole position.
 */
export function whyCheck(input: WhyInput): WhyCheck | undefined {
  const { fen, lines, threatBefore, threatAfter, solution, seed } = input;
  // Obvious positions are a subset of critical ones, so this test covers both.
  const first = lines[0];
  if (!first || criticality(fen, lines) !== "critical") return undefined;
  if (first.uci !== solution[0]) return undefined;
  const best = lineFacts(fen, first, threatBefore, threatAfter);
  const answer = FACTS.find((f) => best.has(f) && certified(fen, first, f));
  if (!answer) return undefined;
  const known = positionFacts(fen, lines, threatBefore, solution);
  const distractors = FACTS.filter((f) => !known.has(f) && f !== answer).slice(0, 2);
  if (distractors.length < 2) return undefined;
  return { answer, choices: seededOrder([answer, ...distractors], seed) };
}
