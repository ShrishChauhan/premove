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
};

/**
 * "Why not my move": steps the engine refutation one ply per tap on a read-only board.
 *
 * @param props - See {@link RefutationProps}.
 * @returns The stepper.
 */
export function Refutation(props: RefutationProps) {
  const { fen, pv, orientation, onRetry } = props;
  const steps = useMemo(() => refutationSteps(fen, pv), [fen, pv]);
  const [shown, setShown] = useState(0);
  const current = shown > 0 ? steps[shown - 1] : undefined;

  return (
    <section>
      <h2>Why not my move</h2>
      <Board fen={current?.fen ?? fen} orientation={orientation} lastMove={pv[shown - 1]} />
      <ol aria-label="Refutation moves">
        {steps.slice(0, shown).map((step, i) => (
          <li key={i}>{step.san}</li>
        ))}
      </ol>
      <button
        type="button"
        disabled={shown >= steps.length}
        onClick={() => setShown((n) => Math.min(n + 1, steps.length))}
      >
        Next move
      </button>
      <button type="button" onClick={onRetry}>
        Try again
      </button>
    </section>
  );
}
