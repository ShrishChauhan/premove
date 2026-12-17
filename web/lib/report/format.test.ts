import { expect, test } from "vitest";

import { NOT_ENOUGH, percent, rateText, slideText } from "@/lib/report/format";

test("an enough rate gives a rounded percent and its count with total", () => {
  const rate = { enough: true, count: 186, total: 990, share: 186 / 990 };
  expect(percent(rate)).toBe("19%");
  expect(rateText(rate)).toBe("186 of 990");
});

test("rounding goes to the nearest whole percent", () => {
  expect(percent({ enough: true, count: 1, total: 200, share: 0.005 })).toBe("1%");
  expect(percent({ enough: true, count: 1, total: 201, share: 1 / 201 })).toBe("0%");
  expect(percent({ enough: true, count: 120, total: 350, share: 120 / 350 })).toBe("34%");
});

test("an enough rate without a share computes it from count and total", () => {
  expect(percent({ enough: true, count: 5, total: 20 })).toBe("25%");
});

test("a thin sample gives no percent and the fallback text", () => {
  const rate = { enough: false, count: 6, total: 10 };
  expect(percent(rate)).toBeNull();
  expect(rateText(rate)).toBe(NOT_ENOUGH);
  expect(NOT_ENOUGH).toBe("Not enough data yet");
});

test("0 of 0 is not enough data", () => {
  const rate = { enough: false, count: 0, total: 0 };
  expect(percent(rate)).toBeNull();
  expect(rateText(rate)).toBe(NOT_ENOUGH);
});

test("large totals get thousands separators", () => {
  expect(rateText({ enough: true, count: 97, total: 1263, share: 97 / 1263 })).toBe("97 of 1,263");
});

test("the slide fact names its games, its total and the main phase", () => {
  const slide = { games: 4, total: 20, phases: { opening: 1, middlegame: 3, endgame: 0 } };
  expect(slideText(slide)).toBe(
    "In 4 of your last 20 games your position slipped over several moves with no single big " +
      "mistake, mostly in the middlegame.",
  );
});

test("a tie between phases drops the main phase", () => {
  const slide = { games: 2, total: 9, phases: { opening: 0, middlegame: 1, endgame: 1 } };
  expect(slideText(slide)).toBe(
    "In 2 of your last 9 games your position slipped over several moves with no single big " +
      "mistake.",
  );
});
