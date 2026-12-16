"use client";

import { useState } from "react";

import { Board } from "@/app/session/board";
import type { WorkedStep } from "@/lib/concepts/worked";
import { sideToMove, toFen } from "@/lib/session/position";

/** How the example ended: watched to the end, or "I know this one". */
export type WorkedEnd = "watched" | "known";

/** Props of `WorkedCard`. */
export type WorkedCardProps = {
  /** The item position. The user's side is at the bottom. */
  epd: string;
  /** The steps from `workedSteps`. At least two. */
  steps: WorkedStep[];
  /** Called once when the example ends. */
  onDone: (end: WorkedEnd) => void;
};

/**
 * Plays the first item of a new idea as a worked example (design row D23).
 *
 * Next step shows one step: the board after it and a line on what changed, read out by a
 * status region. The same button says Continue after the last step, so focus stays on it.
 * "I know this one" hands the item to the user. Native buttons, so the keyboard works. The
 * board swaps with no animation, so reduced motion needs nothing.
 *
 * @param props - See {@link WorkedCardProps}.
 */
export function WorkedCard(props: WorkedCardProps) {
  const { epd, steps, onDone } = props;
  const [shown, setShown] = useState(0);
  const start = toFen(epd);
  const current = shown > 0 ? steps[shown - 1] : undefined;
  const last = shown >= steps.length;

  return (
    <section aria-labelledby="worked-heading" className="flex flex-1 flex-col gap-3">
      <p className="eyebrow">New idea</p>
      <h2 id="worked-heading" className="font-display text-2xl leading-tight">
        Watch the first one
      </h2>
      <p className="label-muted">The coach plays this one. The next one is yours.</p>
      <Board
        fen={current?.fen ?? start}
        orientation={sideToMove(start)}
        lastMove={current?.lastMove}
        disabled
      />
      <p role="status" data-testid="worked-step" className={current ? "card" : "sr-only"}>
        {current ? `Step ${shown} of ${steps.length}. ${current.text}` : ""}
      </p>
      <div className="mt-auto flex flex-col gap-2">
        <button
          type="button"
          className="btn-primary w-full"
          onClick={() => (last ? onDone("watched") : setShown(shown + 1))}
        >
          {last ? "Continue" : "Next step"}
        </button>
        {!last && (
          <button type="button" className="btn-secondary w-full" onClick={() => onDone("known")}>
            I know this one
          </button>
        )}
      </div>
    </section>
  );
}
