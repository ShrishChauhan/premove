import type { components } from "@premove/api-client";
import type { Eval, Line } from "@premove/chess-core";
import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import type { PlayOutcome } from "@/lib/session/play-out";
import {
  attemptResult,
  canSetConfidence,
  hintText,
  initPlayer,
  markedSquares,
  moveLocked,
  type PlayerAction,
  playerReducer,
  type PlayerState,
} from "@/lib/session/player";

type TodayItem = components["schemas"]["TodayItem"];

const cp = (value: number): Eval => ({ kind: "cp", cp: value });
const mate = (value: number): Eval => ({ kind: "mate", mate: value });
const line = (value: Eval, pv: string[]): Line => ({ uci: pv[0] ?? "", eval: value, pv });
const THREAT = { uci: "d8d1", san: "Rd1#", mate: true };

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -";
const START_FEN = new Chess().fen();
// e4 and d4 are close, so the position is not critical.
const START_LINES = [line(cp(30), ["e2e4", "e7e5"]), line(cp(25), ["d2d4", "d7d5"])];
// Ra8 mates. Any other move is far worse, so the position is critical.
const BACK_RANK = "6k1/R4ppp/8/8/8/8/5PPP/6K1 w - -";
const BACK_RANK_LINES = [line(mate(1), ["a7a8"]), line(cp(0), ["h2h3"])];
// Rxd8+ takes a hanging queen: a forcing best move.
const HANGING_QUEEN = "3q2k1/5p1p/6p1/8/8/8/5PPP/3R2K1 w - -";
// Qc8 mates. Qc7 stalemates.
const STALEMATE = "k7/8/1K6/2Q5/8/8/8/8 w - -";
// 1. Re8+ Rxe8 2. Rxe8#.
const PUZZLE = "3r2k1/5ppp/8/8/8/8/4RPPP/4R1K1 w - -";
const PUZZLE_LINE = ["e2e8", "d8e8", "e1e8"];

let n = 0;
function item(fields: Partial<TodayItem>): TodayItem {
  n += 1;
  return {
    item_id: `00000000-0000-0000-0000-${String(n).padStart(12, "0")}`,
    epd: START,
    kind: "better_move",
    role: "core",
    rating: null,
    solution_uci: ["e2e4"],
    source: "user_game",
    themes: [],
    concepts: [],
    ...fields,
  };
}

const run = (state: PlayerState, ...actions: PlayerAction[]): PlayerState =>
  actions.reduce(playerReducer, state);
const searched = (lines: Line[]): PlayerAction => ({ type: "searched", search: { lines } });
const move = (uci: string): PlayerAction => ({ type: "move", uci });
const after = (fen: string, uci: string, lines: Line[]): PlayerAction => ({
  type: "after-searched",
  fen,
  uci,
  lines,
});
const HINT: PlayerAction = { type: "hint" };
const playing = (fields: Partial<TodayItem>, lines: Line[]) =>
  run(initPlayer(item(fields)), searched(lines));

describe("initPlayer and searched", () => {
  it("waits for the item search: moves, picks and hints change nothing", () => {
    const state = initPlayer(item({}));
    expect(state.phase).toEqual({ name: "loading" });
    expect(run(state, move("e2e4"), { type: "pick", uci: "e2e4" }, HINT)).toBe(state);
  });

  it("sets the mode and the move to find per kind", () => {
    expect(playing({}, START_LINES)).toMatchObject({ mode: "own", target: "e2e4" });
    const puzzle = playing({ kind: "puzzle", epd: PUZZLE, solution_uci: PUZZLE_LINE }, []);
    expect(puzzle).toMatchObject({ mode: "puzzle", target: "e2e8" });
    expect(puzzle.phase).toEqual({ name: "move" });
  });

  it("ignores an illegal move", () => {
    const state = playing({}, START_LINES);
    expect(run(state, move("e2e5"))).toBe(state);
  });
});

