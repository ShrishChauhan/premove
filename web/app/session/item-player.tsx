"use client";

import type { components } from "@premove/api-client";
import { Chess } from "chess.js";
import { useEffect, useMemo, useReducer, useRef, useState } from "react";

import { Board } from "@/app/session/board";
import { PlayOutStep } from "@/app/session/play-out";
import { Refutation } from "@/app/session/refutation";
import { TwoFuturesStep } from "@/app/session/two-futures";
import { maiaConfig } from "@/lib/maia/client";
import { useItemClock } from "@/lib/session/clock";
import type { ItemEngine } from "@/lib/session/engine";
import { ghostLine, ghostPiece } from "@/lib/session/ghost";
import { deviceGate, findHumanHint } from "@/lib/session/human-hint";
import { toSan } from "@/lib/session/line";
import { playOutBlock } from "@/lib/session/play-out";
import {
  attemptResult,
  canSetConfidence,
  type Confidence,
  hintText,
  initPlayer,
  instructionText,
  isFinding,
  markedSquares,
  moveLocked,
  playerReducer,
} from "@/lib/session/player";
import { playUci, sideToMove } from "@/lib/session/position";
import { type Fact, whyCheck } from "@/lib/session/why";

type TodayItem = components["schemas"]["TodayItem"];
type AttemptBody = components["schemas"]["AttemptBody"];

/** Props of {@link ItemPlayer}. Give it a new `key` per item. */
export type ItemPlayerProps = {
  item: TodayItem;
  /** The session searches. The session page starts the engine and ends it. */
  engine: ItemEngine;
  /**
   * Called once, when the item ends, with the attempt body. `dropped` is true for a
   * which-blunder item that no longer works. The end screen does not count it as a miss.
   */
  onDone: (body: AttemptBody, info: { dropped: boolean }) => void;
  /** Design row D20: the sure arm asks "Play, sure" or "Play, guessing" before the first try. */
  howSure?: boolean;
};

// The D20 toggle. Neither button starts pressed, so only a tap logs a confidence (D20b).
const CONFIDENCE: { value: Confidence; label: string }[] = [
  { value: "sure", label: "Play, sure" },
  { value: "guess", label: "Play, guessing" },
];

const FACT_VERB: Record<Fact, string> = {
  mate: "gives mate",
  promotes: "promotes a pawn",
  material: "wins material",
  "stops-threat": "stops a threat",
};
const factText = (fact: Fact) => `It ${FACT_VERB[fact]}`;

// Row G4: the line after the pick. It names the true reason, then sends the user to the board.
function reasonLine(answer: Fact, picked: Fact): string {
  const start = picked === answer ? "Right." : "Not this one.";
  return `${start} The best move ${FACT_VERB[answer]}. Now find it.`;
}

// The hint button names the next step of the ladder, by the step reached.
const HINT_LABELS = ["Show a hint", "Mark the squares", "Show the move"];

// The clock counts in these phases: from the first move the board accepts to the solve. The
// G4 pick counts too, as it is thinking about the move.
const SKIPPABLE = ["move", "threat-pending", "checking", "refutation", "choose"];
const TIMED = [...SKIPPABLE, "reason"];

/**
 * Plays one session item on the session board, from the item search to the attempt body.
 *
 * Engine searches run in effects, by phase: the item search on mount, the threat search in
 * `threat-pending` and `why-pending`, and the after-move search in `checking`. Each effect
 * drops its answer after unmount. A failed item or after-move search shows "Search again".
 * A failed threat search sends no threat, and a failed why search skips the why check.
 *
 * @param props - See {@link ItemPlayerProps}.
 * @returns The item player.
 */
