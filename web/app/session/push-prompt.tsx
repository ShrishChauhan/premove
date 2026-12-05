"use client";

import { useEffect, useRef, useState } from "react";

import { enablePush, pushAvailable, pushSupport, refreshPush } from "@/lib/push/push";

type PromptState = "hidden" | "ask" | "asking" | "failed" | "on";

/** Props of `PushPrompt`. */
export type PushPromptProps = {
  /** False for a guest. A guest never sees the prompt. */
  signedIn: boolean;
};

/**
 * Offers the daily reminder push on the session end screen.
 *
 * It shows a button only when the browser supports push, the user has not chosen yet and the
 * server has push on. With permission granted it saves the subscription again, once per mount.
 * Denied, unsupported and push off render nothing.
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
  if (state === "on") {
    return (
      <p className="label-muted text-center" data-testid="push-prompt">
        Reminders are on
      </p>
    );
  }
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