describe("own-game item", () => {
  it("solves with the target move and ends on a quiet position", () => {
    const state = run(playing({}, START_LINES), move("e2e4"));
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state)).toEqual({
      correct: true,
      hints_used: 0,
      skipped: false,
      dropped: false,
      refutations: 0,
      punishments_found: 0,
      score: 1,
    });
  });

  it("goes to the why check on a critical position, which may have no question", () => {
    const state = run(
      playing({ epd: BACK_RANK, solution_uci: ["a7a8"] }, BACK_RANK_LINES),
      move("a7a8"),
    );
    expect(state.phase).toEqual({ name: "why-pending" });
    expect(run(state, { type: "why-ready" }).phase).toEqual({ name: "done" });
  });

  it("counts another move within the band as correct", () => {
    const state = run(
      playing({}, START_LINES),
      move("g1f3"),
      after(START_FEN, "g1f3", [line(cp(28), ["d7d5"])]),
    );
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state).correct).toBe(true);
  });

  it("scores a near move by its drop: full within 2 points, partial to 5", () => {
    const near = (value: number) =>
      attemptResult(
        run(
          playing({}, START_LINES),
          move("g1f3"),
          after(START_FEN, "g1f3", [line(cp(value), [])]),
        ),
      ).score;
    // Best is 30 cp. 28 cp drops 0.2 points. -10 cp drops about 3.7 points.
    expect(near(28)).toBe(1);
    expect(near(-10)).toBeCloseTo(0.44, 2);
  });

  it("sends no score after a wrong try or on a puzzle", () => {
    const retried = run(
      playing({}, START_LINES),
      move("f2f3"),
      after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]),
      { type: "retry" },
      move("e2e4"),
    );
    expect(attemptResult(retried).score).toBeUndefined();
    const puzzle = run(
      playing({ kind: "puzzle", epd: PUZZLE, solution_uci: PUZZLE_LINE }, []),
      move("e2e8"),
    );
    expect(attemptResult(puzzle).score).toBeUndefined();
  });

  it("shows the refutation of a worse move, then the user retries", () => {
    let state = run(playing({}, START_LINES), move("f2f3"));
    expect(state.phase).toEqual({ name: "checking", uci: "f2f3" });
    state = run(state, after(START_FEN, "f2f3", [line(cp(-300), ["e7e5", "g2g4"])]));
    expect(state.phase).toMatchObject({ name: "refutation", pv: ["e7e5", "g2g4"] });
    expect(state.phase.name === "refutation" && state.phase.fen).toContain("5P2");
    state = run(state, { type: "retry" }, move("e2e4"));
    expect(state.phase).toEqual({ name: "done" });
    expect(state.wrongTries).toBe(1);
    expect(attemptResult(state).correct).toBe(false);
  });

  it("ignores a stale after-move answer", () => {
    const state = run(playing({}, START_LINES), move("f2f3"));
    const lines = [line(cp(-300), ["e7e5"])];
    expect(run(state, after(START_FEN, "g2g4", lines))).toBe(state);
    expect(run(state, after(toOther(START_FEN), "f2f3", lines))).toBe(state);
  });

  it("counts a mate with no engine lines as correct", () => {
    const state = run(
      playing({ epd: BACK_RANK, solution_uci: ["h2h3"] }, [line(cp(0), ["h2h3"])]),
      move("a7a8"),
      after(`${BACK_RANK} 0 1`, "a7a8", []),
    );
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state).correct).toBe(true);
  });

  it("judges a stalemate with no engine lines at 0 cp", () => {
    const stalemate = (best: Eval) =>
      run(
        playing({ epd: STALEMATE, solution_uci: ["c5c8"] }, [line(best, ["c5c8"])]),
        move("c5c7"),
        after(`${STALEMATE} 0 1`, "c5c7", []),
      ).phase.name;
    expect(stalemate(mate(1))).toBe("refutation");
    expect(stalemate(cp(0))).toBe("done");
  });
});

describe("find the punishment first", () => {
  const WRONG = [line(cp(-300), ["e7e5", "g2g4"])];
  const refuted = (fields: Partial<TodayItem>) =>
    run(playing(fields, START_LINES), move("f2f3"), after(START_FEN, "f2f3", WRONG));
  const punish = (uci?: string): PlayerAction => ({ type: "punish", uci });

  it("asks for the punishment first in the predict arm", () => {
    const state = refuted({ punish_arm: "predict" });
    expect(state.phase).toMatchObject({ name: "refutation", ask: true, pv: ["e7e5", "g2g4"] });
  });

  it("never asks in the show arm or without an arm", () => {
    expect(refuted({ punish_arm: "show" }).phase).toMatchObject({ ask: false });
    expect(refuted({}).phase).toMatchObject({ ask: false });
  });

  it("never asks for an empty line", () => {
    const state = run(
      playing({ epd: STALEMATE, solution_uci: ["c5c8"], punish_arm: "predict" }, [
        line(mate(1), ["c5c8"]),
      ]),
      move("c5c7"),
      after(`${STALEMATE} 0 1`, "c5c7", []),
    );
    expect(state.phase).toMatchObject({ name: "refutation", ask: false, pv: [] });
  });

  it("counts the engine's reply as found", () => {
    const state = run(refuted({ punish_arm: "predict" }), punish("e7e5"));
    expect(state.phase).toMatchObject({ name: "refutation", ask: false, found: true });
    expect(state.punishmentsFound).toBe(1);
  });

  it("counts another reply or Show it as not found", () => {
    const other = run(refuted({ punish_arm: "predict" }), punish("d7d5"));
    expect(other.phase).toMatchObject({ ask: false, found: false });
    const shown = run(refuted({ punish_arm: "predict" }), punish());
    expect(shown.phase).toMatchObject({ ask: false, found: false });
    expect([other.punishmentsFound, shown.punishmentsFound]).toEqual([0, 0]);
  });

  it("takes one answer per refutation", () => {
    const state = run(refuted({ punish_arm: "predict" }), punish("d7d5"));
    expect(run(state, punish("e7e5"))).toBe(state);
  });

  it("waits for the answer before Try again", () => {
    const asking = refuted({ punish_arm: "predict" });
    expect(run(asking, { type: "retry" })).toBe(asking);
    const answered = run(asking, punish("e7e5"), { type: "retry" });
    expect(answered.phase).toEqual({ name: "move" });
  });

  it("ignores an answer in the show arm", () => {
    const state = refuted({ punish_arm: "show" });
    expect(run(state, punish("e7e5"))).toBe(state);
  });

  it("asks again on each wrong move and sends both counts", () => {
    let state = run(refuted({ punish_arm: "predict" }), punish("e7e5"), { type: "retry" });
    state = run(state, move("f2f3"), after(START_FEN, "f2f3", WRONG));
    expect(state.phase).toMatchObject({ name: "refutation", ask: true });
    state = run(state, punish("a7a6"), { type: "retry" }, move("e2e4"));
    expect(attemptResult(state)).toMatchObject({ refutations: 2, punishments_found: 1 });
  });

  it("counts refutations in the show arm too", () => {
    const state = run(refuted({ punish_arm: "show" }), { type: "retry" }, move("e2e4"));
    expect(attemptResult(state)).toMatchObject({ refutations: 1, punishments_found: 0 });
  });
});

