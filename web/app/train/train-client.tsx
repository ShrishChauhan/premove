"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Home, SessionRun } from "@/app/session/session-run";
import { SignIn } from "@/app/sign-in";
import { getCollection } from "@/lib/concepts/api";
import {
  completeSession,
  saveAttempt,
  startCardSession,
  startSession,
  type TodayResult,
} from "@/lib/session/api";

type Loaded = { result: TodayResult; title: string };

/** Shown when fewer than 4 positions of the idea exist. */
export const EMPTY = "Fewer than 4 positions of this idea yet. Play a few games, then try again.";

/**
 * Loads the card session named by `?card=` and plays it with `SessionRun` (design row D10).
 *
 * It is an extra session: one more knight hop, and today's session stays as it is. With fewer
 * than 4 positions of the idea, or a card already trained today, it says so plainly.
 */
export function TrainClient() {
  const card = useSearchParams().get("card") ?? "";
  const [loaded, setLoaded] = useState<Loaded | "loading">("loading");

  useEffect(() => {
    let live = true;
    Promise.all([startCardSession(card), getCollection()]).then(([result, collection]) => {
      const found =
        typeof collection === "object"
          ? collection.collection.cards.find((entry) => entry.key === card)
          : undefined;
      if (live) setLoaded({ result, title: found?.title ?? "this idea" });
    });
    return () => {
      live = false;
    };
  }, [card]);

  if (loaded === "loading") return <p className="label-muted">Loading the card session</p>;
  const { result, title } = loaded;
  if (result === "signed-out") {
    return (
      <>
        <p>Sign in to train a card.</p>
        <SignIn />
      </>
    );
  }
  const session = typeof result === "object" ? result.session : null;
  const id = session?.session_id;
  if (!session || !id || session.status === "empty" || session.status === "completed") {
    let text = "Could not load the card session.";
    if (result === "setup") text = "Finish setup first.";
    if (session?.status === "empty") text = EMPTY;
    if (session?.status === "completed") text = "You trained this card today. Come back tomorrow.";
    return (
      <>
        <h1 className="font-display mt-6 text-[28px] leading-tight tracking-[-0.01em]">{text}</h1>
        <div className="mt-auto flex flex-col gap-3">
          <Link className="link self-center" href="/collection">
            Collection
          </Link>
          <Home className="btn-primary w-full" />
        </div>
      </>
    );
  }
  return (
    <SessionRun
      key={id}
      items={session.items}
      started={session.status === "started"}
      calls={{
        start: () => startSession(id),
        attempt: (body) => saveAttempt(id, body),
        complete: () => completeSession(id),
      }}
      signedIn
      heading={`Train: ${title}, ${session.items.length} positions`}
    />
  );
}
