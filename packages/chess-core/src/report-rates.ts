import type { MoveFacts } from "./report-facts";

/**
 * A card states a rate only when it rests on at least this many positions. At 20 positions one
 * move shifts the rate by 5 points. Smaller samples swing too much for a claim.
 */
export const MIN_SAMPLE = 20;

/** A share with its sample. `share` is set only when `total` reaches `MIN_SAMPLE`. */
export type Rate = { enough: boolean; count: number; total: number; share?: number };

/** The rates that rest on the criticality tag. */
export type CriticalityRates = {
  /** Critical moves among moves with a criticality. */
  criticalShare: Rate;
  /** Rushed moves among critical moves with a clock and 30 s or more left. */
  rushedCritical: Rate;
  /** Slow moves among flexible moves with a clock. */
  slowFlexible: Rate;
};

/**
 * Builds a rate with the minimum sample rule.
 *
 * @param count - The positions that have the trait.
 * @param total - The positions the rate rests on.
 * @returns The rate. Under `MIN_SAMPLE` positions it has no share, and the card says "not enough data".
 */
export function rate(count: number, total: number): Rate {
  if (total < MIN_SAMPLE) return { enough: false, count, total };
  return { enough: true, count, total, share: count / total };
}

/**
 * Measures how often positions are critical, and how the user spends time on them.
 *
 * @param facts - The facts of the user's moves.
 * @returns The criticality rates. Moves without a criticality, such as Lichess evals, are left out.
 */
export function criticalityRates(facts: MoveFacts[]): CriticalityRates {
  const known = facts.filter((f) => f.criticality !== undefined);
  // Under 30 s the clock forces fast moves, so those critical moves cannot count as rushed.
  const critical = known.filter(
    (f) => f.criticality === "critical" && f.clockBucket && f.clockBucket !== "under-30s",
  );
  const flexible = known.filter((f) => f.criticality === "flexible" && f.clockBucket);
  return {
    criticalShare: rate(known.filter((f) => f.criticality === "critical").length, known.length),
    rushedCritical: rate(
      critical.filter((f) => f.timeUse === "rushed-critical").length,
      critical.length,
    ),
    slowFlexible: rate(
      flexible.filter((f) => f.timeUse === "slow-flexible").length,
      flexible.length,
    ),
  };
}