describe("puzzle item", () => {
  const puzzle = (lines: Line[] = []) =>
    playing(
      { kind: "puzzle", source: "lichess_puzzle", epd: PUZZLE, solution_uci: PUZZLE_LINE },
      lines,
    );

  it("plays the reply after a right move, then solves on the mate", () => {
    let state = run(puzzle(), move("e2e8"));
    expect(state).toMatchObject({ lastReply: "Rxe8", target: "e1e8", phase: { name: "move" } });
    state = run(state, move("e1e8"));
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state).correct).toBe(true);
  });

  it("goes to the why check when the start position is critical", () => {
    const lines = [line(mate(2), PUZZLE_LINE), line(cp(-500), ["h2h3"])];
    const state = run(puzzle(lines), move("e2e8"), move("e1e8"));
    expect(state.phase).toEqual({ name: "why-pending" });
  });

  it("searches a wrong move for its refutation", () => {
    let state = run(puzzle(), move("h2h3"));
    expect(state.phase).toEqual({ name: "checking", uci: "h2h3" });
    state = run(state, after(`${PUZZLE} 0 1`, "h2h3", [line(cp(-500), ["d8d1", "e1d1"])]));
    expect(state.phase).toMatchObject({ name: "refutation", pv: ["d8d1", "e1d1"] });
    expect(state.wrongTries).toBe(1);
  });

  it("stays in move after a right move with no hint used", () => {
    const state = run(puzzle(), move("e2e8"));
    expect(state.phase).toEqual({ name: "move" });
  });

  it("waits for the threat search of the new position when hint 1 carries over", () => {
    let state = run(puzzle(), HINT, { type: "threat-searched", threat: THREAT }, move("e2e8"));
    expect(state).toMatchObject({ hintsUsed: 1, phase: { name: "threat-pending" } });
    state = run(state, { type: "threat-searched" });
    expect(state.phase).toEqual({ name: "move" });
    expect(state.threat?.fen).toBe(state.fen);
    // Rxe8 is a capture, so the new position asks the forcing question.
    expect(hintText(state)).toBe("Which checks and captures do you have?");
  });
});

