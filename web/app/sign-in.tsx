"use client";

import { useEffect, useId, useRef, useState } from "react";

/** The sign-in routes. The API refuses both without `age_confirmed=true`. */
const START = "/api/auth/lichess/start";
const GOOGLE_START = "/api/auth/google/start";

/**
 * The sign-in form: an "I am 18 or older" box that starts unticked, and two submit buttons that
 * stay disabled until the box is ticked. A GET form, so the browser does a full page load and
 * the API redirects to Lichess or Google, like a link. The Google button swaps the form's
 * action with `formAction` and sends the same age box.
 */
export function SignIn({ label = "Sign in with Lichess" }: { label?: string }) {
  const [confirmed, setConfirmed] = useState(false);
  const box = useRef<HTMLInputElement>(null);
  // A tick made before hydration changed only the DOM. Read it once React runs.
  useEffect(() => setConfirmed(box.current?.checked ?? false), []);
  // Unique per form. A page can show two sign-in forms.
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <form action={START} method="get" className="flex flex-col items-start gap-1">
      <label className="flex items-center gap-2">
        <input
          ref={box}
          type="checkbox"
          name="age_confirmed"
          value="true"
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        I am 18 or older
      </label>
      <div className="flex gap-3 text-sm">
        <p id={hintId} className="text-muted-foreground">
          Tick the box to sign in.
        </p>
        <a className="underline" href="/privacy">
          Privacy
        </a>
      </div>
      <div className="flex flex-wrap gap-3">
        <button
          className="underline disabled:no-underline disabled:opacity-50"
          type="submit"
          disabled={!confirmed}
          aria-describedby={hintId}
        >
          {label}
        </button>
        <button
          className="underline disabled:no-underline disabled:opacity-50"
          type="submit"
          formAction={GOOGLE_START}
          disabled={!confirmed}
          aria-describedby={hintId}
        >
          Sign in with Google
        </button>
      </div>
      {/* Each button makes its own account, until accounts can hold both. */}
      <p className="text-muted-foreground text-sm">Use the same button each time.</p>
    </form>
  );
}
