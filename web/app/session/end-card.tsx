"use client";

import { useEffect, useState } from "react";

import { Board } from "@/app/session/board";
import { WeekJourney } from "@/app/week-journey";
import {
  type EndCard as EndCardData,
  type EndRating,
  getEndCard,
  postEndRating,
} from "@/lib/session/end-card";
import { sideToMove, toFen } from "@/lib/session/position";

/**
 * The end card (design row D18), card arm: the knight hop, then tomorrow's first position.
 * Both arms show the one-tap end rating when the session asks for it (D18b).
 *
 * The board is blurred, hidden from screen readers and takes no taps. The coach question is
 * plain text. No timer and no expiry: the next open starts on the position. A 404 and errors
 * show nothing. The hop and the fade run only without reduced motion. The rating has no motion.
 *
 * @param props - The component props.
 * @param props.sessionId - The completed session.
 * @param props.load - Reads the end card. `getEndCard` by default.
 * @param props.rate - Saves the end rating. `postEndRating` by default.
 */
export function EndCard({
  sessionId,
  load = getEndCard,
  rate = postEndRating,
}: {
  sessionId: string;
  load?: (sessionId: string) => Promise<EndCardData | null>;
  rate?: (sessionId: string, rating: EndRating) => Promise<boolean>;
}) {
  const [card, setCard] = useState<EndCardData | null>(null);

  useEffect(() => {
    let live = true;
    load(sessionId).then((next) => live && setCard(next));
    return () => {
      live = false;
    };
  }, [sessionId, load]);

  if (!card || (card.arm !== "card" && !card.ask_rating)) return null;
  const tomorrow = card.arm === "card" ? card.tomorrow : null;
  return (
    <div data-testid="end-card" className="flex flex-col gap-3">
      {card.arm === "card" && <WeekJourney />}
      {tomorrow && (
        <section className="card flex flex-col gap-2">
          <p className="eyebrow">Tomorrow starts here</p>
          <div aria-hidden="true" inert className="tomorrow-blur pointer-events-none">
            <Board fen={toFen(tomorrow.epd)} orientation={sideToMove(toFen(tomorrow.epd))} />
          </div>
          <p className="font-semibold" data-testid="tomorrow-question">
            {tomorrow.question}
          </p>
        </section>
      )}
      {card.ask_rating && <EndRatingAsk sessionId={sessionId} rate={rate} />}
    </div>
  );
}

const RATINGS: { value: EndRating; label: string }[] = [
  { value: "good", label: "Good" },
  { value: "fine", label: "Fine" },
  { value: "hard", label: "Hard" },
];

// One tap saves the rating. A failed save keeps the buttons for another try.
function EndRatingAsk({
  sessionId,
  rate,
}: {
  sessionId: string;
  rate: (sessionId: string, rating: EndRating) => Promise<boolean>;
}) {
  const [state, setState] = useState<"ask" | "saving" | "saved" | "failed">("ask");

  async function pick(rating: EndRating) {
    setState("saving");
    setState((await rate(sessionId, rating)) ? "saved" : "failed");
  }

  return (
    <section className="card flex flex-col gap-2">
      {state !== "saved" && (
        <div role="group" aria-label="How was today's session?" className="flex flex-col gap-2">
          <p className="eyebrow">How was today&apos;s session?</p>
          <div className="flex gap-2">
            {RATINGS.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                className="btn-secondary flex-1"
                disabled={state === "saving"}
                onClick={() => pick(value)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      )}
      <p role="status" className="label-muted">
        {state === "saved" && "Thanks."}
        {state === "failed" && "Could not save that."}
      </p>
    </section>
  );
}
