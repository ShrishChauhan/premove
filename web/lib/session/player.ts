import type { components } from "@premove/api-client";
import { criticality, type Eval, type Line, moverDrop } from "@premove/chess-core";
import { Chess } from "chess.js";

import { blunderChoices, type Choice } from "@/lib/session/choices";
import { hint1, hint2, hint3, hintSquares, humanHint3 } from "@/lib/session/hints";
import type { HumanHint } from "@/lib/session/human-hint";
import type { PlayOutcome } from "@/lib/session/play-out";
import { isOwnGameCorrect, ownGameScore } from "@/lib/session/judge";
import { playPuzzleMove, type PuzzleState, startPuzzle } from "@/lib/session/line";
import type { Threat } from "@/lib/session/null-move";
import { playUci, sideToMove, toFen } from "@/lib/session/position";
import type { Fact, WhyCheck } from "@/lib/session/why";

type TodayItem = components["schemas"]["TodayItem"];
/** How sure the user was of the first try (design row D20). */
export type Confidence = components["schemas"]["Confidence"];
/** The why check result sent with the attempt (row G4). */
export type WhySent = components["schemas"]["WhySent"];
/** Row G12: the hint source sent with the attempt. */
export type HumanHintSent = components["schemas"]["HumanHintSent"];
/** Row G16: the play-it-out report sent with the attempt. */
export type PlayItOutSent = components["schemas"]["PlayItOutSent"];

/** The item search: MultiPV lines in the item position, best first. */
export type ItemSearch = {
  lines: Line[];
  /** The threat in the item position, when it was already searched. */
  threat?: Threat;
};

/** How the item is played: a stored puzzle line, an own-game move, or a which-blunder pick. */
export type Mode = "puzzle" | "own" | "pick";

/** Where the item is. Only actions that fit the phase change the state. */
export type Phase =
  | { name: "loading" }
  | { name: "move" }
  | { name: "threat-pending" }
  | { name: "checking"; uci: string }
  | {
      name: "refutation";
      fen: string;
      pv: string[];
      /** Design row D3: the predict arm waits for the user's reply before the line. */
      ask: boolean;
      /** Whether that reply was the engine's first move. Unset until it is answered. */
      found?: boolean;
    }
  | { name: "choose"; choices: Choice[]; wrong: string[] }
  | { name: "why-pending" }
  | { name: "why"; check: WhyCheck }
  /** Row G4: both arms build the why check before the first try. The on arm asks it. */
  | { name: "reason-pending" }
  | { name: "reason"; check: WhyCheck }
  /** Design row D11: the game move shows as a ghost after a correct own-game solve. */
  | { name: "ghost" }
  /** c9 PR D: the game move line and the engine line, after the answer. */
  | { name: "futures"; played: string }
  /** Row G16: the play-it-out offer and game, after the two futures. */
  | { name: "play-out" }
  | { name: "done" };

/** One item in play. */
export type PlayerState = {
  item: TodayItem;
  phase: Phase;
  mode: Mode;
  /** The item position. */
  startFen: string;
  /** The position the user moves in now. */
  fen: string;
  /** The item search lines. */
  lines: Line[];
  /** The move to find in `fen`. Hints 2 and 3 point at it. */
  target?: string;
  /** c9 PR A: the graded score of the move that solved an own-game item. */
  moveScore?: number;
  /** The line shown by hint 3. It starts with `target`. */
  targetPv: string[];
  puzzle?: PuzzleState;
  /** The opponent's last reply in a puzzle, in SAN. */
  lastReply?: string;
  /** The threat search result and the position it belongs to. */
  threat?: { fen: string; threat?: Threat };
  wrongTries: number;
  /** The hint ladder step reached: 1 coach question, 2 marked squares, 3 the move. */
  hintsUsed: number;
  /** `wrongTries` when step 2 appeared. Step 3 needs one more wrong try. */
  stepTries: number;
  /** Refutations shown after wrong moves. */
  refutations: number;
  /** Punishments the user found before the refutation, predict arm only. */
  punishmentsFound: number;
  skipped: boolean;
  dropped: boolean;
  /** The move that solved an own-game item. The ghost phase shows it beside the game move. */
  played?: string;
  /**
   * D20 sure arm only: how sure the first try is. Null until the user taps a button (D20b).
   * Unset in the plain arm.
   */
  confidence?: Confidence | null;
  /** Row G4: the check built before the first try, and the on-arm pick. */
  reason?: { check: WhyCheck; picked?: Fact };
  /** Row G12, human arm: the human hint search result, once it arrives. */
  human?: HumanHint;
  /** Row G12: the hint source, fixed when the first hint step appears. */
  hintSource?: HumanHintSent;
  /** Row G12: the human move the whole ladder points at, when the source is human. */
  hintMove?: string;
  /** c9 PR D: the user's game move, set only with the two-futures flag on. */
  gameMove?: string;
  /**
   * Row G16: set only on items with `play_out`. Why the step is not offered after an answer
   * (undefined offers it) and after a skip, then what the step reported.
   */
  playOut?: { answered?: PlayOutcome; skipped: PlayOutcome; sent?: PlayItOutSent };
};