export function ItemPlayer(props: ItemPlayerProps) {
  const { item, engine, onDone, howSure = false } = props;
  // c9 PR D: build-time flag. Only true turns the two-futures step on.
  const futures = process.env.NEXT_PUBLIC_TWO_FUTURES_ENABLED === "true";
  // Row G16: build-time flag. Only true offers the play-it-out step. Every outcome still logs.
  const playOutFlag = process.env.NEXT_PUBLIC_PLAY_IT_OUT_ENABLED === "true";
  const [state, dispatch] = useReducer(playerReducer, item, (i) =>
    initPlayer(i, howSure, futures, (skipped) =>
      i.play_out
        ? playOutBlock({
            flag: playOutFlag,
            config: maiaConfig(),
            gate: () => deviceGate(),
            playOut: i.play_out,
            skipped,
          })
        : undefined,
    ),
  );
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const { phase, fen, startFen, lines } = state;
  const { display, read } = useItemClock(TIMED.includes(phase.name));
  const checkingUci = phase.name === "checking" ? phase.uci : undefined;
  // Read once per item, so the ghost's date line stays put.
  const [now] = useState(() => new Date());
  const ghostView = useMemo(() => {
    const ghost = item.ghost;
    if (phase.name !== "ghost" || !ghost || !state.played) return undefined;
    const chess = new Chess(startFen);
    playUci(chess, state.played);
    return {
      fen: chess.fen(),
      played: state.played,
      piece: ghostPiece(startFen, ghost.uci),
      line: ghostLine(ghost.played_at, now),
    };
  }, [phase.name, item.ghost, state.played, startFen, now]);

  useEffect(() => {
    if (phase.name !== "loading") return;
    let live = true;
    engine.searchItem(startFen).then(
      (found) => live && dispatch({ type: "searched", search: { lines: found } }),
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [engine, phase.name, startFen, attempt]);

  useEffect(() => {
    if (phase.name !== "threat-pending") return;
    let live = true;
    engine.searchThreat(fen).then(
      (threat) => live && dispatch({ type: "threat-searched", threat }),
      () => live && dispatch({ type: "threat-searched" }),
    );
    return () => {
      live = false;
    };
  }, [engine, phase.name, fen]);

  useEffect(() => {
    if (!checkingUci) return;
    let live = true;
    engine.searchAfter(fen, checkingUci).then(
      (found) => live && dispatch({ type: "after-searched", fen, uci: checkingUci, lines: found }),
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [engine, fen, checkingUci, attempt]);

  // Row G12: the human arm looks for a human-optimal move once the item search is in. The
  // first hint step uses it only if it is ready by then.
  const askHuman = item.hint_arm === "human" && state.mode === "own" && lines.length > 0;
  useEffect(() => {
    if (!askHuman) return;
    let live = true;
    const input = { fen: startFen, elo: item.hint_elo, best: lines[0], engine };
    findHumanHint(input).then((hint) => live && dispatch({ type: "human-hint", hint }));
    return () => {
      live = false;
    };
  }, [askHuman, engine, startFen, item.hint_elo, lines]);

  // The D5 check after the solve and the G4 check before the first try share one build.
  const building = phase.name === "why-pending" || phase.name === "reason-pending";
  useEffect(() => {
    if (!building) return;
    let live = true;
    const best = lines[0];
    const ask = async () => {
      const threatBefore = await engine.searchThreat(startFen);
      // Rule 4: the threat after the best move matters only when a threat existed before.
      const threatAfter =
        threatBefore && best ? await engine.threatAfter(startFen, best) : undefined;
      const solution = item.solution_uci;
      return whyCheck({
        fen: startFen,
        lines,
        threatBefore,
        threatAfter,
        solution,
        seed: item.item_id,
      });
    };
    ask().then(
      (check) => live && dispatch({ type: "why-ready", check }),
      () => live && dispatch({ type: "why-ready" }),
    );
    return () => {
      live = false;
    };
  }, [engine, building, startFen, lines, item.item_id, item.solution_uci]);

  // The latest handler and clock reader, so the done effect runs once per item.
  const finish = useRef({ onDone, read });
  useEffect(() => {
    finish.current = { onDone, read };
  });
  const sent = useRef(false);
  useEffect(() => {
    if (phase.name !== "done" || sent.current) return;
    sent.current = true;
    const { dropped, ...result } = attemptResult(state);
    const time_ms = dropped ? 0 : finish.current.read();
    const body = { item_id: state.item.item_id, ...result, time_ms };
    finish.current.onDone(body, { dropped });
  }, [phase.name, state]);

  const orientation = sideToMove(startFen);
  const hint = hintText(state);
  const instruction = instructionText(state);
  const canHint = phase.name === "move" && state.mode !== "pick" && state.hintsUsed < 3;
  const locked = moveLocked(state);
  const canSkip = item.role !== "close" && SKIPPABLE.includes(phase.name);

  return (
    <section aria-label="Item" className="flex flex-1 flex-col gap-4">
      <p className="label-muted text-center tabular-nums">Time {display}</p>
      {instruction && (
        <p data-testid="instruction" className="font-display text-center text-lg">
          {instruction}
        </p>
      )}
      {failed && (
        <div data-testid="engine-error" className="notice-error flex flex-col gap-3">
          <p>The engine stopped.</p>
          <button
            type="button"
            className="btn-secondary w-full"
            onClick={() => {
              setFailed(false);
              setAttempt((n) => n + 1);
            }}
          >
            Search again
          </button>
        </div>
      )}
      {phase.name === "play-out" && item.play_out?.elo != null ? (
        <PlayOutStep
          fen={startFen}
          elo={item.play_out.elo}
          engine={engine}
          onDone={(sent) => dispatch({ type: "played-out", sent })}
        />
      ) : phase.name === "futures" ? (
        <TwoFuturesStep
          fen={startFen}
          played={phase.played}
          engine={engine}
          onDone={() => dispatch({ type: "next" })}
        />
      ) : phase.name === "refutation" ? (
        <Refutation
          key={state.wrongTries}
          fen={phase.fen}
          pv={phase.pv}
          orientation={orientation}
          onRetry={() => dispatch({ type: "retry" })}
          ask={phase.ask}
          onPunish={(uci) => dispatch({ type: "punish", uci })}
        />
      ) : ghostView ? (
        <Board
          fen={ghostView.fen}
          orientation={orientation}
          lastMove={ghostView.played}
          ghost={ghostView.piece}
        />
      ) : (
        <Board
          fen={fen}
          orientation={orientation}
          hinted={markedSquares(state)}
          onMove={phase.name === "move" ? (uci) => dispatch({ type: "move", uci }) : undefined}
        />
      )}
      {canSetConfidence(state) && (
        <div role="group" aria-label="How sure?" className="flex gap-2">
          {CONFIDENCE.map(({ value, label }) => (
            <button
              key={value}
              type="button"
              className="btn-secondary flex-1 aria-pressed:border-[var(--pm-accent-from)] aria-pressed:font-semibold"
              aria-pressed={state.confidence === value}
              onClick={() => dispatch({ type: "confidence", value })}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      <div role="status" className="label-muted text-center">
        {state.lastReply && isFinding(state) && <p>Opponent played {state.lastReply}</p>}
        {(phase.name === "loading" || phase.name === "reason-pending") && !failed && (
          <p>Analyzing the position</p>
        )}
        {phase.name === "checking" && !failed && <p>Checking your move</p>}
        {phase.name === "threat-pending" && <p>Finding a hint</p>}
        {state.reason?.picked && phase.name === "move" && (
          <p data-testid="reason-line">
            {reasonLine(state.reason.check.answer, state.reason.picked)}
          </p>
        )}
        {ghostView && <p data-testid="ghost-line">{ghostView.line}</p>}
        {phase.name === "refutation" && phase.found !== undefined && (
          <p data-testid="punish-result">
            {phase.found
              ? "You found it."
              : `The punishment: ${toSan(phase.fen, phase.pv.slice(0, 1))[0]}.`}
          </p>
        )}
      </div>
      {hint && (
        <p data-testid="hint" className="card">
          {hint}
        </p>
      )}
      {phase.name === "choose" && (
        <div role="group" aria-label="Choices" className="flex flex-col gap-2">
          <p className="font-display text-xl">Which move lost the most?</p>
          {phase.choices.map((choice) => {
            const wrong = phase.wrong.includes(choice.uci);
            return (
              <button
                key={choice.uci}
                type="button"
                className="btn-secondary w-full"
                disabled={wrong}
                aria-label={wrong ? `${choice.san}, wrong` : choice.san}
                onClick={() => dispatch({ type: "pick", uci: choice.uci })}
              >
                {choice.san}
              </button>
            );
          })}
        </div>
      )}
      {phase.name === "reason" && (
        <div role="group" aria-label="Reason" className="flex flex-col gap-2">
          <p className="font-display text-xl">What does the best move do?</p>
          {phase.check.choices.map((fact) => (
            <button
              key={fact}
              type="button"
              className="btn-secondary w-full"
              onClick={() => dispatch({ type: "answer", fact })}
            >
              {factText(fact)}
            </button>
          ))}
        </div>
      )}
      {phase.name === "why" && (
        <div role="group" aria-label="Why" className="flex flex-col gap-2">
          <p className="font-display text-xl">Why is this move best?</p>
          {phase.check.choices.map((fact) => (
            <button
              key={fact}
              type="button"
              className="btn-secondary w-full"
              onClick={() => dispatch({ type: "answer", fact })}
            >
              {factText(fact)}
            </button>
          ))}
        </div>
      )}
      {phase.name === "ghost" && (
        <button
          type="button"
          className="btn-primary mt-auto w-full"
          onClick={() => dispatch({ type: "next" })}
        >
          Next
        </button>
      )}
      {canHint && locked && (
        <p id="hint-lock" className="label-muted text-center">
          Try one move first.
        </p>
      )}
      {(canHint || canSkip) && (
        <div className="mt-auto flex gap-2">
          {canHint && (
            <button
              type="button"
              className="btn-secondary flex-1"
              disabled={locked}
              aria-describedby={locked ? "hint-lock" : undefined}
              onClick={() => dispatch({ type: "hint" })}
            >
              {HINT_LABELS[state.hintsUsed]}
            </button>
          )}
          {canSkip && (
            <button
              type="button"
              className="btn-secondary flex-1"
              onClick={() => dispatch({ type: "skip" })}
            >
              Skip
            </button>
          )}
        </div>
      )}
    </section>
  );
}
