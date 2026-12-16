"use client";

import { useEffect, useState } from "react";

import { receiptHeader } from "@/app/game-receipt";
import { Board } from "@/app/session/board";
import { getStart, type ThinStart as Start } from "@/lib/focus/start";

/** Steps on the bar. At 5 imported games the user's own games lead every session. */
export const BAR_STEPS = 5;

/**
 * The start card on the signed-in home, for a user with under 5 imported games (design
 * row D24). It leads with one certified moment from the games there are, then names the
 * bank positions, then shows a 5-step bar of the games still to import. With no moment
 * yet, the label and the bar show alone. No start, a failed call and loading all show
 * nothing. The card has no motion.
 */
export function ThinStart() {
  const [start, setStart] = useState<Start | null>(null);

  useEffect(() => {
    let live = true;
    getStart().then((next) => live && setStart(next));
    return () => {
      live = false;
    };
  }, []);

  if (!start) return null;
  const { moment } = start;
  const held = moment?.outcome === "held";
  return (
    <section data-testid="thin-start" className="bg-card flex flex-col gap-3 rounded-[18px] p-5">
      {moment && (
        <>
          <div className="flex items-baseline gap-3">
            <h2 className="text-[15px] font-semibold">From your games</h2>
            <p className="text-muted-foreground text-sm">{receiptHeader(moment)}</p>
            <p
              data-testid="start-outcome"
              className={`ml-auto text-sm font-semibold${held ? "" : " text-muted-foreground"}`}
            >
              {held ? "Held" : "Not yet"}
            </p>
          </div>
          <Board fen={moment.fen} orientation={moment.color} lastMove={moment.move_uci} disabled />
          <p className="text-sm leading-[1.45] text-pretty">{moment.text}</p>
          <p className="text-muted-foreground text-sm">{moment.sample}</p>
        </>
      )}
      <h2 className="text-[15px] font-semibold">Positions like yours</h2>
      <p className="text-sm leading-[1.45] text-pretty">
        Then puzzles near your rating fill today&apos;s session.
      </p>
      <div
        data-testid="start-bar"
        role="img"
        aria-label={`${start.games} of ${BAR_STEPS} games`}
        className="flex gap-1.5"
      >
        {Array.from({ length: BAR_STEPS }, (_, step) => (
          <span
            key={step}
            data-filled={step < start.games}
            className={`h-2 flex-1 rounded-full ${step < start.games ? "bg-foreground" : "bg-raised"}`}
          />
        ))}
      </div>
      <p className="text-sm">{start.bar}</p>
    </section>
  );
}
