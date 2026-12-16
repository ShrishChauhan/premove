"use client";

import type { components } from "@premove/api-client";
import { useState } from "react";

import { saveRule } from "@/lib/concepts/api";
import { RULE_MAX, ruleLabel } from "@/lib/concepts/rule";

type RuleQuote = components["schemas"]["RuleQuote"];

/** Props of `RulePrompt`. */
export type RulePromptProps = {
  /** The card key the rule is for. */
  cardKey: string;
  /** The card title. Left out when the library did not load. */
  title?: string;
  /** Called once, after a save or a skip. */
  onDone: () => void;
  /** Replaces `saveRule`, for tests. */
  save?: typeof saveRule;
};

/**
 * Asks for the user's own one-line rule after a correct answer on a practised card (D17).
 *
 * Never graded. Skip moves on with nothing sent. A failed save says so and keeps the text.
 * No animation.
 *
 * @param props - See {@link RulePromptProps}.
 */
export function RulePrompt(props: RulePromptProps) {
  const { cardKey, title, onDone, save = saveRule } = props;
  const [text, setText] = useState("");
  const [state, setState] = useState<"idle" | "saving" | "failed">("idle");
  const rule = text.trim();

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!rule || state === "saving") return;
    setState("saving");
    if ((await save(cardKey, rule)) === "saved") return onDone();
    setState("failed");
  }

  return (
    <form aria-label="Your rule" className="flex flex-1 flex-col gap-3" onSubmit={submit}>
      {title && <p className="eyebrow">{title}</p>}
      <label htmlFor="rule-text" className="font-display text-2xl leading-tight">
        In one line, what is the rule?
      </label>
      <input
        id="rule-text"
        type="text"
        className="field w-full"
        maxLength={RULE_MAX}
        autoComplete="off"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <p className="label-muted">Your own words. Nobody grades it.</p>
      {state === "failed" && (
        <p role="alert" data-testid="rule-error" className="notice-error">
          Could not save your rule.
        </p>
      )}
      <div className="mt-auto flex gap-2">
        <button type="button" className="btn-secondary flex-1" onClick={onDone}>
          Skip
        </button>
        <button type="submit" className="btn-primary flex-1" disabled={!rule || state === "saving"}>
          Save
        </button>
      </div>
    </form>
  );
}

/**
 * Quotes the user's own rule back when its card comes up again (D17). React escapes the text.
 *
 * @param props - The component props.
 * @param props.quote - The saved rule and its date.
 * @param props.title - The card title, when the library loaded.
 * @param props.onContinue - Called once the player taps Continue.
 */
export function RuleQuoteCard({
  quote,
  title,
  onContinue,
}: {
  quote: RuleQuote;
  title?: string;
  onContinue: () => void;
}) {
  // Read once, so the label stays put while the card shows.
  const [now] = useState(() => new Date());
  return (
    <section aria-label="Your rule" className="flex flex-1 flex-col gap-3">
      <div className="card flex flex-col gap-2">
        {title && <p className="eyebrow">{title}</p>}
        <p className="label-muted" data-testid="rule-label">
          {ruleLabel(quote.saved_at, now)}:
        </p>
        <blockquote className="font-display text-xl leading-tight">{quote.text}</blockquote>
      </div>
      <button type="button" className="btn-primary mt-auto w-full" onClick={onContinue}>
        Continue
      </button>
    </section>
  );
}