/** Everything that can happen to an item: user input and engine answers. */
export type PlayerAction =
  | { type: "searched"; search: ItemSearch }
  | { type: "threat-searched"; threat?: Threat }
  | { type: "move"; uci: string }
  | { type: "after-searched"; fen: string; uci: string; lines: Line[] }
  | { type: "retry" }
  /** The user's guess at the punishment. No move means "Show it". */
  | { type: "punish"; uci?: string }
  | { type: "hint" }
  | { type: "skip" }
  | { type: "pick"; uci: string }
  | { type: "why-ready"; check?: WhyCheck }
  | { type: "answer"; fact: Fact }
  | { type: "next" }
  /** D20: "Play, sure" or "Play, guessing", before the first try. A second tap clears it. */
  | { type: "confidence"; value: Confidence }
  /** Row G12: the human hint search result. Taken in any phase, once. */
  | { type: "human-hint"; hint: HumanHint }
  /** Row G16: the play-it-out step ended: declined, failed or done. */
  | { type: "played-out"; sent: PlayItOutSent };

/** The result fields of an attempt. The caller adds `item_id` and `time_ms`. */
export type AttemptResult = {
  correct: boolean;
  hints_used: number;
  skipped: boolean;
  /** True for a which-blunder item that no longer works. */
  dropped: boolean;
  refutations: number;
  punishments_found: number;
  /** Set in the D20 sure arm only, after a tap. */
  confidence?: Confidence;
  /** Row G4: set when a why check was built before the first try. */
  why_check?: WhySent;
  /** Row G12: set on own-game items with a hint arm. */
  human_hint?: HumanHintSent;
  /** c9 PR A: set on an own-game solve. The server stores it only with its flag on. */
  score?: number;
  /** Row G16: set on every attempt of an item with `play_out`. */
  play_it_out?: PlayItOutSent;
};

const MAX_HINTS = 3;
const DONE: Phase = { name: "done" };

/**
 * Starts an item. It waits in `loading` for the item search.
 *
 * @param item - The item from today's session.
 * @param howSure - True in the D20 sure arm. Which-blunder picks get no confidence.
 * @param futures - True with the two-futures flag on. Items with a game move end in `futures`.
 * @param playOutBlock - Row G16: why the step is not offered, given a skip. Read once here.
 * @returns The state before any move.
 */
export function initPlayer(
  item: TodayItem,
  howSure = false,
  futures = false,
  playOutBlock?: (skipped: boolean) => PlayOutcome | undefined,
): PlayerState {
  const fen = toFen(item.epd);
  const mode: Mode =
    item.kind === "puzzle" ? "puzzle" : item.kind === "which_blunder" ? "pick" : "own";
  return {
    item,
    phase: { name: "loading" },
    mode,
    startFen: fen,
    fen,
    lines: [],
    targetPv: [],
    wrongTries: 0,
    hintsUsed: 0,
    stepTries: 0,
    refutations: 0,
    punishmentsFound: 0,
    skipped: false,
    dropped: false,
    ...(howSure && mode !== "pick" && { confidence: null }),
    ...(futures && { gameMove: gameMove(item) }),
    ...(item.play_out &&
      playOutBlock && {
        playOut: { answered: playOutBlock(false), skipped: playOutBlock(true) ?? "skipped" },
      }),
  };
}

