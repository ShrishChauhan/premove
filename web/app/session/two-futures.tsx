"use client";

import { twoFutures, type TwoFutures } from "@premove/chess-core";
import { Chess } from "chess.js";
import { useEffect, useMemo, useRef, useState } from "react";

import { Board } from "@/app/session/board";
import type { ItemEngine } from "@/lib/session/engine";
import { refutationSteps } from "@/lib/session/line";
import { playUci, sideToMove } from "@/lib/session/position";

/** Props of {@link TwoFuturesStep}. */
export type TwoFuturesProps = {
  /** The item position, before the game move. */
  fen: string;
  /** The user's game move, in UCI. */
  played: string;
  engine: ItemEngine;
  /** Called once when the step ends, also when the engine gives no futures. */
  onDone: () => void;
};

type Frame = { fen: string; lastMove?: string; text: string };

// The start board, then each ply of the game move line, then each ply of the engine line.
function frames(fen: string, futures: TwoFutures): Frame[] {
  const out: Frame[] = [{ fen, text: "The position before your game move." }];
  const add = (name: string, moves: string[]) =>
    refutationSteps(fen, moves).forEach((step, i, all) =>
      out.push({
        fen: step.fen,
        lastMove: moves[i],
        text: `${name}, move ${i + 1} of ${all.length}: ${step.san}.`,
      }),
    );
  add("Your game move", futures.played.moves);
  add("The engine's line", futures.best.moves);
  return out;
}

/**
 * Builds the closing text. It names no concept, only the two win chances.
 *
 * @param futures - Both futures.
 * @returns The verdict and both numbers, for the user.
 */
export function futuresText(futures: TwoFutures): string {
  const best = Math.round(futures.best.win);
  const played = Math.round(futures.played.win);
  const verdict =
    best > played
      ? "The engine's line keeps more win chance."
      : "Your game move keeps as much win chance.";
  return `${verdict} Engine's line ${best}%. Your game move ${played}%.`;
}

/**
 * c9 PR D: the game move line and the engine line from the item position, one ply per tap.
 *
 * It runs two depth 12 searches: MultiPV 2 in the start position and one after the game move.
 * A failed search, or no futures, ends the step. The board swaps with no animation, so reduced
 * motion needs nothing. One button steps and then continues, so focus stays on it. "Show the
 * result" jumps to the last frame and moves focus to that button, since it then goes away.
 *
 * @param props - See {@link TwoFuturesProps}.
 * @returns The step.
 */
export function TwoFuturesStep(props: TwoFuturesProps) {
  const { fen, played, engine, onDone } = props;
  const [futures, setFutures] = useState<TwoFutures>();
  const [shown, setShown] = useState(0);
  const done = useRef(onDone);
  const main = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    done.current = onDone;
  });

  useEffect(() => {
    let live = true;
    const build = async () => {
      const lines = await engine.searchDeep(fen, 2);
      const chess = new Chess(fen);
      if (!playUci(chess, played)) return undefined;
      const after = chess.moves().length > 0 ? await engine.searchDeep(chess.fen(), 1) : [];
      return twoFutures({ fen, played, lines, after: after[0] });
    };
    build().then(
      (found) => live && (found ? setFutures(found) : done.current()),
      () => live && done.current(),
    );
    return () => {
      live = false;
    };
  }, [engine, fen, played]);

  const all = useMemo(() => (futures ? frames(fen, futures) : []), [fen, futures]);
  const frame = all[shown];
  const last = shown >= all.length - 1;

  return (
    <section aria-labelledby="futures-heading" className="flex flex-1 flex-col gap-3">
      <h2 id="futures-heading" className="font-display text-2xl leading-tight">
        Two futures
      </h2>
      <Board
        fen={frame?.fen ?? fen}
        orientation={sideToMove(fen)}
        lastMove={frame?.lastMove}
        disabled
      />
      <p role="status" data-testid="futures-step" className="card">
        {!futures
          ? "Analyzing the position"
          : last
            ? `${frame?.text} ${futuresText(futures)}`
            : frame?.text}
      </p>
      {futures && (
        <div className="mt-auto flex flex-col gap-2">
          {!last && (
            <button
              type="button"
              className="btn-secondary w-full"
              onClick={() => {
                setShown(all.length - 1);
                main.current?.focus();
              }}
            >
              Show the result
            </button>
          )}
          <button
            ref={main}
            type="button"
            className="btn-primary w-full"
            onClick={() => (last ? onDone() : setShown(shown + 1))}
          >
            {last ? "Continue" : "Next move"}
          </button>
        </div>
      )}
    </section>
  );
}
