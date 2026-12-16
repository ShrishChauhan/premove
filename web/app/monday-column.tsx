"use client";

import { useEffect, useState } from "react";

import { receiptHeader } from "@/app/game-receipt";
import { Board } from "@/app/session/board";
import { getColumn, type MondayColumn as Column } from "@/lib/focus/column";

/**
 * The Monday column on the signed-in home (design row D25). On Monday in the user's
 * timezone, Today opens with last week's best certified held move, its board, one
 * paragraph of stored facts and one idea to watch. A week without a held move shows an
 * earlier one. Other days, no column, a failed call and loading all show nothing. The
 * section is named by its heading. The card has no motion.
 */
export function MondayColumn() {
  const [column, setColumn] = useState<Column | null>(null);

  useEffect(() => {
    let live = true;
    getColumn().then((next) => live && setColumn(next));
    return () => {
      live = false;
    };
  }, []);

  if (!column) return null;
  return (
    <section
      data-testid="monday-column"
      aria-labelledby="monday-column-title"
      className="bg-card flex flex-col gap-3 rounded-[18px] p-5"
    >
      <p className="eyebrow">Monday column</p>
      <div className="flex items-baseline gap-3">
        <h2 id="monday-column-title" className="text-[15px] font-semibold">
          {column.title}
        </h2>
        <p className="text-muted-foreground ml-auto text-sm">{receiptHeader(column)}</p>
      </div>
      <Board fen={column.fen} orientation={column.color} lastMove={column.move_uci} disabled />
      <p className="text-sm leading-[1.45] text-pretty">{column.paragraph}</p>
      <p data-testid="column-watch" className="text-sm leading-[1.45] text-pretty">
        {column.watch}
      </p>
    </section>
  );
}