describe("hints", () => {
  it("waits for the threat search before hint 1 and shows the threat question", () => {
    let state = run(playing({}, START_LINES), HINT);
    expect(state.phase).toEqual({ name: "threat-pending" });
    expect(state.hintsUsed).toBe(0);
    expect(run(state, move("e2e4"))).toBe(state);
    state = run(state, { type: "threat-searched", threat: THREAT });
    expect(state.phase).toEqual({ name: "move" });
    expect(state.hintsUsed).toBe(1);
    expect(hintText(state)).toBe("What does your opponent threaten?");
  });

  it("falls back to the forcing or quiet question when the threat search fails", () => {
    const quiet = run(playing({}, START_LINES), HINT, { type: "threat-searched" });
    expect(hintText(quiet)).toBe("Which of your pieces does the least?");
    const forcing = run(
      playing({ epd: HANGING_QUEEN, solution_uci: ["d1d8"] }, [line(cp(900), ["d1d8"])]),
      HINT,
      { type: "threat-searched" },
    );
    expect(hintText(forcing)).toBe("Which checks and captures do you have?");
  });

  // One wrong try: a move the engine refutes, then back to the board.
  const wrongTry = (state: PlayerState) =>
    run(state, move("f2f3"), after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]), {
      type: "retry",
    });
  const toStep2 = (target: string, lines: Line[]) =>
    run(playing({ solution_uci: [target] }, lines), HINT, { type: "threat-searched" }, HINT);

  it("follows the ladder up to 3 and makes the solve not correct", () => {
    const solved = (target: string, lines: Line[]) => {
      let state = run(playing({ solution_uci: [target] }, lines), HINT, {
        type: "threat-searched",
      });
      expect(hintText(state)).toBe("Which of your pieces does the least?");
      state = run(state, HINT);
      const from = target.slice(0, 2);
      expect(hintText(state)).toBe(`Your pawn on ${from} is marked. What can it do?`);
      state = run(wrongTry(state), HINT);
      expect(state.hintsUsed).toBe(3);
      return state;
    };
    // Hint 3 uses the line that starts with the target, even when it is not the best line.
    const second = solved("d2d4", START_LINES);
    expect(hintText(second)).toBe("The engine plays 1. d4 d5.");
    expect(hintText(solved("c2c4", START_LINES))).toBe("The engine plays 1. c4.");
    const state = run(second, move("d2d4"));
    expect(attemptResult(state)).toMatchObject({ correct: false, hints_used: 3 });
  });

  it("locks step 3 until one wrong try after step 2", () => {
    const step2 = toStep2("d2d4", START_LINES);
    expect(moveLocked(step2)).toBe(true);
    expect(run(step2, HINT)).toBe(step2);
    const tried = wrongTry(step2);
    expect(moveLocked(tried)).toBe(false);
    expect(run(tried, HINT).hintsUsed).toBe(3);
  });

  it("does not count a wrong try made before step 2", () => {
    const early = run(wrongTry(playing({ solution_uci: ["d2d4"] }, START_LINES)), HINT, {
      type: "threat-searched",
    });
    const step2 = run(early, HINT);
    expect(step2.hintsUsed).toBe(2);
    expect(moveLocked(step2)).toBe(true);
    expect(run(step2, HINT).hintsUsed).toBe(2);
  });

  it("marks the piece at step 2 and the move at step 3", () => {
    const step2 = toStep2("d2d4", START_LINES);
    expect(markedSquares(step2)).toEqual(["d2"]);
    expect(markedSquares(run(wrongTry(step2), HINT))).toEqual(["d2", "d4"]);
    expect(markedSquares(playing({}, START_LINES))).toEqual([]);
  });

  it("marks the threat square at step 2 when step 1 found a threat", () => {
    const state = run(
      playing({ solution_uci: ["d2d4"] }, START_LINES),
      HINT,
      { type: "threat-searched", threat: THREAT },
      HINT,
    );
    expect(markedSquares(state)).toEqual(["d2", "d1"]);
    expect(hintText(state)).toBe(
      "Your pawn on d2 is marked. So is d1, where they threaten Rd1#. What can it do?",
    );
  });

  it("hides the hint and the marks during the refutation, and shows both after retry", () => {
    const step2 = toStep2("d2d4", START_LINES);
    const checking = run(step2, move("f2f3"));
    expect(markedSquares(checking)).toEqual(["d2"]);
    const wrong = run(checking, after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]));
    expect(wrong.phase.name).toBe("refutation");
    expect(hintText(wrong)).toBeUndefined();
    expect(markedSquares(wrong)).toEqual([]);
    const retried = run(wrong, { type: "retry" });
    expect(hintText(retried)).toBe(hintText(step2));
    expect(markedSquares(retried)).toEqual(["d2"]);
  });

  it("shows no hint text before a hint", () => {
    expect(hintText(playing({}, START_LINES))).toBeUndefined();
  });
});

describe("skip and the close item", () => {
  it("skips a non-close item", () => {
    const state = run(playing({}, START_LINES), { type: "skip" });
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state)).toMatchObject({ correct: false, skipped: true });
  });

  it("ignores skip on the close item", () => {
    const state = playing({ role: "close" }, START_LINES);
    expect(run(state, { type: "skip" })).toBe(state);
  });

  it("raises hints by one per wrong move on the close item", () => {
    let state = run(
      playing({ role: "close" }, START_LINES),
      move("f2f3"),
      after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]),
    );
    expect(state).toMatchObject({ hintsUsed: 1, wrongTries: 1 });
    // Hint 1 still waits for the threat search.
    state = run(state, { type: "retry" });
    expect(state.phase).toEqual({ name: "threat-pending" });
    // Without the search result, hint 1 would ask another question and then change it.
    expect(hintText(state)).toBeUndefined();
    state = run(state, { type: "threat-searched", threat: THREAT });
    expect(state).toMatchObject({ hintsUsed: 1, phase: { name: "move" } });
    expect(hintText(state)).toBe("What does your opponent threaten?");
  });

  it("starts the step 3 lock again when a wrong move reaches step 2", () => {
    const wrong = (state: PlayerState) =>
      run(state, move("f2f3"), after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]), {
        type: "retry",
      });
    let state = run(wrong(playing({ role: "close" }, START_LINES)), { type: "threat-searched" });
    state = wrong(state);
    expect(state).toMatchObject({ hintsUsed: 2, wrongTries: 2 });
    expect(moveLocked(state)).toBe(true);
    state = wrong(state);
    expect(state).toMatchObject({ hintsUsed: 3, wrongTries: 3 });
  });
});

