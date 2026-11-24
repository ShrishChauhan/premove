import type { Line } from "@premove/chess-core";
import { Chess } from "chess.js";
import { describe, expect, it } from "vitest";

import { blunderChoices } from "@/lib/session/choices";

const START = new Chess().fen();
const line = (uci: string): Line => ({ uci, eval: { kind: "cp", cp: 0 }, pv: [uci] });
const TOP3 = [line("e2e4"), line("d2d4"), line("g1f3")];
const sans = (result: ReturnType<typeof blunderChoices>) =>
  result.drop ? [] : result.choices.map((c) => c.san).sort();

describe("blunderChoices", () => {
  it("drops the item when the played move is one of the top 2", () => {
    expect(blunderChoices(START, "e2e4", TOP3, "a", "core")).toEqual({ drop: true });
    expect(blunderChoices(START, "d2d4", TOP3, "a", "core")).toEqual({ drop: true });
  });

  it("keeps the item when the played move is the third line", () => {
    expect(sans(blunderChoices(START, "g1f3", TOP3, "a", "core"))).toEqual(["Nf3", "d4", "e4"]);
  });

  it("never drops the close item", () => {
    const result = blunderChoices(START, "d2d4", TOP3, "a", "close");
    expect(sans(result)).toEqual(["Nf3", "d4", "e4"]);
  });

  it("removes duplicate moves", () => {
    const lines = [line("e2e4"), line("e2e4"), line("d2d4")];
    expect(sans(blunderChoices(START, "a2a3", lines, "a", "core"))).toEqual(["a3", "d4", "e4"]);
  });

  it("drops the item with one legal move", () => {
    const fen = "k7/2K5/8/8/8/8/8/1R6 b - - 0 1";
    expect(blunderChoices(fen, "a8a7", [line("a8a7")], "a", "core")).toEqual({ drop: true });
  });

  it("gives the same order for the same seed and SAN with UCI", () => {
    const first = blunderChoices(START, "a2a3", TOP3, "item-3", "core");
    expect(first).toEqual(blunderChoices(START, "a2a3", TOP3, "item-3", "core"));
    if (first.drop) throw new Error("expected choices");
    expect(first.choices).toContainEqual({ uci: "a2a3", san: "a3" });
  });
});