// c9 PR D: the user's game move. Only which-blunder items and ghost-arm items carry it.
function gameMove(item: TodayItem): string | undefined {
  if (item.kind === "which_blunder") return item.solution_uci[0];
  return item.ghost?.uci;
}

// The end of an answered item: the two futures when there is a game move, else afterFutures.
function end(state: PlayerState): PlayerState {
  const played = state.gameMove;
  return played ? { ...state, phase: { name: "futures", played } } : afterFutures(state);
}

// G16: an answered item with the step open offers it last.
function afterFutures(state: PlayerState): PlayerState {
  const offer = state.playOut && !state.skipped && state.playOut.answered === undefined;
  return { ...state, phase: offer ? { name: "play-out" } : DONE };
}

// The line for hint 3: the search line that starts with the target, else the target alone.
function lineFor(lines: Line[], target: string): string[] {
  const match = lines.find((l) => l.uci === target);
  return match ? (match.pv ?? [match.uci]) : [target];
}

function ownTarget(state: PlayerState, target: string | undefined): PlayerState {
  if (!target) return { ...state, skipped: true, dropped: true, phase: DONE };
  const targetPv = lineFor(state.lines, target);
  return { ...state, mode: "own", target, targetPv, phase: { name: "move" } };
}

function onSearched(state: PlayerState, search: ItemSearch): PlayerState {
  const { item } = state;
  const lines = search.lines;
  const threat = search.threat ? { fen: state.fen, threat: search.threat } : undefined;
  const base = { ...state, lines, threat };
  if (state.mode === "own") return ownTarget(base, item.solution_uci[0] ?? lines[0]?.uci);
  if (state.mode === "puzzle") {
    const puzzle = startPuzzle(item.epd, item.solution_uci);
    return { ...base, puzzle, ...puzzleTarget(puzzle), phase: { name: "move" } };
  }
  const played = item.solution_uci[0] ?? "";
  const result = blunderChoices(state.fen, played, lines, item.item_id, item.role);
  if (result.drop) return { ...base, skipped: true, dropped: true, phase: DONE };
  // Rule 7: a close item with one choice plays as "find the better move".
  if (result.choices.length < 2) return ownTarget(base, lines[0]?.uci);
  return { ...base, phase: { name: "choose", choices: result.choices, wrong: [] } };
}

function puzzleTarget(puzzle: PuzzleState) {
  const rest = puzzle.solution.slice(puzzle.index);
  return { fen: puzzle.fen, target: rest[0], targetPv: [...rest] };
}

// D11: a correct own-game solve shows the game move as a ghost when the item has one.
function finish(state: PlayerState): PlayerState {
  const ghost =
    state.mode === "own" &&
    state.item.ghost != null &&
    state.played !== undefined &&
    attemptResult(state).correct;
  return ghost ? { ...state, phase: { name: "ghost" } } : end(state);
}

// G4: an item with an arm builds the why check at the start, before the board takes moves.
function withReason(state: PlayerState): PlayerState {
  const ask = state.item.why_arm != null && state.phase.name === "move" && state.mode !== "pick";
  return ask ? { ...state, phase: { name: "reason-pending" } } : state;
}

function onReasonReady(state: PlayerState, check: WhyCheck | undefined): PlayerState {
  const move: Phase = { name: "move" };
  if (!check) return { ...state, phase: move };
  if (state.item.why_arm === "on")
    return { ...state, reason: { check }, phase: { name: "reason", check } };
  return { ...state, reason: { check }, phase: move };
}

// The item ends solved with `played`. A correct critical solve goes to the why check first,
// unless the G4 check already asked before the first try.
function solve(state: PlayerState, played?: string): PlayerState {
  const why =
    state.mode !== "pick" &&
    state.reason?.picked === undefined &&
    attemptResult(state).correct &&
    criticality(state.startFen, state.lines) === "critical";
  const next = { ...state, played };
  return why ? { ...next, phase: { name: "why-pending" } } : finish(next);
}