describe("which blunder", () => {
  const TOP3 = [line(cp(30), ["e2e4"]), line(cp(25), ["d2d4"]), line(cp(0), ["g1f3"])];
  const pick = (uci: string): PlayerAction => ({ type: "pick", uci });
  const blunder = (fields: Partial<TodayItem>, lines: Line[]) =>
    playing({ kind: "which_blunder", solution_uci: ["g1f3"], ...fields }, lines);

  it("marks a wrong pick and ends on the right one", () => {
    let state = blunder({}, TOP3);
    expect(state.phase.name === "choose" && state.phase.choices.length).toBe(3);
    state = run(state, pick("d2d4"));
    expect(state.phase).toMatchObject({ name: "choose", wrong: ["d2d4"] });
    state = run(state, pick("g1f3"));
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state).correct).toBe(false);
  });

  it("counts a right first pick as correct, with no why check", () => {
    const state = run(blunder({}, TOP3), pick("g1f3"));
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state).correct).toBe(true);
  });

  it("drops the item when the played move is one of the top 2", () => {
    const state = blunder({ solution_uci: ["e2e4"] }, TOP3);
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state)).toEqual({
      correct: false,
      hints_used: 0,
      skipped: true,
      dropped: true,
      refutations: 0,
      punishments_found: 0,
    });
  });

  it("plays a close item with one choice as find the better move", () => {
    const state = blunder({ role: "close", solution_uci: ["a2a3"] }, [line(cp(0), ["a2a3"])]);
    expect(state).toMatchObject({ mode: "own", target: "a2a3", phase: { name: "move" } });
  });
});

describe("ghost of your past move", () => {
  const GHOST = { uci: "d2d4", played_at: "2026-12-02T18:30:00Z" };
  const NEXT: PlayerAction = { type: "next" };

  it("shows the ghost after a correct solve, then ends on Next", () => {
    let state = run(playing({ ghost: GHOST }, START_LINES), move("e2e4"));
    expect(state.phase).toEqual({ name: "ghost" });
    expect(state.played).toBe("e2e4");
    expect(run(state, move("d2d4"), HINT, { type: "skip" })).toBe(state);
    state = run(state, NEXT);
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state).correct).toBe(true);
  });

  it("keeps the move the user played when another move is correct", () => {
    const state = run(
      playing({ ghost: GHOST }, START_LINES),
      move("g1f3"),
      after(START_FEN, "g1f3", [line(cp(28), ["d7d5"])]),
    );
    expect(state.phase).toEqual({ name: "ghost" });
    expect(state.played).toBe("g1f3");
  });

  it("never shows the ghost after a wrong move", () => {
    const state = run(
      playing({ ghost: GHOST }, START_LINES),
      move("f2f3"),
      after(START_FEN, "f2f3", [line(cp(-300), ["e7e5", "g2g4"])]),
      { type: "retry" },
      move("e2e4"),
    );
    expect(state.phase).toEqual({ name: "done" });
  });

  it("never shows the ghost after a hint", () => {
    const state = run(
      playing({ ghost: GHOST }, START_LINES),
      HINT,
      { type: "threat-searched" },
      move("e2e4"),
    );
    expect(state.hintsUsed).toBe(1);
    expect(state.phase).toEqual({ name: "done" });
  });

  it("shows nothing without a ghost, as in the none arm", () => {
    const state = run(playing({ ghost: null }, START_LINES), move("e2e4"));
    expect(state.phase).toEqual({ name: "done" });
  });

  it("shows nothing on a puzzle", () => {
    const fields = { kind: "puzzle" as const, epd: PUZZLE, solution_uci: PUZZLE_LINE };
    const state = run(playing({ ...fields, ghost: GHOST }, []), move("e2e8"), move("e1e8"));
    expect(state.phase.name).not.toBe("ghost");
  });

  it("comes after the why check", () => {
    const check = { answer: "mate" as const, choices: ["mate" as const, "promotes" as const] };
    const state = run(
      playing({ epd: BACK_RANK, solution_uci: ["a7a8"], ghost: GHOST }, BACK_RANK_LINES),
      move("a7a8"),
    );
    expect(state.phase).toEqual({ name: "why-pending" });
    expect(
      run(state, { type: "why-ready", check }, { type: "answer", fact: "mate" }).phase,
    ).toEqual({ name: "ghost" });
    expect(run(state, { type: "why-ready" }).phase).toEqual({ name: "ghost" });
  });
});

