import { describe, expect, it } from "vitest";

import { clockCard, perceptionCard, playFrequency, styleCard } from "./report-cards";
import { criticalityRates } from "./report-rates";
import { fact, facts, fixtureGame } from "./test-fixtures";
import type { Game } from "./types";

const DAY_MS = 86_400_000;

describe("styleCard", () => {
  it("gives the error rate per center, with a share only at 20 positions", () => {
    const card = styleCard([
      ...facts(4, { errorClass: "inaccuracy" }),
      ...facts(16),
      ...facts(1, { center: "closed", errorClass: "blunder" }),
      ...facts(18, { center: "closed" }),
    ]);
    expect(card.centers.open).toEqual({ enough: true, count: 4, total: 20, share: 0.2 });
    expect(card.centers.closed).toEqual({ enough: false, count: 1, total: 19 });
    expect(card.centers.mixed).toEqual({ enough: false, count: 0, total: 0 });
  });

  it("takes the critical share from criticalityRates", () => {
    const input = [
      ...facts(5, { criticality: "critical" }),
      ...facts(20, { criticality: "normal" }),
    ];
    expect(styleCard(input).criticalShare).toEqual(criticalityRates(input).criticalShare);
  });
});

describe("clockCard", () => {
  it("splits blunders by the clock bucket and leaves moves without a clock out", () => {
    const card = clockCard([
      ...facts(5, { clockBucket: "under-30s", errorClass: "blunder" }),
      ...facts(5, { clockBucket: "under-30s", errorClass: "mistake" }),
      ...facts(10, { clockBucket: "under-30s" }),
      ...facts(2, { clockBucket: "30-120s", errorClass: "blunder" }),
      ...facts(18, { clockBucket: "over-120s" }),
      ...facts(7, { errorClass: "blunder" }),
    ]);
    expect(card.blundersLowClock).toEqual({ enough: true, count: 5, total: 20, share: 0.25 });
    expect(card.blundersWithTime).toEqual({ enough: true, count: 2, total: 20, share: 0.1 });
  });

  it("takes rushed critical and slow flexible from criticalityRates", () => {
    const input = [
      ...facts(20, { criticality: "critical", clockBucket: "30-120s" }),
      ...facts(3, { criticality: "flexible", clockBucket: "30-120s", timeUse: "slow-flexible" }),
    ];
    const rates = criticalityRates(input);
    const card = clockCard(input);
    expect(card.rushedCritical).toEqual(rates.rushedCritical);
    expect(card.slowFlexible).toEqual(rates.slowFlexible);
  });
});

// Games at the given day offsets from day 0, in UTC.
const gamesOn = (days: number[]): Game[] =>
  days.map((day, i) => ({
    ...fixtureGame({ clocksAfterCs: [] }),
    id: `g${i}`,
    createdAt: day * DAY_MS,
  }));

describe("playFrequency", () => {
  it("counts distinct UTC play days per week", () => {
    const days = [0, 0, 0, 3, 3, 3, 7, 7, 14, 14];
    expect(playFrequency(gamesOn(days))).toEqual({
      enough: true,
      games: 10,
      spanDays: 14,
      playDays: 4,
      daysPerWeek: 2,
      bucket: "few-days",
    });
  });

  it("counts two games on one day once", () => {
    const games = gamesOn([0, 14]);
    games.push({ ...games[0]!, id: "late", createdAt: DAY_MS - 1 });
    expect(playFrequency(games).playDays).toBe(2);
  });

  it("says not enough data under 14 days of span", () => {
    expect(playFrequency(gamesOn([0, 1, 13]))).toEqual({
      enough: false,
      games: 3,
      spanDays: 13,
      playDays: 3,
    });
  });

  it("puts 4 or more days per week in most days, under 1.5 in weekly or less", () => {
    expect(playFrequency(gamesOn([0, 2, 4, 6, 8, 9, 11, 13, 14])).bucket).toBe("most-days");
    expect(playFrequency(gamesOn([0, 14, 28])).bucket).toBe("weekly-or-less");
  });
});

describe("perceptionCard", () => {
  // Middlegame 2 errors in 20. Endgame 16 in 49. Sharp 11 in 20. Time pressure 19 positions, too few.
  const input = [
    ...facts(2, { errorClass: "inaccuracy" }),
    ...facts(18),
    ...facts(6, { phase: "endgame", errorClass: "mistake" }),
    ...facts(14, { phase: "endgame" }),
  ].map((f, i) => (i < 20 && i % 2 === 0 ? { ...f, criticality: "critical" as const } : f));
  const sharpErrors = facts(10, {
    phase: "endgame",
    errorClass: "blunder",
    criticality: "critical",
  });
  const lowClock = facts(19, { phase: "endgame", clockBucket: "under-30s" });

  it("gives one error rate per area and picks from areas with enough data", () => {
    const card = perceptionCard([...input, ...sharpErrors, ...lowClock], gamesOn([0, 14]));
    expect(card.areas.middlegame).toEqual({ enough: true, count: 2, total: 20, share: 0.1 });
    expect(card.areas.endgame).toMatchObject({ count: 16, total: 49 });
    expect(card.areas.sharp).toMatchObject({ count: 11, total: 20 });
    expect(card.areas["time-pressure"]).toEqual({ enough: false, count: 0, total: 19 });
    expect(card.strongest).toBe("middlegame");
    expect(card.weakest).toBe("sharp");
  });

  it("makes no pick with fewer than 2 areas with enough data", () => {
    const card = perceptionCard(facts(25), gamesOn([0, 14]));
    expect(card.strongest).toBeUndefined();
    expect(card.weakest).toBeUndefined();
  });

  it("matches the answers against the data", () => {
    const card = perceptionCard([...input, ...sharpErrors], gamesOn([0, 14]), {
      strongest: "middlegame",
      weakest: "endgame",
      frequency: "weekly-or-less",
    });
    expect(card.answers).toEqual({
      strongest: "middlegame",
      weakest: "endgame",
      frequency: "weekly-or-less",
    });
    expect(card.match).toEqual({ strongest: true, weakest: false, frequency: true });
  });

  it("leaves a match undefined without an answer or a data side", () => {
    const short = perceptionCard(facts(25), gamesOn([0, 13]), {
      strongest: "endgame",
      frequency: "most-days",
    });
    expect(short.match).toEqual({});
    expect(perceptionCard([fact()], gamesOn([0, 14])).match).toEqual({});
  });
});
