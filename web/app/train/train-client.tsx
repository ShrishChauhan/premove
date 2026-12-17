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
  startLossReview,
  startSession,
  type TodayResult,
} from "@/lib/session/api";

type Loaded = { result: TodayResult; title: string };

/** Shown when fewer than 4 positions of the idea exist. */
export const EMPTY = "Fewer than 4 positions of this idea yet. Play a few games, then try again.";

/** Shown when a lost game has no mistake or blunder to review (row G13). */
export const NO_MOMENT = "This game has no critical moment to review.";

// The review's heading names its positions, one or two.
function reviewHeading(count: number): string {
  return `Review: your loss, ${count} ${count === 1 ? "position" : "positions"}`;
}

/**
 * Loads the card session named by `?card=` and plays it with `SessionRun` (design row D10).
 *
 * It is an extra session: one more knight hop, and today's session stays as it is. With fewer
 * than 4 positions of the idea, or a card already trained today, it says so plainly.
 *
 * With `?review=<game id>` it plays the loss review instead (row G13): up to 2 critical moments
 * of the lost game, also an extra session.
 */
export function TrainClient() {
  const params = useSearchParams();
  const card = params.get("card") ?? "";
  const review = params.get("review");
  const [loaded, setLoaded] = useState<Loaded | "loading">("loading");

  useEffect(() => {
    let live = true;
    if (review) {
      startLossReview(review).then((result) => {
        if (live) setLoaded({ result, title: "" });
      });
      return () => {
        live = false;
      };
    }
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
  }, [card, review]);

  if (loaded === "loading") return <p className="label-muted">Loading the card session</p>;
  const { result, title } = loaded;
  if (result === "signed-out") {
    return (
      <>
        <p>{review ? "Sign in to review your game." : "Sign in to train a card."}</p>
        <SignIn />
      </>
    );
  }
  const session = typeof result === "object" ? result.session : null;
  const id = session?.session_id;
  if (!session || !id || session.status === "empty" || session.status === "completed") {
    let text = review ? "Could not load the review." : "Could not load the card session.";
    if (result === "setup") text = "Finish setup first.";
    if (session?.status === "empty") text = review ? NO_MOMENT : EMPTY;
    if (session?.status === "completed") {
      text = review
        ? "You reviewed this game today."
        : "You trained this card today. Come back tomorrow.";
    }
    return (
      <>
        <h1 className="font-display mt-6 text-[28px] leading-tight tracking-[-0.01em]">{text}</h1>
        <div className="mt-auto flex flex-col gap-3">
          <Link className="link self-center" href={review ? "/games" : "/collection"}>
            {review ? "Your games" : "Collection"}
          </Link>
          <Home className="btn-primary w-full" />
        </div>
      </>
    );
  }
  const count = session.items.length;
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
      heading={review ? reviewHeading(count) : `Train: ${title}, ${count} positions`}
    />
  );
}
