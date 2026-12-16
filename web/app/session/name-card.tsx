"use client";

import { useEffect, useRef, useState } from "react";

import { nameLine, type NameStep } from "@/lib/concepts/naming";

/** Props of `NameCard`. */
export type NameCardProps = {
  /** The quiz and its chips. */
  step: NameStep;
  /** Called once with the picked card key, or null after Skip. */
  onDone: (picked: string | null) => void;
};

/**
 * Asks "Which idea was it?" after a correct answer (design row D21).
 *
 * Three chip buttons in a labelled group. After a pick the chips lock, the picked one is
 * pressed, the coach line shows in a status region and focus moves to Continue. Skip moves on
 * with no pick. Native buttons, so the keyboard works. No animation.
 *
 * @param props - See {@link NameCardProps}.
 */
export function NameCard(props: NameCardProps) {
  const { step, onDone } = props;
  const [picked, setPicked] = useState<string | null>(null);
  const next = useRef<HTMLButtonElement>(null);
  const titles = new Map(step.chips.map((chip) => [chip.key, chip.title]));

  useEffect(() => {
    if (picked) next.current?.focus();
  }, [picked]);

  return (
    <section aria-label="Name the idea" className="flex flex-1 flex-col gap-3">
      <h2 id="name-question" className="font-display text-2xl leading-tight">
        Which idea was it?
      </h2>
      <div role="group" aria-labelledby="name-question" className="flex flex-col gap-2">
        {step.chips.map((chip) => (
          <button
            key={chip.key}
            type="button"
            className="btn-secondary w-full aria-pressed:border-[var(--pm-accent-from)] aria-pressed:font-semibold"
            aria-pressed={picked === chip.key}
            disabled={picked !== null && picked !== chip.key}
            onClick={() => picked === null && setPicked(chip.key)}
          >
            {chip.title}
          </button>
        ))}
      </div>
      <p role="status" data-testid="name-line" className={picked ? "card" : "sr-only"}>
        {picked ? nameLine(step.quiz, picked, titles) : ""}
      </p>
      <div className="mt-auto flex gap-2">
        {picked ? (
          <button
            ref={next}
            type="button"
            className="btn-primary flex-1"
            onClick={() => onDone(picked)}
          >
            Continue
          </button>
        ) : (
          <button type="button" className="btn-secondary flex-1" onClick={() => onDone(null)}>
            Skip
          </button>
        )}
      </div>
    </section>
  );
}
