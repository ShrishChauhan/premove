import { describe, expect, it } from "vitest";

import type { MoveFacts } from "./report-facts";
import { MIN_SAMPLE, criticalityRates, rate } from "./report-rates";

describe("rate", () => {
  it("gives no share under the minimum sample", () => {
    expect(rate(5, MIN_SAMPLE - 1)).toEqual({ enough: false, count: 5, total: 19 });
  });

  it("gives the share at the minimum sample", () => {
    expect(rate(5, MIN_SAMPLE)).toEqual({ enough: true, count: 5, total: 20, share: 0.25 });
  });

  it("gives no share for an empty sample", () => {
    expect(rate(0, 0)).toEqual({ enough: false, count: 0, total: 0 });
  });
});

const base: MoveFacts = {
  gameId: "g",
  ply: 2,
  drop: 0,
  errorClass: "good",
  missedMate: false,
  phase: "middlegame",
  center: "open",
  motifs: [],
};
const facts = (count: number, extra: Partial<MoveFacts>): MoveFacts[] =>
  Array.from({ length: count }, () => ({ ...base, ...extra }));

describe("criticalityRates", () => {
  it("leaves moves without criticality out of every denominator", () => {
    const rates = criticalityRates([
      ...facts(30, { clockBucket: "30-120s" }),
      ...facts(5, { criticality: "critical", clockBucket: "30-120s" }),
      ...facts(15, { criticality: "normal", clockBucket: "30-120s" }),
    ]);
    expect(rates.criticalShare).toEqual({ enough: true, count: 5, total: 20, share: 0.25 });
  });

  it("does not count obvious moves as critical", () => {
    const rates = criticalityRates([
      ...facts(4, { criticality: "critical" }),
      ...facts(6, { criticality: "obvious" }),
      ...facts(10, { criticality: "forced" }),
    ]);
    expect(rates.criticalShare).toEqual({ enough: true, count: 4, total: 20, share: 0.2 });
  });

  it("counts rushed moves among critical moves with a clock and 30 s or more left", () => {
    const rates = criticalityRates([
      ...facts(3, { criticality: "critical", clockBucket: "30-120s", timeUse: "rushed-critical" }),
      ...facts(17, { criticality: "critical", clockBucket: "over-120s" }),
      ...facts(4, { criticality: "critical", clockBucket: "under-30s" }),
      ...facts(4, { criticality: "critical" }),
      ...facts(4, { criticality: "obvious", clockBucket: "30-120s" }),
    ]);
    expect(rates.rushedCritical).toEqual({ enough: true, count: 3, total: 20, share: 0.15 });
  });

  it("counts slow moves among flexible moves with a clock", () => {
    const rates = criticalityRates([
      ...facts(2, { criticality: "flexible", clockBucket: "under-30s", timeUse: "slow-flexible" }),
      ...facts(8, { criticality: "flexible", clockBucket: "30-120s" }),
      ...facts(5, { criticality: "flexible" }),
      ...facts(5, { criticality: "normal", clockBucket: "30-120s" }),
    ]);
    expect(rates.slowFlexible).toEqual({ enough: false, count: 2, total: 10 });
  });
});
