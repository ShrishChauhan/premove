"use client";

import { useEffect, useRef, useState } from "react";

import { enablePush, pushAvailable, pushSupport, refreshPush } from "@/lib/push/push";
import {
  getReminder,
  type ReminderChoice,
  type ReminderStatus,
  setReminder,
} from "@/lib/push/reminder";

type PromptState = "hidden" | "ask" | "asking" | "failed" | "on";

/** Props of `PushPrompt`. */
export type PushPromptProps = {
  /** False for a guest. A guest never sees the prompt. */
  signedIn: boolean;
};

/** The fade ask and its answer (design row D14). The copy offers and never names a lack. */
export const FADE_COPY = {
  title: "Five days in a row, you started before your reminder.",
  body: "Your habit is holding on its own. Want to stop the reminder? You can turn it back on here any time.",
  stop: "Stop the reminder",
  keep: "Keep it",
  stopped: "Reminder stopped. Your habit is holding on its own.",
};

/**
 * Offers the daily reminder push on the session end screen.
 *
 * It shows a button only when the browser supports push, the user has not chosen yet and the
 * server has push on. With permission granted it saves the subscription again, once per mount,
 * then shows the reminder control. Denied, unsupported and push off render nothing.
 *
 * @param props - The component props.
 * @param props.signedIn - False for a guest.
 */
export function PushPrompt({ signedIn }: PushPromptProps) {
  const [state, setState] = useState<PromptState>("hidden");
  const checked = useRef(false);

  useEffect(() => {
    // Once per mount. The dev double effect and a rerender do not refresh again.
    if (!signedIn || checked.current) return;
    checked.current = true;
    const support = pushSupport();
    if (support === "granted") {
      void refreshPush().then((result) => result === "on" && setState("on"));
    } else if (support === "default") {
      void pushAvailable().then((available) => available && setState("ask"));
    }
  }, [signedIn]);

  async function enable() {
    setState("asking");
    const result = await enablePush();
    if (result === "on") return setState("on");
    if (result === "error") return setState("failed");
    setState(result === "dismissed" ? "ask" : "hidden");
  }

  if (state === "hidden") return null;
  if (state === "on") return <ReminderControl />;
  return (
    <div className="card flex flex-col gap-3" data-testid="push-prompt">
      {state === "failed" && <p className="notice-error">Could not turn on reminders.</p>}
      <button
        type="button"
        className="btn-secondary w-full"
        disabled={state === "asking"}
        onClick={enable}
      >
        Remind me at my cue time
      </button>
    </div>
  );
}

/**
 * The reminder on and off control, and the fade ask after five early days.
 *
 * Static text and buttons, no motion. A failed read still says reminders are on.
 */
function ReminderControl() {
  const [status, setStatus] = useState<ReminderStatus | null>(null);
  const [stopped, setStopped] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    void getReminder().then(setStatus);
  }, []);

  async function tap(choice: ReminderChoice) {
    setBusy(true);
    const next = await setReminder(choice);
    setBusy(false);
    setFailed(next === null);
    if (next === null) return;
    setStopped(choice.source === "fade" && choice.choice === "off");
    setStatus(next);
  }

  const error = failed && <p className="notice-error">Could not save. Try again.</p>;
  if (status?.ask_to_stop) {
    return (
      <div className="card flex flex-col gap-3" data-testid="push-prompt">
        <p className="font-semibold">{FADE_COPY.title}</p>
        <p className="label-muted">{FADE_COPY.body}</p>
        {error}
        <button
          type="button"
          className="btn-secondary w-full"
          disabled={busy}
          onClick={() => tap({ choice: "off", source: "fade" })}
        >
          {FADE_COPY.stop}
        </button>
        <button
          type="button"
          className="link self-center"
          disabled={busy}
          onClick={() => tap({ choice: "keep", source: "fade" })}
        >
          {FADE_COPY.keep}
        </button>
      </div>
    );
  }
  const on = status?.on ?? true;
  return (
    <div className="label-muted flex flex-col items-center gap-1" data-testid="push-prompt">
      {stopped && <p>{FADE_COPY.stopped}</p>}
      {error}
      <p>{on ? "Reminders are on" : "Reminders are off"}</p>
      {status && (
        <button
          type="button"
          className="link"
          disabled={busy}
          onClick={() => tap({ choice: on ? "off" : "on", source: "control" })}
        >
          {on ? "Turn off" : "Turn back on"}
        </button>
      )}
    </div>
  );
}