function onMove(state: PlayerState, uci: string): PlayerState {
  if (!playUci(new Chess(state.fen), uci)) return state;
  if (state.mode === "puzzle" && state.puzzle) {
    const step = playPuzzleMove(state.puzzle, uci);
    if (step.result === "solved") return solve(state);
    if (step.result === "correct") {
      const puzzle = step.state;
      const next = { ...state, puzzle, ...puzzleTarget(puzzle), lastReply: step.reply };
      // Hint 1 carries to the new position, so it waits for that position's threat search.
      return needsThreat(next, next.hintsUsed)
        ? { ...next, phase: { name: "threat-pending" } }
        : next;
    }
  } else if (uci === state.target) {
    return solve({ ...state, moveScore: 1 }, uci);
  }
  return { ...state, phase: { name: "checking", uci } };
}

function wrongMove(state: PlayerState, fen: string, lines: Line[]): PlayerState {
  const best = lines[0];
  const pv = best ? (best.pv ?? [best.uci]) : [];
  // Rule 11: on the close item, a wrong move counts as one hint.
  const close = state.item.role === "close";
  let hintsUsed = close ? Math.min(MAX_HINTS, state.hintsUsed + 1) : state.hintsUsed;
  const wrongTries = state.wrongTries + 1;
  // D20: a sure first miss asks the coach question, hint step 1, before the next try.
  const sureMiss = state.confidence === "sure" && state.wrongTries === 0;
  if (sureMiss) hintsUsed = Math.max(1, hintsUsed);
  // A wrong move that reaches step 2 starts the step 3 lock again.
  const stepTries = hintsUsed === 2 && state.hintsUsed !== 2 ? wrongTries : state.stepTries;
  // D3: the predict arm asks for the opponent's best reply before the line shows.
  const ask = state.mode === "own" && state.item.punish_arm === "predict" && pv.length > 0;
  const refutations = state.refutations + 1;
  const phase: Phase = { name: "refutation", fen, pv, ask };
  return { ...state, wrongTries, hintsUsed, stepTries, refutations, phase };
}

function onAfterSearched(state: PlayerState, uci: string, lines: Line[]): PlayerState {
  const chess = new Chess(state.fen);
  playUci(chess, uci);
  const fen = chess.fen();
  // Rule 10: no engine line means no legal reply. Mate is correct, stalemate is 0 cp.
  if (lines.length === 0 && chess.isCheckmate()) return solve({ ...state, moveScore: 1 }, uci);
  if (state.mode === "puzzle") return wrongMove(state, fen, lines);
  const after: Eval = lines[0]?.eval ?? { kind: "cp", cp: 0 };
  const best = state.lines[0];
  const target = state.target ?? "";
  if (best && isOwnGameCorrect(state.fen, uci, target, best, after) === "correct") {
    return solve(
      { ...state, moveScore: ownGameScore(moverDrop(state.fen, best.eval, after)) },
      uci,
    );
  }
  return wrongMove(state, fen, lines);
}

// Hint 1 waits for the threat search in the current position.
function needsThreat(state: PlayerState, hintsUsed: number): boolean {
  return hintsUsed === 1 && state.threat?.fen !== state.fen;
}

/**
 * Tells whether step 3, the move, waits for a try. It unlocks after one wrong try made
 * after step 2 appeared.
 *
 * @param state - The item now.
 * @returns True at step 2 before that try.
 */
export function moveLocked(state: PlayerState): boolean {
  return state.hintsUsed === 2 && state.wrongTries <= state.stepTries;
}

function onHint(state: PlayerState): PlayerState {
  if (state.hintsUsed >= MAX_HINTS || moveLocked(state)) return state;
  const hintsUsed = state.hintsUsed + 1;
  if (needsThreat(state, hintsUsed)) return { ...state, phase: { name: "threat-pending" } };
  const stepTries = hintsUsed === 2 ? state.wrongTries : state.stepTries;
  return { ...state, hintsUsed, stepTries };
}

/**
 * Tells whether the D20 toggle is open: sure arm, move phase, at the start, no try yet.
 *
 * @param state - The item now.
 * @returns True while "Play, sure" and "Play, guessing" can change.
 */
export function canSetConfidence(state: PlayerState): boolean {
  return (
    state.confidence !== undefined &&
    state.phase.name === "move" &&
    state.wrongTries === 0 &&
    state.fen === state.startFen
  );
}

type Choose = Extract<Phase, { name: "choose" }>;

