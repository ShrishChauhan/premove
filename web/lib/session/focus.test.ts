import { describe, expect, it } from "vitest";

import { FOCUS, nextGameFocus, type ItemResult } from "@/lib/session/focus";

const result = (kind: ItemResult["kind"], over: Partial<ItemResult> = {}): ItemResult => ({
  kind,
  role: "core",
  correct: false,
  skipped: false,
  dropped: false,
  ...over,
});
const warmUp = (over: Partial<ItemResult> = {}) =>
  result("puzzle", { role: "warm_up", correct: true, ...over });

describe("nextGameFocus", () => {
  it("picks the kind with the most misses", () => {
    const results = [warmUp(), result("conversion"), result("conversion"), result("better_move")];
    expect(nextGameFocus(results)).toBe(FOCUS.conversion);
  });

  it("uses the warm-up kind on a tie", () => {
    const results = [warmUp(), result("conversion"), result("better_move")];
    expect(nextGameFocus(results)).toBe(FOCUS.puzzle);
  });

  it("uses the warm-up kind with no misses", () => {
    const results = [warmUp(), result("conversion", { correct: true })];
    expect(nextGameFocus(results)).toBe(FOCUS.puzzle);
  });

  it("counts skips as misses but not dropped or correct items", () => {
    const results = [
      warmUp(),
      result("which_blunder", { dropped: true }),
      result("which_blunder", { dropped: true }),
      result("better_move", { correct: true }),
      result("anything_here", { skipped: true }),
    ];
    expect(nextGameFocus(results)).toBe(FOCUS.anything_here);
  });

  it("keeps every sentence under 15 words", () => {
    for (const sentence of Object.values(FOCUS)) {
      expect(sentence.split(" ").length).toBeLessThan(15);
    }
  });
});
