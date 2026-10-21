// Test helpers for `fixtures/move-tags.json` and `fixtures/board-tags.json`. Only test files import this module.
import { readFileSync } from "node:fs";

import type { Center, PreviousMove } from "./board-tags";
import type { ClockBucket } from "./clock";
import type { Criticality, ErrorClass, Phase, TimeUse } from "./move-tags";
import type { Eval, Game, Line } from "./types";

type Named = { name: string; note: string };

/** A clock case: the expected tags are absent for a game without clocks. */
export type ClockCase = Named & {
  ply: number;
  spentCs?: number;
  leftCs?: number;
  bucket?: ClockBucket;
};

/** A written game: a clock setting and the mover's clock after each ply. */
export type GameInput = {
  clock?: { initialCs: number; incrementCs: number };
  clocksAfterCs: number[];
  division?: Game["division"];
};

type TagCases = {
  errorClass: (Named & {
    fenBefore: string;
    evalBefore: Eval;
    evalAfter: Eval;
    expected: ErrorClass;
  })[];
  phase: (Named & { division: Game["division"]; ply: number; expected: Phase })[];
  clockReal: (ClockCase & { gameId: string })[];
  clockSynthetic: (ClockCase & GameInput)[];
  moveBudget: (Named & { clock: GameInput["clock"]; budgetCs: number })[];
  criticality: (Named & { fenBefore: string; lines: Line[]; expected?: Criticality })[];
  timeUse: (Named & GameInput & { criticality?: Criticality; expected?: TimeUse })[];
};

type BoardCases = {
  center: (Named & { fen: string; expected: Center })[];
  hangingPieces: (Named & { fen: string; color: "w" | "b"; expected: string[] })[];
  hangsPiece: (Named & { fenAfter: string; expected: boolean })[];
  missedCapture: (Named & {
    fenBefore: string;
    playedUci: string;
    bestUci: string;
    expected: boolean;
  })[];
  splitObvious: (Named & {
    position?: Criticality;
    fenBefore: string;
    bestUci: string;
    previous?: PreviousMove;
    expected?: Criticality;
  })[];
};

const readFixture = (file: string) =>
  JSON.parse(readFileSync(new URL(`../fixtures/${file}`, import.meta.url), "utf8"));

/** The parsed move tag fixtures. */
export const tagCases: TagCases = readFixture("move-tags.json");

/** The parsed board tag fixtures. */
export const boardCases: BoardCases = readFixture("board-tags.json");

/**
 * Builds a game with only the fields the clock and phase tags read.
 *
 * @param input - The clock setting, the clocks after each ply and the division.
 * @returns A game with one move per clock entry, and at least 3 moves.
 */
export function fixtureGame(input: GameInput): Game {
  const plies = Math.max(3, input.clocksAfterCs.length);
  return {
    id: "fixture",
    rated: true,
    speed: "blitz",
    perf: "blitz",
    createdAt: 0,
    status: "resign",
    players: { white: {}, black: {} },
    division: input.division ?? {},
    clock: input.clock,
    moves: Array.from({ length: plies }, (_, ply) => ({
      ply,
      color: ply % 2 === 0 ? "white" : "black",
      san: "",
      uci: "",
      fenBefore: "",
      clockAfterCs: input.clocksAfterCs[ply],
    })),
  };
}
