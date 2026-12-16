"use client";

import { useEffect, useState } from "react";

import { Board } from "@/app/session/board";
import { WeekJourney } from "@/app/week-journey";
import { type EndCard as EndCardData, getEndCard } from "@/lib/session/end-card";
import { sideToMove, toFen } from "@/lib/session/position";

/**
 * The end card (design row D18), card arm only: the knight hop, then tomorrow's first position.
 *
 * The board is blurred, hidden from screen readers and takes no taps. The coach question is
 * plain text. No timer and no expiry: the next open starts on the position. The plain arm, a
 * 404 and errors show nothing. The hop and the fade run only without reduced motion.
 *
 * @param props - The component props.
 * @param props.sessionId - The completed session.
 * @param props.load - Reads the end card. `getEndCard` by default.
 */
export function EndCard({
  sessionId,
  load = getEndCard,
}: {
  sessionId: string;
  load?: (sessionId: string) => Promise<EndCardData | null>;
}) {
  const [card, setCard] = useState<EndCardData | null>(null);

  useEffect(() => {
    let live = true;
    load(sessionId).then((next) => live && setCard(next));
    return () => {
      live = false;
    };
  }, [sessionId, load]);

  if (card?.arm !== "card") return null;
  const { tomorrow } = card;
  return (
    <div data-testid="end-card" className="flex flex-col gap-3">
      <WeekJourney />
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
    </div>
  );
}