describe("why check", () => {
  it("ends on an answer and changes no result field", () => {
    const check = { answer: "mate" as const, choices: ["mate" as const, "promotes" as const] };
    let state = run(
      playing({ epd: BACK_RANK, solution_uci: ["a7a8"] }, BACK_RANK_LINES),
      move("a7a8"),
      { type: "why-ready", check },
    );
    expect(state.phase).toEqual({ name: "why", check });
    const before = attemptResult(state);
    state = run(state, { type: "answer", fact: "promotes" });
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state)).toEqual(before);
  });
});

// The same board with the other side to move.
function toOther(fen: string): string {
  return fen.replace(" w ", " b ");
}

describe("how sure", () => {
  const sure = (fields: Partial<TodayItem>, lines: Line[]) =>
    run(initPlayer(item(fields), true), searched(lines));
  const GUESS: PlayerAction = { type: "confidence", value: "guess" };
  const SURE: PlayerAction = { type: "confidence", value: "sure" };
  const worse = (state: PlayerState) =>
    run(state, move("f2f3"), after(START_FEN, "f2f3", [line(cp(-300), ["e7e5", "g2g4"])]));

  it("starts untouched in the sure arm and with no toggle in the plain arm", () => {
    expect(sure({}, START_LINES).confidence).toBeNull();
    expect(canSetConfidence(sure({}, START_LINES))).toBe(true);
    expect(playing({}, START_LINES).confidence).toBeUndefined();
    expect(canSetConfidence(playing({}, START_LINES))).toBe(false);
    expect(run(playing({}, START_LINES), GUESS).confidence).toBeUndefined();
  });

  it("gives a which-blunder pick no toggle", () => {
    const state = sure({ kind: "which_blunder", solution_uci: ["g1f3"] }, START_LINES);
    expect(state.confidence).toBeUndefined();
  });

  it("takes a guess before the first try and carries it in the result", () => {
    const state = run(sure({}, START_LINES), GUESS);
    expect(canSetConfidence(state)).toBe(true);
    const done = run(state, move("e2e4"));
    expect(attemptResult(done)).toMatchObject({ correct: true, confidence: "guess" });
  });

  it("sends no confidence for an untouched toggle", () => {
    const done = run(sure({}, START_LINES), move("e2e4"));
    expect(attemptResult(done)).toMatchObject({ correct: true });
    expect(attemptResult(done)).not.toHaveProperty("confidence");
  });

  it("clears a pressed button on a second tap", () => {
    const state = run(sure({}, START_LINES), GUESS, GUESS);
    expect(state.confidence).toBeNull();
    expect(run(state, GUESS, SURE).confidence).toBe("sure");
  });

  it("closes the toggle after the first try", () => {
    const state = worse(run(sure({}, START_LINES), SURE));
    expect(canSetConfidence(state)).toBe(false);
    expect(run(state, GUESS)).toBe(state);
    expect(attemptResult(state).confidence).toBe("sure");
  });

  it("closes the toggle after a right first move of a puzzle", () => {
    const state = run(
      sure({ kind: "puzzle", epd: PUZZLE, solution_uci: PUZZLE_LINE }, []),
      move("e2e8"),
    );
    expect(state.phase).toEqual({ name: "move" });
    expect(canSetConfidence(state)).toBe(false);
  });

  it("asks the coach question after a sure first miss", () => {
    const state = worse(run(sure({}, START_LINES), SURE));
    expect(state.hintsUsed).toBe(1);
    expect(run(state, { type: "retry" }).phase).toEqual({ name: "threat-pending" });
  });

  it("gives an untouched miss no question", () => {
    const state = worse(sure({}, START_LINES));
    expect(state.hintsUsed).toBe(0);
    expect(attemptResult(state)).not.toHaveProperty("confidence");
  });

  it("gives a guessed miss no question, on any try", () => {
    expect(worse(run(sure({}, START_LINES), GUESS)).hintsUsed).toBe(0);
    const second = run(worse(run(sure({}, START_LINES), GUESS)), { type: "retry" });
    expect(worse(second).hintsUsed).toBe(0);
  });
});