function onPick(state: PlayerState, phase: Choose, uci: string): PlayerState {
  if (!phase.choices.some((c) => c.uci === uci) || phase.wrong.includes(uci)) return state;
  if (uci === state.item.solution_uci[0]) return solve(state);
  const wrong = [...phase.wrong, uci];
  return { ...state, wrongTries: state.wrongTries + 1, phase: { ...phase, wrong } };
}

/**
 * Plays one action on an item. Actions that do not fit the phase return the same state, so a
 * late engine answer changes nothing.
 *
 * @param state - The item now.
 * @param action - User input or an engine answer.
 * @returns The next state.
 */
export function playerReducer(state: PlayerState, action: PlayerAction): PlayerState {
  if (action.type === "human-hint") return state.human ? state : { ...state, human: action.hint };
  return withHintSource(state, step(state, action));
}

// Row G12: the first hint step fixes the source for the whole ladder. The human arm uses the
// human move only when it is ready then. A late answer keeps the engine hint.
function withHintSource(prev: PlayerState, next: PlayerState): PlayerState {
  const arm = next.item.hint_arm;
  if (!arm || next.mode !== "own" || prev.hintsUsed > 0 || next.hintsUsed === 0) return next;
  if (arm === "engine") return { ...next, hintSource: { source: "engine", fallback: null } };
  const human = next.human ?? { status: "fallback", reason: "slow" };
  if (human.status === "ok") {
    return { ...next, hintMove: human.uci, hintSource: { source: "human", fallback: null } };
  }
  return { ...next, hintSource: { source: "engine", fallback: human.reason } };
}

function step(state: PlayerState, action: PlayerAction): PlayerState {
  const { phase } = state;
  if (action.type === "confidence") {
    if (!canSetConfidence(state)) return state;
    return { ...state, confidence: state.confidence === action.value ? null : action.value };
  }
  if (action.type === "skip") {
    const open = ["move", "threat-pending", "checking", "refutation", "choose"];
    if (state.item.role === "close" || !open.includes(phase.name)) return state;
    return { ...state, skipped: true, phase: DONE };
  }
  switch (phase.name) {
    case "loading":
      return action.type === "searched" ? withReason(onSearched(state, action.search)) : state;
    case "reason-pending":
      return action.type === "why-ready" ? onReasonReady(state, action.check) : state;
    case "reason": {
      if (action.type !== "answer" || !phase.check.choices.includes(action.fact)) return state;
      const reason = { check: phase.check, picked: action.fact };
      return { ...state, reason, phase: { name: "move" } };
    }
    case "move":
      if (action.type === "move") return onMove(state, action.uci);
      return action.type === "hint" ? onHint(state) : state;
    case "threat-pending": {
      if (action.type !== "threat-searched") return state;
      const threat = { fen: state.fen, threat: action.threat };
      return { ...state, threat, hintsUsed: Math.max(1, state.hintsUsed), phase: { name: "move" } };
    }
    case "checking": {
      if (action.type !== "after-searched") return state;
      if (action.fen !== state.fen || action.uci !== phase.uci) return state;
      return onAfterSearched(state, action.uci, action.lines);
    }
    case "refutation": {
      if (action.type === "punish" && phase.ask) {
        const found = action.uci !== undefined && action.uci === phase.pv[0];
        const punishmentsFound = state.punishmentsFound + (found ? 1 : 0);
        return { ...state, punishmentsFound, phase: { ...phase, ask: false, found } };
      }
      if (action.type !== "retry" || phase.ask) return state;
      const next: Phase = needsThreat(state, state.hintsUsed)
        ? { name: "threat-pending" }
        : { name: "move" };
      return { ...state, phase: next };
    }
    case "choose":
      return action.type === "pick" ? onPick(state, phase, action.uci) : state;
    case "why-pending":
      if (action.type !== "why-ready") return state;
      return action.check
        ? { ...state, phase: { name: "why", check: action.check } }
        : finish(state);
    case "why":
      return action.type === "answer" ? finish(state) : state;
    case "ghost":
      return action.type === "next" ? end(state) : state;
    case "futures":
      return action.type === "next" ? afterFutures(state) : state;
    case "play-out": {
      if (action.type !== "played-out" || !state.playOut) return state;
      return { ...state, playOut: { ...state.playOut, sent: action.sent }, phase: DONE };
    }
    case "done":
      return state;
  }
}

