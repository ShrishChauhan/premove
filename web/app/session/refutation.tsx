"use client";

import { useMemo, useState } from "react";

import { Board } from "@/app/session/board";
import { refutationSteps } from "@/lib/session/line";

/** Props of {@link Refutation}. Give it a new `key` for each wrong move, so it starts at ply 0. */
export type RefutationProps = {
  /** The position after the user's wrong move. */
  fen: string;
  /** The engine line that answers the move, in UCI. */
  pv: readonly string[];
  /** The side shown at the bottom. */
  orientation: "white" | "black";
  /** Called when the user wants to try the item again. */
  onRetry: () => void;
  /** Design row D3, predict arm: the user plays the punishment before the line shows. */
  ask?: boolean;
  /** Called with the user's reply, or with no move for "Show it". */
  onPunish?: (uci?: string) => void;
};

/**
 * "Why not my move": steps the engine refutation one ply per tap on a read-only board.
 *
 * In the predict arm it first asks for the opponent's best reply on a playable board. Any
 * answer shows the first ply, then the stepper goes on. The item player's status region
 * says whether the reply was found.
 *
 * @param props - See {@link RefutationProps}.
 * @returns The stepper.
 */
export function Refutation(props: RefutationProps) {
  const { fen, pv, orientation, onRetry, ask, onPunish } = props;
  const steps = useMemo(() => refutationSteps(fen, pv), [fen, pv]);
  const [shown, setShown] = useState(0);
  const current = shown > 0 ? steps[shown - 1] : undefined;

  if (ask) {
    const answer = (uci?: string) => {
      setShown(1);
      onPunish?.(uci);
    };
    return (
      <section className="flex flex-col gap-3">
        <h2 className="font-display text-2xl leading-tight">Find the punishment</h2>
        <p>That move can be punished. Play your opponent&apos;s best reply.</p>
        <Board fen={fen} orientation={orientation} onMove={answer} />
        <button type="button" className="btn-secondary w-full" onClick={() => answer()}>
          Show it
        </button>
      </section>
    );
  }

  return (
    <section className="flex flex-col gap-3">
      <h2 className="font-display text-2xl leading-tight">Why not my move</h2>
      <Board fen={current?.fen ?? fen} orientation={orientation} lastMove={pv[shown - 1]} />
      <ol aria-label="Refutation moves" className="flex min-h-8 flex-wrap gap-2">
        {steps.slice(0, shown).map((step, i) => (
          <li key={i} className="bg-raised rounded-full px-3 py-1 text-sm font-semibold">
            {step.san}
          </li>
        ))}
      </ol>
      <button
        type="button"
        className="btn-secondary w-full"
        disabled={shown >= steps.length}
        onClick={() => setShown((n) => Math.min(n + 1, steps.length))}
      >
        Next move
      </button>
      <button type="button" className="btn-primary w-full" onClick={onRetry}>
        Try again
      </button>
    </section>
  );
}