describe("why check before the answer (G4)", () => {
  const check = {
    answer: "mate" as const,
    choices: ["promotes" as const, "mate" as const, "material" as const],
  };
  const armed = (arm: "on" | "off") =>
    playing({ epd: BACK_RANK, solution_uci: ["a7a8"], why_arm: arm }, BACK_RANK_LINES);

  it("waits for the check before the board takes moves, in both arms", () => {
    expect(armed("on").phase).toEqual({ name: "reason-pending" });
    expect(armed("off").phase).toEqual({ name: "reason-pending" });
    expect(run(armed("on"), move("a7a8")).phase).toEqual({ name: "reason-pending" });
  });

  it("asks in the on arm, then opens the board and sends the pick", () => {
    let state = run(armed("on"), { type: "why-ready", check });
    expect(state.phase).toEqual({ name: "reason", check });
    expect(run(state, { type: "skip" }).phase).toEqual({ name: "reason", check });
    state = run(state, { type: "answer", fact: "material" });
    expect(state.phase).toEqual({ name: "move" });
    expect(attemptResult(state).why_check).toBe("wrong");
    const right = run(armed("on"), { type: "why-ready", check }, { type: "answer", fact: "mate" });
    expect(attemptResult(right).why_check).toBe("right");
  });

  it("ignores a pick that is not a choice", () => {
    const state = run(armed("on"), { type: "why-ready", check });
    expect(run(state, { type: "answer", fact: "stops-threat" })).toBe(state);
  });

  it("keeps the check unpicked in the off arm", () => {
    const state = run(armed("off"), { type: "why-ready", check });
    expect(state.phase).toEqual({ name: "move" });
    expect(attemptResult(state).why_check).toBe("unpicked");
  });

  it("sends nothing when no check was built", () => {
    const state = run(armed("on"), { type: "why-ready" });
    expect(state.phase).toEqual({ name: "move" });
    expect(attemptResult(state)).not.toHaveProperty("why_check");
  });

  it("skips the check after the solve once it asked before", () => {
    const asked = run(armed("on"), { type: "why-ready", check }, { type: "answer", fact: "mate" });
    expect(run(asked, move("a7a8")).phase).toEqual({ name: "done" });
    const off = run(armed("off"), { type: "why-ready", check });
    expect(run(off, move("a7a8")).phase).toEqual({ name: "why-pending" });
  });

  it("gives an item with no arm no check", () => {
    expect(playing({ epd: BACK_RANK, solution_uci: ["a7a8"] }, BACK_RANK_LINES).phase).toEqual({
      name: "move",
    });
  });
});

describe("human-optimal hint (G12)", () => {
  const human = (uci: string): PlayerAction => ({
    type: "human-hint",
    hint: { status: "ok", uci },
  });
  const toStep1 = (state: PlayerState) => run(state, HINT, { type: "threat-searched" });
  // One wrong try that unlocks step 3.
  const tried = (state: PlayerState) =>
    run(state, move("f2f3"), after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]), {
      type: "retry",
    });

  it("points the whole ladder at a human move ready at the first hint", () => {
    let state = toStep1(run(playing({ hint_arm: "human" }, START_LINES), human("d2d4")));
    expect(state.hintSource).toEqual({ source: "human", fallback: null });
    state = run(state, HINT);
    expect(markedSquares(state)).toEqual(["d2"]);
    expect(hintText(state)).toBe("Your pawn on d2 is marked. What can it do?");
    state = run(tried(state), HINT);
    expect(markedSquares(state)).toEqual(["d2", "d4"]);
    expect(hintText(state)).toBe(
      "Players near your rating find d4. It stays within half a pawn of the best move.",
    );
    expect(attemptResult(state).human_hint).toEqual({ source: "human", fallback: null });
  });

  it("keeps the engine hint when the answer comes after the first hint", () => {
    let state = toStep1(playing({ hint_arm: "human" }, START_LINES));
    state = run(state, human("d2d4"), HINT);
    expect(markedSquares(state)).toEqual(["e2"]);
    expect(state.hintSource).toEqual({ source: "engine", fallback: "slow" });
  });

  it("keeps the engine hint and logs the reason of a fallback", () => {
    const off: PlayerAction = { type: "human-hint", hint: { status: "fallback", reason: "off" } };
    const state = run(toStep1(run(playing({ hint_arm: "human" }, START_LINES), off)), HINT);
    expect(markedSquares(state)).toEqual(["e2"]);
    expect(attemptResult(state).human_hint).toEqual({ source: "engine", fallback: "off" });
  });

  it("takes the first answer only", () => {
    const state = run(playing({ hint_arm: "human" }, START_LINES), human("d2d4"), human("g1f3"));
    expect(state.human).toEqual({ status: "ok", uci: "d2d4" });
  });

  it("plays the engine arm as before and logs its source", () => {
    const state = run(
      toStep1(run(playing({ hint_arm: "engine" }, START_LINES), human("d2d4"))),
      HINT,
    );
    expect(markedSquares(state)).toEqual(["e2"]);
    expect(attemptResult(state).human_hint).toEqual({ source: "engine", fallback: null });
  });

  it("sends a null source with no hint, and nothing without an arm", () => {
    const solved = run(playing({ hint_arm: "human" }, START_LINES), move("e2e4"));
    expect(attemptResult(solved).human_hint).toEqual({ source: null, fallback: null });
    const plain = run(toStep1(playing({}, START_LINES)), HINT);
    expect(plain.hintSource).toBeUndefined();
    expect(attemptResult(plain)).not.toHaveProperty("human_hint");
  });

  it("fixes the source on a close-item miss too", () => {
    const close = playing({ hint_arm: "human", role: "close" }, START_LINES);
    const state = run(
      close,
      human("d2d4"),
      move("f2f3"),
      after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]),
    );
    expect(state.hintsUsed).toBe(1);
    expect(state.hintMove).toBe("d2d4");
  });
});