// The board waits for a move, or the engine works on one. The item is unsolved in all of these.
const FINDING = ["move", "threat-pending", "checking"];
// The hint stays out of threat-pending: hint 1 asks another question once the search ends.
const HINTING = ["move", "checking"];
// The board shows the item position, but another line asks the question or none is ready.
const WAITING = ["loading", "reason-pending", "reason", "choose"];

/**
 * Tells whether the user still looks for the move on the current position.
 *
 * @param state - The item now.
 * @returns False on the refutation, on a solved item and before the item is ready.
 */
export function isFinding(state: PlayerState): boolean {
  return FINDING.includes(state.phase.name);
}

/**
 * Builds the line that says whose move it is and what to do.
 *
 * The task is the same for every item kind. A kind splits forcing from quiet best moves, so
 * a line per kind would give a hint. After a G4 pick, the answer line gives the task.
 *
 * @param state - The item now.
 * @returns The line, or undefined on a solved item and on steps with their own heading.
 */
export function instructionText(state: PlayerState): string | undefined {
  const { name } = state.phase;
  const side = sideToMove(state.fen) === "white" ? "White to move." : "Black to move.";
  if (WAITING.includes(name)) return side;
  if (!isFinding(state)) return undefined;
  return state.reason?.picked ? side : `${side} Find the best move.`;
}

/**
 * Builds the hint text for the hints used so far.
 *
 * @param state - The item now.
 * @returns Hint 1, 2 or 3 for the current position. Undefined before any hint, and on steps
 *   with another task, such as the refutation.
 */
export function hintText(state: PlayerState): string | undefined {
  const { fen, hintsUsed, hintMove } = state;
  const target = hintMove ?? state.target;
  if (!target || hintsUsed === 0 || !HINTING.includes(state.phase.name)) return undefined;
  if (hintsUsed === 1) return hint1(fen, target, threatHere(state));
  if (hintsUsed === 2) return hint2(fen, target, threatHere(state));
  return hintMove ? humanHint3(fen, hintMove) : hint3(fen, state.targetPv);
}

/**
 * Picks the squares the board marks for the hint step reached.
 *
 * @param state - The item now.
 * @returns The marked squares, empty before step 2 and whenever `hintText` is hidden.
 */
export function markedSquares(state: PlayerState): string[] {
  const target = state.hintMove ?? state.target;
  if (!HINTING.includes(state.phase.name)) return [];
  return target ? hintSquares(target, state.hintsUsed, threatHere(state)) : [];
}

// The threat search result, only when it belongs to the current position.
function threatHere(state: PlayerState): Threat | undefined {
  return state.threat?.fen === state.fen ? state.threat.threat : undefined;
}

/**
 * Reads the attempt result fields.
 *
 * @param state - The item, normally in `done`.
 * @returns `correct` only with no wrong try, no hint and no skip, as the API requires.
 */
export function attemptResult(state: PlayerState): AttemptResult {
  const { wrongTries, hintsUsed, skipped, dropped, refutations, punishmentsFound } = state;
  const correct = wrongTries === 0 && hintsUsed === 0 && !skipped;
  return {
    correct,
    hints_used: hintsUsed,
    skipped,
    dropped,
    refutations,
    punishments_found: punishmentsFound,
    ...(state.confidence && { confidence: state.confidence }),
    ...(state.reason && { why_check: whySent(state.reason) }),
    ...(state.item.hint_arm &&
      state.mode === "own" && {
        human_hint: state.hintSource ?? { source: null, fallback: null },
      }),
    ...(correct &&
      state.mode === "own" &&
      state.moveScore !== undefined && { score: state.moveScore }),
    ...(state.playOut && { play_it_out: playItOut(state.playOut, skipped) }),
  };
}

// G16: the step's own report, else why it was not offered.
function playItOut(playOut: NonNullable<PlayerState["playOut"]>, skipped: boolean): PlayItOutSent {
  if (playOut.sent) return playOut.sent;
  const outcome = skipped ? playOut.skipped : (playOut.answered ?? "failed");
  return { outcome, moves: 0 };
}

function whySent({ check, picked }: NonNullable<PlayerState["reason"]>): WhySent {
  if (picked === undefined) return "unpicked";
  return picked === check.answer ? "right" : "wrong";
}
