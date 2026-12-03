"use client";

import { useEffect, useId, useRef, useState } from "react";

/** The Lichess sign-in route. The API refuses it without `age_confirmed=true`. */
const START = "/api/auth/lichess/start";

/**
 * The sign-in form: an "I am 18 or older" box that starts unticked, and a submit button that
 * stays disabled until the box is ticked. A GET form, so the browser does a full page load and
 * the API redirects to Lichess, like a link.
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
      <button
        className="underline disabled:no-underline disabled:opacity-50"
        type="submit"
        disabled={!confirmed}
        aria-describedby={hintId}
      >
        {label}
      </button>
    </form>
  );
}
