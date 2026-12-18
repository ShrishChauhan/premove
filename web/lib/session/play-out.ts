// Row G16 (c9 shape E): play a slide's start out against Maia-2 at the user's rating plus 200.
// The pure rules of the step: the move loop, the partner's pick, the scores and the end text
// (plans/c9g-play-it-out-item.md).
import type { components } from "@premove/api-client";
import { type Color, type Line, winChance } from "@premove/chess-core";
import { Chess } from "chess.js";

import type { MaiaConfig } from "@/lib/maia/client";
import type { MoveOdds } from "@/lib/maia/encode";
import { topMoves } from "@/lib/session/human-hint";
import { playUci, sideToMove } from "@/lib/session/position";

/** The user's moves in one play-out, as in the offline gate. */
export const PLAY_OUT_MOVES = 8;
/** The partner plays this many rating points above the user. */
export const PARTNER_GAP = 200;

/** The item's G16 arm and the user's rating, from the server. */
export type PlayOutArm = components["schemas"]["PlayOut"];
/** What the attempt reports about the step. */
export type PlayOutcome = components["schemas"]["PlayOutcome"];

/** One play-out in progress. */
export type PlayOut = {
  /** The position now. */
  fen: string;
  /** The side the user plays: the side to move at the start. */
  user: Color;
  /** Every move so far, both sides, in UCI. */
  moves: string[];
  userMoves: number;
};

/**
 * Starts a play-out.
 *
 * @param fen - The slide start.
 * @returns The state before any move. The user plays the side to move.
 */
export function startPlayOut(fen: string): PlayOut {
  return { fen, user: sideToMove(fen), moves: [], userMoves: 0 };
}

/**
 * Tells whether the play-out has ended.
 *
 * @param state - The play-out now.
 * @returns True when the game is over, or when the partner answered the user's 8th move.
 */
export function playOutOver(state: PlayOut): boolean {
  if (new Chess(state.fen).isGameOver()) return true;
  return state.userMoves >= PLAY_OUT_MOVES && sideToMove(state.fen) === state.user;
}

/**
 * Plays one move for the side to move.
 *
 * @param state - The play-out now.
 * @param uci - The move.
 * @returns The next state, or undefined for an illegal move or a play-out that is over.
 */
export function playMove(state: PlayOut, uci: string): PlayOut | undefined {
  if (playOutOver(state)) return undefined;
  const chess = new Chess(state.fen);
  const byUser = chess.turn() === state.user[0];
  if (!playUci(chess, uci)) return undefined;
  return {
    ...state,
    fen: chess.fen(),
    moves: [...state.moves, uci],
    userMoves: state.userMoves + (byUser ? 1 : 0),
  };
}

/**
 * Picks the partner's move: Maia-2's top move, as the round 2 gate played it.
 *
 * @param odds - Maia-2's move odds for the partner.
 * @returns The likeliest move, ties by move text, or undefined with no odds.
 */
export function partnerMove(odds: readonly MoveOdds[]): string | undefined {
  return topMoves(odds, 1)[0];
}

/**
 * Scores a position for the user.
 *
 * @param fen - The position.
 * @param user - The side the user plays.
 * @param lines - A search in `fen`, best first. Unused when the game is over.
 * @returns The user's win chance from 0 to 100. Mate is 0 or 100, a draw 50. Undefined with
 *   no line in an open position.
 */
export function endWin(fen: string, user: Color, lines: readonly Line[]): number | undefined {
  const chess = new Chess(fen);
  if (chess.isCheckmate()) return sideToMove(fen) === user ? 0 : 100;
  if (chess.isGameOver()) return 50;
  const best = lines[0];
  if (!best) return undefined;
  const white = winChance(best.eval, sideToMove(fen));
  return user === "white" ? white : 100 - white;
}

/**
 * Plays the best line from the start, for the reference end.
 *
 * @param fen - The slide start.
 * @param best - The best line there.
 * @returns The position after up to 16 plies of the line. It stops at an illegal move.
 */
export function referenceFen(fen: string, best: Line): string {
  const chess = new Chess(fen);
  for (const uci of (best.pv ?? [best.uci]).slice(0, 2 * PLAY_OUT_MOVES)) {
    if (!playUci(chess, uci)) break;
  }
  return chess.fen();
}

/** What {@link playOutBlock} checks. */
export type PlayOutBlockInput = {
  /** `NEXT_PUBLIC_PLAY_IT_OUT_ENABLED`. */
  flag: boolean;
  config: MaiaConfig;
  /** The G12 device gate. */
  gate: () => boolean;
  playOut: PlayOutArm;
  /** The item ended with a skip or a drop. */
  skipped: boolean;
};

/**
 * Tells why the step is not offered. Both arms pass the same checks, so `control` marks a
 * user who would have seen it.
 *
 * @param input - The flags, the gate, the arm and how the item ended.
 * @returns The first failed check in order: off, no-model, gate, no-rating, skipped, control.
 *   Undefined offers the step.
 */
export function playOutBlock(input: PlayOutBlockInput): PlayOutcome | undefined {
  if (!input.flag || !input.config.enabled) return "off";
  if (!input.config.modelUrl) return "no-model";
  if (!input.gate()) return "gate";
  if (input.playOut.elo == null) return "no-rating";
  if (input.skipped) return "skipped";
  return input.playOut.arm === "control" ? "control" : undefined;
}

/**
 * Builds the end text. It names no concept, only the two win chances.
 *
 * @param end - The user's win chance at the end of the play-out.
 * @param best - The user's win chance at the end of the best line.
 * @returns The text for the user.
 */
export function playOutText(end: number, best: number): string {
  return `You kept ${Math.round(end)}% win chance. Best play keeps ${Math.round(best)}%.`;
}
