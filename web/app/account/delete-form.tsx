"use client";

import { useEffect, useId, useRef, useState } from "react";

/**
 * The account deletion form: a box that starts unticked, and a button that stays disabled
 * until the box is ticked. No confirm dialog.
 */
export function DeleteForm() {
  const [confirmed, setConfirmed] = useState(false);
  const box = useRef<HTMLInputElement>(null);
  // A tick made before hydration changed only the DOM. Read it once React runs.
  useEffect(() => setConfirmed(box.current?.checked ?? false), []);
  const hintId = `${useId()}-hint`;
  // A plain same-origin form post. The browser sends the Origin header the API checks.
  return (
    <form action="/api/me/delete" method="post" className="flex flex-col items-start gap-1">
      <label className="flex items-center gap-2">
        <input ref={box} type="checkbox" onChange={(event) => setConfirmed(event.target.checked)} />
        I understand this deletes my account and all my data
      </label>
      <p id={hintId} className="text-muted-foreground text-sm">
        Tick the box to delete your account.
      </p>
      <button
        className="underline disabled:no-underline disabled:opacity-50"
        type="submit"
        disabled={!confirmed}
        aria-describedby={hintId}
      >
        Delete my account
      </button>
    </form>
  );
}