describe("two futures (c9 PR D)", () => {
  const GHOST = { uci: "d2d4", played_at: "2026-12-02T18:30:00Z" };
  const TOP3 = [line(cp(30), ["e2e4"]), line(cp(25), ["d2d4"]), line(cp(0), ["g1f3"])];
  const NEXT: PlayerAction = { type: "next" };
  const on = (fields: Partial<TodayItem>, lines: Line[]) =>
    run(initPlayer(item(fields), false, true), searched(lines));

  it("shows the futures after a which-blunder pick, then ends on Next", () => {
    const blunder = { kind: "which_blunder" as const, solution_uci: ["g1f3"] };
    let state = run(on(blunder, TOP3), { type: "pick", uci: "g1f3" });
    expect(state.phase).toEqual({ name: "futures", played: "g1f3" });
    state = run(state, NEXT);
    expect(state.phase).toEqual({ name: "done" });
  });

  it("comes after the ghost, and after a wrong move", () => {
    const state = run(on({ ghost: GHOST }, START_LINES), move("e2e4"));
    expect(state.phase).toEqual({ name: "ghost" });
    expect(run(state, NEXT).phase).toEqual({ name: "futures", played: "d2d4" });
    const wrong = run(
      on({ ghost: GHOST }, START_LINES),
      move("f2f3"),
      after(START_FEN, "f2f3", [line(cp(-300), ["e7e5"])]),
      { type: "retry" },
      move("e2e4"),
    );
    expect(wrong.phase).toEqual({ name: "futures", played: "d2d4" });
  });

  it("never shows without the flag, a game move, or an answer", () => {
    expect(run(playing({ ghost: GHOST }, START_LINES), move("e2e4"), NEXT).phase.name).toBe("done");
    expect(run(on({ ghost: null }, START_LINES), move("e2e4")).phase.name).toBe("done");
    expect(run(on({ ghost: GHOST }, START_LINES), { type: "skip" }).phase.name).toBe("done");
  });
});

describe("play it out (G16)", () => {
  const PLAY = { play_out: { arm: "play" as const, elo: 1500 } };
  const GHOST = { uci: "d2d4", played_at: "2026-12-02T18:30:00Z" };
  const SENT = { outcome: "done" as const, moves: 8, start_win: 55, end_win: 40, best_win: 60 };
  type Block = (skipped: boolean) => PlayOutcome | undefined;
  const offer: Block = () => undefined;
  const blocked: Block = (skipped) => (skipped ? "skipped" : "control");
  const on = (fields: Partial<TodayItem>, block = offer, futures = false) =>
    run(initPlayer(item(fields), false, futures, block), searched(START_LINES));

  it("comes last after an answered slide item and sends the step's report", () => {
    let state = run(on(PLAY), move("e2e4"));
    expect(state.phase).toEqual({ name: "play-out" });
    state = run(state, { type: "played-out", sent: SENT });
    expect(state.phase).toEqual({ name: "done" });
    expect(attemptResult(state).play_it_out).toEqual(SENT);
  });

  it("comes after the ghost and the two futures", () => {
    const NEXT: PlayerAction = { type: "next" };
    const state = run(on({ ...PLAY, ghost: GHOST }, offer, true), move("e2e4"), NEXT);
    expect(state.phase).toEqual({ name: "futures", played: "d2d4" });
    expect(run(state, NEXT).phase).toEqual({ name: "play-out" });
  });

  it("sends why it was not offered", () => {
    const control = run(on(PLAY, blocked), move("e2e4"));
    expect(control.phase.name).toBe("done");
    expect(attemptResult(control).play_it_out).toEqual({ outcome: "control", moves: 0 });
    const skipped = run(on(PLAY, offer), { type: "skip" });
    expect(attemptResult(skipped).play_it_out).toEqual({ outcome: "skipped", moves: 0 });
    const off = run(
      on(PLAY, () => "off"),
      { type: "skip" },
    );
    expect(attemptResult(off).play_it_out).toEqual({ outcome: "off", moves: 0 });
  });

  it("never shows or sends on items without play_out", () => {
    const state = run(on({}), move("e2e4"));
    expect(state.phase.name).toBe("done");
    expect(attemptResult(state).play_it_out).toBeUndefined();
  });
});
