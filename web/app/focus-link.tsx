"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useState } from "react";

import { formatDay, getFocus, type StatusResult } from "@/lib/focus/api";

/**
 * Wraps the home page's session link with the focus link from `GET /focus`. When a check-in
 * is due, its link comes first. An active focus shows under the session link, so the main
 * action stays first. While loading, an empty line keeps the links below in place. Errors,
 * signed-out and setup show no focus link.
 *
 * @param props - The component props.
 * @param props.children - The "Today's session" link.
 */
export function FocusLink({ children }: { children: ReactNode }) {
  const [result, setResult] = useState<StatusResult | "loading">("loading");

  useEffect(() => {
    let live = true;
    getFocus().then((next) => live && setResult(next));
    return () => {
      live = false;
    };
  }, []);

  const status = typeof result === "object" ? result.status : null;
  const active = status?.active;
  return (
    <>
      {status?.due && (
        <Link className="underline" href="/focus">
          Weekly check-in
        </Link>
      )}
      {children}
      {active && (
        <Link className="underline" href="/focus">
          Focus: {active.label}, until {formatDay(active.ends_on)}
        </Link>
      )}
      {result === "loading" && <span data-testid="focus-link-pending" className="h-6" />}
    </>
  );
}
