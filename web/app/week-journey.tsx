"use client";

import { type CSSProperties, useEffect, useState } from "react";

import { getWeek, journey, type WeekResult, type WeekRhythm } from "@/lib/session/week";

const CELL = 38;
const FILES = "abc";
const SQUARES = [3, 2, 1].flatMap((rank) => [...FILES].map((file) => `${file}${rank}`));

/**
 * Pixel offset of a square's top left corner, rank 3 at the top.
 * @param square A square of the 3 by 3 board, such as "b3".
 */
function offset(square: string): [number, number] {
  return [FILES.indexOf(square.charAt(0)) * CELL, (3 - Number(square.charAt(1))) * CELL];
}

function line(week: WeekRhythm): string {
  if (week.hops >= week.target) return "Week kept. An extra session is one more hop.";
  if (week.fresh_start) return "New week, fresh start. Each session moves your knight one hop.";
  return "Each session moves your knight one hop.";
}

/**
 * The growth line (design row D4b): positions solved this week, from stored attempts.
 * @param solved Positions solved this week.
 */
export function growthLine(solved: number): string {
  return `This week: ${solved} ${solved === 1 ? "position" : "positions"} solved.`;
}

/**
 * The 3 by 3 journey board: lit squares in purple, the next square edged, the knight on top.
 * On mount the knight hops once from its previous square. globals.css runs the hop only
 * without reduced motion, so reduced motion shows the final frame.
 */
function Board({ week }: { week: WeekRhythm }) {
  const { knight, lit, next, from } = journey(week.hops);
  const [x, y] = offset(knight);
  const [fromX, fromY] = from ? offset(from) : [x, y];
  const style = {
    transform: `translate(${x}px, ${y}px)`,
    "--wk-from": `translate(${fromX}px, ${fromY}px)`,
  } as CSSProperties;
  const label = `Knight journey: ${week.hops} of ${week.target} sessions this week`;
  return (
    <div
      role="img"
      aria-label={label}
      className="relative grid shrink-0 grid-cols-3 overflow-hidden rounded-[8px]"
      style={{ width: 3 * CELL, height: 3 * CELL }}
    >
      {SQUARES.map((square) => {
        const dark = (FILES.indexOf(square.charAt(0)) + Number(square.charAt(1))) % 2 === 1;
        const on = lit.includes(square as (typeof lit)[number]);
        return (
          <div
            key={square}
            data-square={square}
            data-lit={on || undefined}
            className={`flex items-center justify-center text-[11px] font-semibold ${
              dark ? "bg-board-dark" : "bg-board-light"
            }${on ? " wk-lit" : ""}${square === next ? " wk-next" : ""}`}
          >
            {square === "b2" && `${week.hops} of ${week.target}`}
          </div>
        );
      })}
      {/* eslint-disable-next-line @next/next/no-img-element -- a fixed 38 px piece svg. */}
      <img
        src="/pieces/wN.svg"
        alt=""
        data-knight={knight}
        width={CELL}
        height={CELL}
        className={`absolute top-0 left-0${from ? " wk-hop" : ""}`}
        style={style}
      />
    </div>
  );
}

/**
 * The "This week" card on the signed-in home (design row D4). Each completed session moves
 * the knight one hop. A missed day costs nothing, and there is no day streak. A growth line
 * counts positions solved this week and hides at 0 (D4b). Errors, signed-out and setup show
 * nothing. While loading, an empty block keeps the links in place.
 */
export function WeekJourney() {
  const [result, setResult] = useState<WeekResult | "loading">("loading");

  useEffect(() => {
    let live = true;
    getWeek().then((next) => live && setResult(next));
    return () => {
      live = false;
    };
  }, []);

  if (result === "loading") return <div data-testid="week-journey-pending" className="h-[154px]" />;
  if (typeof result !== "object") return null;
  const { week } = result;
  return (
    <section
      data-testid="week-journey"
      className="bg-card flex items-center gap-4 rounded-[18px] p-5"
    >
      <Board week={week} />
      <div className="flex flex-col gap-1">
        <h2 className="text-[15px] font-semibold">This week</h2>
        <p className="text-muted-foreground text-sm leading-[1.45] text-pretty">{line(week)}</p>
        {week.solved > 0 && <p className="text-sm">{growthLine(week.solved)}</p>}
        {week.weeks_kept > 0 && (
          <p className="text-muted-foreground text-sm">Weeks kept: {week.weeks_kept}</p>
        )}
      </div>
    </section>
  );
}
