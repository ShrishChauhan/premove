"use client";

import { useEffect, useState } from "react";

import { Board } from "@/app/session/board";
import { type GameReceipt as Receipt, getReceipt } from "@/lib/focus/receipt";

const DAY = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" });

/**
 * The header line: the game's speed and its local day, such as "Blitz · Dec 10".
 * @param receipt The receipt to describe.
 */
export function receiptHeader(receipt: Receipt): string {
  const speed = receipt.speed.replace("_", " ");
  const day = DAY.format(new Date(receipt.played_at));
  return `${speed.charAt(0).toUpperCase()}${speed.slice(1)} · ${day}`;
}

/**
 * The "Game receipt" card on the signed-in home (design row D2). It shows where the focus
 * cue came up in a real game, whether it held, and the sample beside it. The board shows
 * the position after the move, from the user's side, with the move marked. No receipt, a
 * failed call and loading all show nothing. The card has no motion.
 */
export function GameReceipt() {
  const [receipt, setReceipt] = useState<Receipt | null>(null);

  useEffect(() => {
    let live = true;
    getReceipt().then((next) => live && setReceipt(next));
    return () => {
      live = false;
    };
  }, []);

  if (!receipt) return null;
  const held = receipt.outcome === "held";
  return (
    <section data-testid="game-receipt" className="bg-card flex flex-col gap-3 rounded-[18px] p-5">
      <div className="flex items-baseline gap-3">
        <h2 className="text-[15px] font-semibold">Game receipt</h2>
        <p className="text-muted-foreground text-sm">{receiptHeader(receipt)}</p>
        <p
          data-testid="receipt-outcome"
          className={`ml-auto text-sm font-semibold${held ? "" : " text-muted-foreground"}`}
        >
          {held ? "Held" : "Missed"}
        </p>
      </div>
      <Board fen={receipt.fen} orientation={receipt.color} lastMove={receipt.move_uci} disabled />
      <p className="text-sm leading-[1.45] text-pretty">{receipt.text}</p>
      <p className="text-muted-foreground text-sm">{receipt.sample}</p>
    </section>
  );
}
